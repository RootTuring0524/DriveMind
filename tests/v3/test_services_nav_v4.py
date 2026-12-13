"""F2/F3 W05 tests for weather / navigation / parking provenance and semantics.

Everything here is offline: mock/contest paths must never open an HTTP client and
live paths replace ``httpx.AsyncClient`` with a local ``httpx.MockTransport``
substitute.  No real AMap request, paid call, transaction or balance probe is
performed.

Covered W05 goals:
* ``Provenance`` (source/provider/observed_at/valid_until/degraded/unknowns) on
  results and structured items; mock = simulated, live = real; no invented
  observation times, availability, tariffs or forecasts.
* Weather current-observation time/validity, typed ``condition_detail`` and
  safe ``unknown`` handling for fog/thunder/sleet, no invented forecast,
  freshness gating of conditional actions.
* Navigation explicit distance semantics (POI place distance vs driving route
  distance), same-name/multi-result disambiguation with explicit candidates,
  route provenance/expiry/source and no invented live position.
* Parking unknown availability/price/opening/24h semantics, AMap generic cost is
  not treated as an hourly tariff, and no reservation claim.
"""

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import (
    Mode,
    PlaceItem,
    Plan,
    Provenance,
    ResultView,
    RouteItem,
    ToolResult,
    ViewEntry,
)
from drivemind.core.state import Session
from drivemind.services import navigation as navigation_module
from drivemind.services import weather as weather_module
from drivemind.services.fixtures import fixture_items

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "drivemind" / "services" / "data"
FAKE_KEY = "fake-amap-web-key-not-real-w05-nav-0001"
REAL_ASYNC_CLIENT = httpx.AsyncClient
CST = weather_module.CST
LEGACY_KIND = {"real": "real", "mock": "simulated", "simulator": "simulated", "cache": "cached"}
#: Wording that would claim a real parking transaction; parking is suggestion-only.
FORBIDDEN_PARKING_CLAIMS = ("已预约", "已预订", "已支付", "已下单", "订单成功", "保留了车位")


# --------------------------------------------------------------------- helpers


@pytest.fixture
def settings(tmp_path):
    return Settings(catalog="all10", ledger_path=tmp_path / "ledger.jsonl")


def live_keyed(settings):
    return replace(settings, mode=Mode.LIVE, amap_web_key=SecretStr(FAKE_KEY))


class Transport:
    """Local AMap substitute: records requests and returns scripted responses."""

    def __init__(self, handler):
        self.handler = handler
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return self.handler(request)


def install_transport(monkeypatch, handler):
    transport = Transport(handler)
    monkeypatch.setattr(
        httpx, "AsyncClient",
        lambda **params: REAL_ASYNC_CLIENT(transport=httpx.MockTransport(transport), **params),
    )
    return transport


def forbid_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("mock business data must not open an HTTP client")

    monkeypatch.setattr(httpx, "AsyncClient", blocked)


def execute(runtime, steps, *, ui_target=None, session=None):
    plan = Plan.model_validate({"steps": list(steps)})
    session = session if session is not None else Session()
    outcomes = asyncio.run(runtime.executor.execute(plan, session, uuid4(), "driver", None,
                                                    ui_target=ui_target))
    return outcomes, session


def run_tool(runtime, tool, arguments, **kwargs):
    outcomes, session = execute(runtime, [{"id": "s1", "tool": tool, "arguments": arguments}],
                                **kwargs)
    return outcomes[0], session


def ok(outcome):
    assert outcome.status == "succeeded", f"{outcome.tool}: {outcome.code}"
    result = outcome.result
    assert isinstance(result, ToolResult)
    # Provenance and unknowns must survive a full contract round-trip.
    ToolResult.model_validate(result.model_dump())
    return result


def items_of(result):
    assert result.data is not None
    return list(result.data.items)


def assert_provenance(provenance, source):
    assert isinstance(provenance, Provenance), "W05 results must carry provenance"
    assert provenance.kind == LEGACY_KIND[source]
    assert provenance.provider
    assert provenance.observed_at is not None and provenance.observed_at.tzinfo is not None
    if provenance.valid_until is not None:
        assert provenance.valid_until > provenance.observed_at
    assert len(set(provenance.unknowns)) == len(provenance.unknowns)
    return provenance


def assert_result_provenance(result, source):
    provenance = assert_provenance(result.provenance, source)
    assert provenance.degraded is result.degraded
    return provenance


def assert_item_provenance_contract(items):
    for item in items:
        provenance = item.provenance
        assert provenance is not None, f"item {item.id} lacks provenance"
        assert provenance.kind == LEGACY_KIND[item.source]
        for name in provenance.unknowns:
            assert item.attributes.get(name) is None, f"{item.id} invented a value for {name}"
        for value in item.attributes.values():
            assert value is None or type(value) in (str, int, float, bool)


def entry_for(item):
    return ViewEntry(id=f"s1.{item.id}", label=item.label, source=item.source, item=item)


def place_response(*pois):
    return httpx.Response(200, json={"status": "1", "pois": list(pois)})


def poi_row(poi_id, name, location, *, address="示例路1号", typecode="110101",
            rating=None, cost=None, distance=None):
    biz_ext = {}
    if rating is not None:
        biz_ext["rating"] = rating
    if cost is not None:
        biz_ext["cost"] = cost
    return {
        "id": poi_id, "name": name, "address": address, "location": location,
        "typecode": typecode, "biz_ext": biz_ext,
        "distance": distance if distance is not None else [],
    }


def weather_handler(*, reporttime=None, weather="小雨", temperature="16"):
    """AMap geocode + current weather (extensions=base) fake responses."""

    def handler(request):
        if request.url.path == "/v3/geocode/geo":
            return httpx.Response(200, json={"status": "1", "geocodes": [
                {"city": "上海市", "province": "上海市", "level": "市", "adcode": "310000",
                 "location": "121.473701,31.230416"},
            ]})
        assert request.url.path == "/v3/weather/weatherInfo"
        assert request.url.params["extensions"] == "base"
        row = {"city": "上海市", "weather": weather, "temperature": temperature}
        if reporttime is not None:
            row["reporttime"] = reporttime
        return httpx.Response(200, json={"status": "1", "lives": [row]})

    return handler


def cst_clock(minutes_ago):
    return (datetime.now(CST) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%d %H:%M:%S")


# --------------------------------------------------------------------- weather


def test_weather_mock_result_carries_provenance_and_typed_detail(settings):
    runtime = create_runtime(settings)
    result = ok(run_tool(runtime, "weather_lookup", {"city": "上海"})[0])
    assert result.source == "mock"
    assert result.weather == "rain"
    # The frozen weather card stays step-level (no BusinessData item): the A5
    # component resolver seeds and resolves the step ID ("s1"), not "s1.<item>".
    assert result.data is None
    view = ResultView(view_id=uuid4(), revision=1, cards={"s1": result})
    assert list(view.entries()) == ["s1"]
    provenance = assert_result_provenance(result, "mock")
    assert provenance.provider == "fixture-weather"
    assert {"forecast", "live_weather", "report_time"} <= set(provenance.unknowns)

    # The typed classification stays available without adding enum values.
    assert weather_module.condition_detail("小雨") == ("rain", "小雨", True)
    assert weather_module.weather_kind("小雨") == "rain"
    assert "小雨" in result.text and "19°C" in result.text
    assert weather_module.MOCK_CATALOG_VERSION == "w05-mock-1"


@pytest.mark.parametrize("city, detail, expected_kind, mapped", [
    ("天津", "雾", "unknown", False),
    ("青岛", "雨夹雪", "unknown", False),
    ("广州", "雷阵雨", "rain", True),
])
def test_weather_fog_thunder_sleet_are_typed_without_new_enums(settings, city, detail,
                                                                expected_kind, mapped):
    runtime = create_runtime(settings)
    result = ok(run_tool(runtime, "weather_lookup", {"city": city})[0])
    assert result.source == "mock"
    # The frozen WeatherCondition enum is never extended.
    assert result.weather == expected_kind
    assert result.weather in ("rain", "clear", "cloudy", "snow", "unknown")
    assert result.data is None
    kind, typed_detail, typed_mapped = weather_module.condition_detail(detail)
    assert kind == expected_kind
    assert typed_detail == detail
    assert typed_mapped is mapped
    assert detail in result.text
    provenance = assert_result_provenance(result, "mock")
    assert "forecast" in provenance.unknowns
    if not mapped:
        assert "weather" in provenance.unknowns
        assert "未映射为已知安全条件" in result.text and "按未知处理" in result.text


def test_weather_never_invents_a_forecast(settings):
    runtime = create_runtime(settings)
    result = ok(run_tool(runtime, "weather_lookup", {"city": "上海"})[0])
    provenance = assert_result_provenance(result, "mock")
    assert "forecast" in provenance.unknowns
    assert result.data is None
    assert "预报" not in result.text


def test_weather_unknown_condition_blocks_conditional_action(settings):
    runtime = create_runtime(settings)
    outcomes, session = execute(runtime, [
        {"id": "w", "tool": "weather_lookup", "arguments": {"city": "天津"}},
        {"id": "c", "tool": "climate_mode", "arguments": {"mode": "dry"},
         "condition": {"step_id": "w", "is_weather": "rain"}},
    ])
    assert [outcome.status for outcome in outcomes] == ["succeeded", "skipped"]
    assert outcomes[1].code == "condition_unknown"
    assert session.vehicle.climate == "comfort"


def test_live_weather_uses_provider_report_time(settings, monkeypatch):
    report = cst_clock(minutes_ago=10)
    install_transport(monkeypatch, weather_handler(reporttime=report))
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "weather_lookup", {"city": "上海"})[0])
    assert result.source == "real" and result.degraded is False
    provenance = assert_result_provenance(result, "real")
    assert provenance.provider == "amap"
    expected = datetime.strptime(report, "%Y-%m-%d %H:%M:%S").replace(tzinfo=CST)
    assert provenance.observed_at == expected
    assert provenance.valid_until == expected + weather_module.WEATHER_FRESHNESS
    # The provider returned the measurement time, so it is not an unknown.
    assert "report_time" not in provenance.unknowns
    assert result.weather == "rain"
    assert result.text == "小雨，16°C"


def test_live_weather_without_report_time_keeps_it_unknown(settings, monkeypatch):
    captured = install_transport(monkeypatch, weather_handler())
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "weather_lookup", {"city": "上海"})[0])
    provenance = assert_result_provenance(result, "real")
    assert "report_time" in provenance.unknowns
    assert provenance.observed_at is not None
    assert abs((datetime.now(UTC) - provenance.observed_at).total_seconds()) < 60
    assert captured.requests
    assert all(request.url.params["key"] == FAKE_KEY for request in captured.requests)


def test_live_weather_unknown_phenomenon_is_typed_unknown(settings, monkeypatch):
    install_transport(monkeypatch, weather_handler(weather="雾"))
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "weather_lookup", {"city": "上海"})[0])
    assert result.source == "real" and result.weather == "unknown"
    assert result.data is None
    assert weather_module.condition_detail("雾") == ("unknown", "雾", False)
    provenance = assert_result_provenance(result, "real")
    assert "weather" in provenance.unknowns
    assert "雾" in result.text and "按未知处理" in result.text


def test_weather_freshness_limits_conditional_actions(settings, monkeypatch):
    stale = cst_clock(minutes_ago=180)
    install_transport(monkeypatch, weather_handler(reporttime=stale))
    steps = [
        {"id": "w", "tool": "weather_lookup", "arguments": {"city": "上海"}},
        {"id": "c", "tool": "climate_mode", "arguments": {"mode": "dry"},
         "condition": {"step_id": "w", "is_weather": "rain"}},
    ]
    outcomes, session = execute(create_runtime(live_keyed(settings)), steps)
    assert [outcome.status for outcome in outcomes] == ["succeeded", "skipped"]
    assert outcomes[1].code == "condition_unknown"

    fresh = cst_clock(minutes_ago=5)
    install_transport(monkeypatch, weather_handler(reporttime=fresh))
    outcomes, _ = execute(create_runtime(live_keyed(settings)), steps)
    assert [outcome.status for outcome in outcomes] == ["succeeded", "succeeded"]
    assert outcomes[1].code is None


def test_weather_live_failure_is_a_labelled_degraded_mock(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: httpx.Response(500))
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "weather_lookup", {"city": "上海"})[0])
    assert result.source == "mock" and result.degraded is True
    assert result.detail == "amap_unavailable"
    provenance = assert_result_provenance(result, "mock")
    assert provenance.degraded is True
    assert "实时天气不可用" in result.text and "模拟" in result.text
    assert result.data is None


# ------------------------------------------------------------------ navigation


def test_navigation_mock_poi_provenance_and_place_distance_kind(settings):
    runtime = create_runtime(settings)
    result = ok(run_tool(runtime, "navigation_poi",
                         {"keywords": "公园", "city": "上海"})[0])
    assert result.source == "mock"
    provenance = assert_result_provenance(result, "mock")
    assert provenance.provider == "fixture-navigation"
    assert "非驾车路线距离" in result.text
    items = items_of(result)
    assert items
    assert_item_provenance_contract(items)
    for item in items:
        assert item.attributes["distance_kind"] == "provider_place_distance"
        assert item.attributes["catalog_version"] == "w05-mock-1"


def test_live_navigation_poi_keeps_provider_fields_and_explicit_unknowns(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: place_response(
        poi_row("B0FFNAV1", "测试公园", "121.473701,31.230416", distance="800",
                rating="4.6", cost="25"),
    ))
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "navigation_poi",
                         {"keywords": "公园", "city": "上海"})[0])
    assert result.source == "real" and result.degraded is False
    assert_result_provenance(result, "real")
    item, = items_of(result)
    assert set(item.attributes) == {"domain", "distance_m", "rating", "price_cny", "typecode"}
    assert item.attributes["distance_m"] == 800
    assert item.provenance is not None
    assert {"driving_distance_m", "live_traffic", "open_hours"} <= set(item.provenance.unknowns)
    assert "测试公园" in result.text and "800米" in result.text
    assert "非驾车路线距离" in result.text


def test_navigation_mock_route_distance_and_location_sources(settings):
    runtime = create_runtime(settings)
    result = ok(run_tool(runtime, "navigation_route",
                         {"destination": "云杉公园", "city": "上海"})[0])
    assert result.source == "mock"
    assert_result_provenance(result, "mock")
    route, = items_of(result)
    assert isinstance(route, RouteItem)
    assert route.attributes["distance_kind"] == "simulated_route"
    assert route.attributes["duration_kind"] == "simulated"
    assert route.attributes["origin_source"] == "simulated"
    assert route.attributes["destination_source"] == "fixture"
    assert route.attributes["origin_simulated"] is True
    assert route.attributes["destination_simulated"] is False
    assert route.attributes["traffic_known"] is False
    assert "模拟路线" in result.text and "模拟起点" in result.text
    assert "驾车路线全程" in result.text
    assert "模拟路线不代表真实路况" in result.text
    assert_provenance(route.provenance, "mock")


def test_live_route_uses_driving_distance_not_poi_distance(settings, monkeypatch):
    def handler(request):
        if request.url.path == "/v3/place/text":
            keyword = request.url.params["keywords"]
            if keyword == "上海站":
                return place_response(poi_row("B0FFA", "上海站", "121.4550,31.2490",
                                              typecode="150200", distance="0"))
            assert keyword == "云杉公园"
            return place_response(poi_row("B0FFB", "云杉公园", "121.4805,31.2350",
                                          distance="900"))
        assert request.url.path == "/v3/direction/driving"
        return httpx.Response(200, json={"status": "1", "route": {"paths": [{
            "distance": "3200", "duration": "600",
            "steps": [{"polyline": "121.455000,31.249000;121.480500,31.235000"}],
        }]}})

    install_transport(monkeypatch, handler)
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "navigation_route",
                         {"destination": "云杉公园", "origin": "上海站", "city": "上海"})[0])
    assert result.source == "real" and result.degraded is False
    provenance = assert_result_provenance(result, "real")
    assert provenance.valid_until == provenance.observed_at + navigation_module.ROUTE_FRESHNESS
    route, = items_of(result)
    assert route.distance_m == 3200  # driving route distance, not the 900 m POI distance
    assert route.attributes["distance_kind"] == "driving_route"
    assert route.attributes["duration_kind"] == "provider_estimate"
    assert route.attributes["origin_source"] == "amap_poi"
    assert route.attributes["destination_source"] == "amap_poi"
    assert route.attributes["origin_simulated"] is False
    assert route.attributes["destination_simulated"] is False
    assert "驾车路线全程3.2公里" in result.text
    assert "模拟路线" not in result.text
    assert_provenance(route.provenance, "real")
    assert {"live_traffic", "tolls", "restrictions"} <= set(provenance.unknowns)


def test_live_route_same_name_destination_returns_candidates(settings, monkeypatch):
    def handler(request):
        if request.url.path == "/v3/place/text":
            keyword = request.url.params["keywords"]
            if keyword == "上海站":
                return place_response(poi_row("B0FFA", "上海站", "121.4550,31.2490"))
            assert keyword == "星港购物中心"
            return place_response(
                poi_row("B0FFC", "星港购物中心", "121.4597,31.2290"),
                poi_row("B0FFD", "星港购物中心", "121.4100,31.2100"),
            )
        raise AssertionError("an ambiguous destination must never query a route")

    transport = install_transport(monkeypatch, handler)
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "navigation_route",
                         {"destination": "星港购物中心", "origin": "上海站"})[0])
    assert result.source == "real" and result.degraded is False
    assert result.detail == "destination_ambiguous"
    candidates = items_of(result)
    assert len(candidates) == 2
    assert len({item.id for item in candidates}) == 2
    assert all(isinstance(item, PlaceItem) and item.source == "real" for item in candidates)
    assert all(item.label == "星港购物中心" for item in candidates)
    assert "请确认具体地点" in result.text
    assert [request.url.path for request in transport.requests] == \
        ["/v3/place/text", "/v3/place/text"]


def test_live_route_same_name_origin_returns_candidates(settings, monkeypatch):
    transport = install_transport(monkeypatch, lambda request: place_response(
        poi_row("B0FFE", "上海站", "121.4550,31.2490"),
        poi_row("B0FFF", "上海站", "121.4600,31.2500"),
    ))
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "navigation_route",
                         {"destination": "云杉公园", "origin": "上海站"})[0])
    assert result.detail == "origin_ambiguous"
    assert len(items_of(result)) == 2
    assert "出发地" in result.text
    assert [request.url.path for request in transport.requests] == ["/v3/place/text"]


def test_navigation_mock_ambiguous_place_returns_candidates(settings):
    runtime = create_runtime(settings)
    result = ok(run_tool(runtime, "navigation_route", {"destination": "公园"})[0])
    assert result.source == "mock" and result.degraded is False
    assert result.detail == "destination_ambiguous"
    assert_result_provenance(result, "mock")
    candidates = items_of(result)
    assert len(candidates) >= 2
    assert all(isinstance(item, PlaceItem) for item in candidates)
    assert "请确认具体地点" in result.text and "模拟" in result.text

    origin_result = ok(run_tool(runtime, "navigation_route",
                                {"destination": "星港购物中心", "origin": "公园"})[0])
    assert origin_result.detail == "origin_ambiguous"
    assert "出发地" in origin_result.text


def test_live_route_geocode_origin_is_marked_as_city_centre(settings, monkeypatch):
    def handler(request):
        if request.url.path == "/v3/place/text":
            keyword = request.url.params["keywords"]
            if keyword == "上海":
                return place_response()  # no POI for the origin text
            assert keyword == "云杉公园"
            return place_response(poi_row("B0FFB", "云杉公园", "121.4805,31.2350"))
        if request.url.path == "/v3/geocode/geo":
            assert request.url.params["address"] == "上海"
            return httpx.Response(200, json={"status": "1", "geocodes": [{
                "city": "上海市", "province": "上海市", "level": "市",
                "adcode": "310000", "location": "121.473701,31.230416",
            }]})
        assert request.url.path == "/v3/direction/driving"
        return httpx.Response(200, json={"status": "1", "route": {"paths": [{
            "distance": "1800", "duration": "420",
            "steps": [{"polyline": "121.473701,31.230416;121.480500,31.235000"}],
        }]}})

    install_transport(monkeypatch, handler)
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "navigation_route",
                         {"destination": "云杉公园", "origin": "上海", "city": "上海"})[0])
    route, = items_of(result)
    assert route.attributes["origin_source"] == "amap_geocode"
    assert route.attributes["origin_simulated"] is False
    assert "起点为城市中心" in result.text


def test_live_route_without_origin_never_invents_a_position(settings, monkeypatch):
    transport = install_transport(
        monkeypatch, lambda request: (_ for _ in ()).throw(AssertionError("no provider call")))
    runtime = create_runtime(live_keyed(settings))
    outcome, _ = run_tool(runtime, "navigation_route",
                          {"destination": "云杉公园", "city": "上海"})
    assert outcome.status == "succeeded"
    result = outcome.result
    assert result.source == "real" and result.degraded is True
    assert result.detail == "origin_required"
    assert result.data is None or result.data.items == ()
    provenance = result.provenance
    assert provenance is not None
    assert provenance.kind == "real" and provenance.degraded is True
    # No provider data was observed, so no provider/time is invented.
    assert provenance.provider is None
    assert provenance.observed_at is None and provenance.valid_until is None
    assert {"live_location", "origin", "route"} <= set(provenance.unknowns)
    assert "模拟起点" not in result.text
    assert not transport.requests


def test_live_route_unresolved_destination_degrades_with_recovery_hint(settings, monkeypatch):
    def handler(request):
        if request.url.path == "/v3/place/text":
            if request.url.params["keywords"] == "上海站":
                return place_response(poi_row("B0FFA", "上海站", "121.4550,31.2490"))
            return place_response()
        raise AssertionError("unresolved destination must not query a route")

    install_transport(monkeypatch, handler)
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "navigation_route",
                         {"destination": "qqqq", "origin": "上海站", "city": "上海"})[0])
    assert result.source == "mock" and result.degraded is True
    assert result.detail == "amap_no_results"
    provenance = assert_result_provenance(result, "mock")
    assert provenance.degraded is True
    route, = items_of(result)
    assert route.attributes["destination_simulated"] is True
    assert "可稍后重试" in result.text


def test_navigation_route_ui_target_source_is_explicit(settings):
    runtime = create_runtime(settings)
    item = PlaceItem(
        kind="dining", id="dining-target-01", label="目标餐厅", source="mock",
        provider="fixture-dining",
        location={"longitude": 121.47, "latitude": 31.23, "crs": "gcj02"},
        attributes={"domain": "dining", "distance_m": 600, "rating": 4.5},
    )
    outcome, _ = run_tool(runtime, "navigation_route", {}, ui_target=entry_for(item))
    result = ok(outcome)
    route, = items_of(result)
    assert route.attributes["destination"] == "目标餐厅"
    assert route.attributes["destination_source"] == "ui_target"
    assert route.attributes["destination_simulated"] is False


# --------------------------------------------------------------------- parking


def test_parking_mock_provenance_and_unknown_semantics(settings):
    runtime = create_runtime(settings)
    result = ok(run_tool(runtime, "parking_search", {"city": "上海", "limit": 2})[0])
    assert result.source == "mock"
    provenance = assert_result_provenance(result, "mock")
    assert provenance.provider == "fixture-parking"
    assert {"live_availability", "live_price", "opening_hours", "reservation"} <= set(
        provenance.unknowns)
    items = items_of(result)
    assert len(items) == 2
    assert_item_provenance_contract(items)
    for item in items:
        assert item.attributes["availability_kind"] == "simulated_snapshot"
        assert item.attributes["price_kind"] == "simulated_hourly"
        assert item.attributes["catalog_version"] == "w05-mock-1"
        assert item.provenance is not None
        assert {"live_availability", "live_price", "opening_hours", "reservation"} <= set(
            item.provenance.unknowns)
    assert "非实时" in result.text
    assert "不支持预约" in result.text
    for claim in FORBIDDEN_PARKING_CLAIMS:
        assert claim not in result.text


def test_live_parking_generic_cost_is_not_an_hourly_tariff(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: place_response(
        poi_row("B0FFP1", "测试停车场", "121.470000,31.230000", typecode="011100",
                distance="700", rating="4.2", cost="18"),
    ))
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "parking_search", {"city": "上海"})[0])
    assert result.source == "real" and result.degraded is False
    assert_result_provenance(result, "real")
    item, = items_of(result)
    assert item.attributes["price_cny"] is None
    assert "18元" not in result.text and "元/小时" not in result.text
    assert "未返回空位" in result.text
    assert "不支持预约" in result.text
    assert item.provenance is not None
    assert {"price_cny", "available_spaces", "total_spaces", "open_24h"} <= set(
        item.provenance.unknowns)
    assert "available_spaces" not in item.attributes
    for claim in FORBIDDEN_PARKING_CLAIMS:
        assert claim not in result.text


def test_live_parking_price_sort_does_not_invent_tariffs(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: place_response(
        poi_row("B0FFP1", "测试停车场", "121.470000,31.230000", distance="700", cost="18"),
    ))
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "parking_search",
                         {"city": "上海", "sort_by": "price"})[0])
    assert "未按价格排序" in result.text
    assert "元/小时" not in result.text


def test_parking_detail_unknown_24h_and_price_kind(settings):
    runtime = create_runtime(settings)
    closed = ok(run_tool(runtime, "parking_detail", {"lot_id": "parking-bj-02"})[0])
    assert closed.source == "mock"
    assert_result_provenance(closed, "mock")
    assert "24小时开放：否（仅表示未标注24小时营业，营业时间未知）" in closed.text
    assert "不支持预约" in closed.text

    open_lot = ok(run_tool(runtime, "parking_detail", {"lot_id": "parking-sh-01"})[0])
    assert "24小时开放：是" in open_lot.text
    assert "价格性质：模拟小时价（非实时）" in open_lot.text
    assert "空位数据：模拟快照（非实时）" in open_lot.text
    for claim in FORBIDDEN_PARKING_CLAIMS:
        assert claim not in open_lot.text


def test_live_parking_detail_from_verified_target_keeps_provenance(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: place_response(
        poi_row("B0FFP2", "测试停车场", "121.470000,31.230000", typecode="011100",
                distance="700", rating="4.2", cost="18"),
    ))
    runtime = create_runtime(live_keyed(settings))
    listed = ok(run_tool(runtime, "parking_search", {"city": "上海"})[0])
    target, = items_of(listed)
    detail = ok(run_tool(runtime, "parking_detail", {}, ui_target=entry_for(target))[0])
    assert detail.source == "real"
    provenance = assert_result_provenance(detail, "real")
    assert provenance.provider == "amap"
    assert "高德未返回停车位空余、营业时间与可靠的小时停车费" in detail.text
    assert "不支持预约" in detail.text
    assert "元/小时" not in detail.text


def test_parking_live_empty_result_is_real_and_labelled(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: place_response())
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "parking_search", {"area": "东门"})[0])
    assert result.source == "real" and result.degraded is False
    assert result.detail is None
    assert result.data is not None and result.data.items == ()
    assert_result_provenance(result, "real")
    assert "未找到" in result.text


def test_parking_live_failure_degrades_with_consistent_provenance(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: httpx.Response(500))
    runtime = create_runtime(live_keyed(settings))
    result = ok(run_tool(runtime, "parking_search", {"city": "上海"})[0])
    assert result.source == "mock" and result.degraded is True
    assert result.detail == "amap_unavailable"
    provenance = assert_result_provenance(result, "mock")
    assert provenance.degraded is True
    assert "模拟停车场" in result.text and "可稍后重试" in result.text
    assert_item_provenance_contract(items_of(result))


# --------------------------------------------------------- cross-cutting safety


def test_mock_services_never_open_http_clients(settings, monkeypatch):
    forbid_network(monkeypatch)
    runtime = create_runtime(settings)
    for tool, arguments in (
        ("navigation_poi", {"keywords": "公园", "city": "上海"}),
        ("navigation_route", {"destination": "云杉公园", "city": "上海"}),
        ("parking_search", {"city": "上海"}),
        ("parking_detail", {"lot_id": "parking-sh-01"}),
        ("weather_lookup", {"city": "上海"}),
    ):
        result = ok(run_tool(runtime, tool, arguments)[0])
        assert result.source == "mock"


def test_structured_items_are_contract_safe_and_unique(settings):
    runtime = create_runtime(settings)
    for tool, arguments in (
        ("navigation_poi", {"keywords": "park", "city": "上海"}),
        ("navigation_route", {"destination": "云杉公园", "city": "上海"}),
        ("parking_search", {"city": "上海", "limit": 5}),
    ):
        result = ok(run_tool(runtime, tool, arguments)[0])
        assert_item_provenance_contract(items_of(result))
        identifiers = [item.id for item in items_of(result)]
        assert len(identifiers) == len(set(identifiers))
        for item in items_of(result):
            assert item.attributes.get("domain") in {"navigation", "parking"}
        assert_result_provenance(result, "mock")


def test_fixture_catalog_metadata_is_used_by_mock_provenance(settings):
    # Mock items advertise the self-authored catalogue version so a reviewer can
    # tell the simulated snapshot apart from provider data.  Weather stays a
    # step-level card, so its version lives on the module constant instead.
    runtime = create_runtime(settings)
    assert weather_module.MOCK_CATALOG_VERSION == "w05-mock-1"
    weather = ok(run_tool(runtime, "weather_lookup", {"city": "上海"})[0])
    assert weather.data is None
    assert_result_provenance(weather, "mock")
    for tool, arguments in (
        ("navigation_poi", {"keywords": "公园"}),
        ("parking_search", {"city": "上海"}),
    ):
        result = ok(run_tool(runtime, tool, arguments)[0])
        for item in items_of(result):
            assert item.attributes.get("catalog_version") == "w05-mock-1"


def test_weather_lookup_does_not_add_unsupported_condition_enums(settings):
    runtime = create_runtime(settings)
    for city in ("上海", "天津", "青岛", "广州"):
        result = ok(run_tool(runtime, "weather_lookup", {"city": city})[0])
        assert result.weather in ("rain", "clear", "cloudy", "snow", "unknown")
    # The frozen enum has exactly these values; fog/sleet are not new enum members.
    from drivemind.contracts import WeatherCondition

    assert set(WeatherCondition.__args__) == {"rain", "clear", "cloudy", "snow", "unknown"}


def test_mock_fixture_data_is_still_the_self_authored_catalog():
    parking = json.loads((DATA / "parking.json").read_text(encoding="utf-8"))["items"]
    navigation = json.loads((DATA / "navigation.json").read_text(encoding="utf-8"))["items"]
    assert len(parking) == 12 and len(navigation) == 12
    assert {row["city"] for row in parking} == {row["city"] for row in navigation}
    assert len(fixture_items("parking")) == len(parking)
