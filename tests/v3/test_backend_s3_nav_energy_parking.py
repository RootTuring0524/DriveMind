"""S3 backend tests for the DSH navigation, energy and parking domains.

All provider traffic is local: AMap calls are replaced with an
``httpx.MockTransport`` or made impossible by a missing key, so these tests
never reach the network. Retrieved values are asserted against the mock
response or the self-authored fixture; nothing is derived from the network.
"""

import asyncio
import json
import re
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import (
    Domain,
    Fault,
    ListItem,
    Location,
    Mode,
    PlaceItem,
    Plan,
    RouteItem,
    ToolResult,
    TurnRequest,
    Vehicle,
    ViewEntry,
)
from drivemind.core.state import Session
from drivemind.services.energy import EnergyDetail, EnergyQuery
from drivemind.services.navigation import NavigationQuery, NavigationRoute
from drivemind.services.parking import ParkingDetail, ParkingQuery

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "drivemind" / "services" / "data"
ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
FAKE_KEY = "fake-amap-web-key-not-real-0001"

DOMAIN_OF = {
    "navigation_poi": "navigation",
    "navigation_route": "navigation",
    "energy_charging": "energy",
    "energy_station_detail": "energy",
    "parking_search": "parking",
    "parking_detail": "parking",
}
PROVIDER_OF = {
    "navigation_poi": "fixture-navigation",
    "navigation_route": "fixture-navigation",
    "energy_charging": "fixture-energy",
    "parking_search": "fixture-parking",
}
DEV_CASES = (
    ("navigation_poi", {"keywords": "公园", "limit": 3}),
    ("navigation_route", {"destination": "云杉公园", "city": "上海"}),
    ("energy_charging", {"city": "上海", "limit": 3}),
    ("energy_station_detail", {"station_id": "energy-sh-01"}),
    ("parking_search", {"city": "北京", "limit": 3}),
    ("parking_detail", {"lot_id": "parking-bj-01"}),
)
DETAIL_TOOLS = {"energy_station_detail", "parking_detail"}
QUERY_TOOLS = {"navigation_poi", "energy_charging", "parking_search"}


# --------------------------------------------------------------------------- helpers


@pytest.fixture
def settings(tmp_path):
    return Settings(catalog="all10", ledger_path=tmp_path / "ledger.jsonl")


@pytest.fixture(scope="module")
def catalogs():
    return {
        name: json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))
        for name in ("navigation", "energy", "parking")
    }


def live_keyed(settings):
    return replace(settings, mode=Mode.LIVE, amap_web_key=SecretStr(FAKE_KEY))


def step(tool, arguments, step_id="s1"):
    return {"id": step_id, "tool": tool, "arguments": arguments}


def execute(runtime, steps, *, ui_target=None, session=None, fault=None):
    plan = Plan.model_validate({"steps": list(steps)})
    session = session if session is not None else Session()
    outcomes = asyncio.run(runtime.executor.execute(plan, session, uuid4(), "driver", fault,
                                                    ui_target=ui_target))
    return outcomes, session


def run_one(runtime, tool, arguments, **kwargs):
    outcomes, session = execute(runtime, [step(tool, arguments)], **kwargs)
    return outcomes[0], session


def items_of(outcome):
    assert outcome.result is not None, outcome.code
    assert outcome.result.data is not None
    return outcome.result.data.items


def install_amap_transport(monkeypatch, handler):
    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient",
        lambda **params: async_client(transport=httpx.MockTransport(handler), **params),
    )


def assert_scalar_attributes(item):
    for key, value in item.attributes.items():
        assert ID_PATTERN.fullmatch(key), key
        assert value is None or isinstance(value, (str, int, float, bool)), (item.id, key, value)


def assert_plain_text(text):
    """User-facing text must not expose raw JSON or internal key names."""
    assert text
    for marker in ("{", "}", '"', "items", "attributes"):
        assert marker not in text, (marker, text)


def assert_place_items(items, *, domain, provider):
    assert items
    assert len({item.id for item in items}) == len(items)
    for item in items:
        assert isinstance(item, PlaceItem)
        assert item.kind == "poi"
        assert ID_PATTERN.fullmatch(item.id)
        assert item.source == "mock"
        assert item.provider == provider
        assert item.attributes["domain"] == domain
        assert_scalar_attributes(item)
        assert item.location.crs == "gcj02"
        assert -180 <= item.location.longitude <= 180
        assert -90 <= item.location.latitude <= 90


def assert_route_item(outcome):
    items = items_of(outcome)
    assert len(items) == 1
    route = items[0]
    assert isinstance(route, RouteItem)
    assert route.kind == "route"
    assert ID_PATTERN.fullmatch(route.id)
    assert route.source == "mock"
    assert route.provider == "fixture-navigation"
    assert route.attributes["domain"] == "navigation"
    assert isinstance(route.attributes["destination"], str) and route.attributes["destination"]
    assert route.attributes["origin_simulated"] is True
    assert_scalar_attributes(route)
    assert not {"row", "number", "available"} & set(route.attributes)
    assert route.geometry.crs == "gcj02"
    assert len(route.geometry.points) >= 2
    assert route.distance_m >= 1 and route.duration_s >= 1
    assert "模拟路线" in outcome.result.text
    assert "模拟起点" in outcome.result.text
    return route


def search_ids(runtime, tool, arguments):
    outcome, _ = run_one(runtime, tool, arguments)
    assert outcome.status == "succeeded", outcome.code
    return [item.id for item in items_of(outcome)]


def assert_ordered(items, key, *, reverse=False):
    pairs = [(float(item.attributes[key]), item.id) for item in items]
    expected = sorted(pairs, key=lambda pair: (-pair[0] if reverse else pair[0], pair[1]))
    assert pairs == expected


def target_place(domain, *, kind="poi", label="跨域目标地点", item_id="target-01"):
    return PlaceItem(
        kind=kind, id=f"{domain}-{item_id}", label=label, source="mock", provider=f"fixture-{domain}",
        location=Location(longitude=121.47, latitude=31.23, crs="gcj02"), address="测试路1号",
        attributes={"domain": domain, "distance_m": 600, "rating": 4.5, "price_cny": 6},
    )


def target_entry(item):
    return ViewEntry(id="s1.target", label=item.label, source=item.source, item=item)


# ------------------------------------------------------------------- registration


def test_all10_registers_the_six_extension_tools(settings):
    expected = {
        "navigation_poi": (Domain.NAVIGATION, NavigationQuery),
        "navigation_route": (Domain.NAVIGATION, NavigationRoute),
        "energy_charging": (Domain.ENERGY, EnergyQuery),
        "energy_station_detail": (Domain.ENERGY, EnergyDetail),
        "parking_search": (Domain.PARKING, ParkingQuery),
        "parking_detail": (Domain.PARKING, ParkingDetail),
    }
    runtime = create_runtime(settings)
    for name, (domain, parameters) in expected.items():
        tool = runtime.registry.get(name)
        assert tool is not None, name
        assert tool.domain == domain
        assert tool.parameters is parameters
        assert tool.description
        assert callable(tool.run)
        schema = next(row for row in runtime.registry.schemas() if row["name"] == name)
        assert schema["domain"] == domain.value
        assert schema["parameters"]["title"] == parameters.__name__
    assert sum(row["name"] in expected for row in runtime.registry.schemas()) == 6

    base_runtime = create_runtime(replace(settings, catalog="base3"))
    for name in expected:
        assert base_runtime.registry.get(name) is None


def test_parameter_models_lock_the_router_contract():
    assert set(NavigationQuery.model_fields) == {"keywords", "city", "sort_by", "limit"}
    # Multi-route follow-ups extend the existing route tool with two additive
    # optional fields; the locked set still pins the complete public schema.
    assert set(NavigationRoute.model_fields) == {
        "destination", "city", "origin", "item_id", "selection", "route_index",
    }
    assert NavigationRoute.model_validate({}).selection is None
    assert NavigationRoute.model_validate({}).route_index is None
    assert set(EnergyQuery.model_fields) == {"city", "near", "connector", "min_available", "sort_by", "limit"}
    assert set(EnergyDetail.model_fields) == {"station_id"}
    assert set(ParkingQuery.model_fields) == {"city", "area", "sort_by", "limit"}
    assert set(ParkingDetail.model_fields) == {"lot_id"}


# ----------------------------------------------------------- execution and contract


@pytest.mark.parametrize("tool, arguments", DEV_CASES)
def test_dev_mode_tool_contract(settings, tool, arguments):
    runtime = create_runtime(settings)
    outcome, session = run_one(runtime, tool, arguments)
    assert outcome.status == "succeeded", outcome.code
    assert outcome.invoked is True
    result = outcome.result
    assert isinstance(result, ToolResult)
    assert result.source == "mock"
    assert result.degraded is False
    assert result.detail is None
    assert_plain_text(result.text)
    assert not session.operations
    assert session.vehicle.revision == 0

    if tool == "navigation_route":
        assert_route_item(outcome)
    elif tool in DETAIL_TOOLS:
        assert result.data is None or result.data.items == ()
        assert "详情" in result.text
        assert "模拟数据" in result.text
        assert "提供方：fixture-" in result.text
    else:
        items = items_of(outcome)
        assert_place_items(items, domain=DOMAIN_OF[tool], provider=PROVIDER_OF[tool])
        assert "找到" in result.text


@pytest.mark.parametrize("tool, arguments", DEV_CASES)
def test_contest_mode_is_mock_without_degradation(settings, tool, arguments):
    runtime = create_runtime(replace(settings, mode=Mode.CONTEST))
    outcome, _ = run_one(runtime, tool, arguments)
    assert outcome.status == "succeeded", outcome.code
    assert outcome.result.source == "mock"
    assert outcome.result.degraded is False
    assert outcome.result.detail is None


def test_repeated_plan_is_deterministic(settings):
    runtime = create_runtime(settings)
    steps = [
        step("navigation_poi", {"keywords": "nav", "sort_by": "rating", "limit": 5}, "nav"),
        step("navigation_route", {"destination": "云杉公园", "city": "上海"}, "route"),
        step("energy_charging", {"sort_by": "price", "limit": 5}, "energy"),
        step("parking_search", {"sort_by": "price", "limit": 5}, "parking"),
    ]

    def fingerprint(outcomes):
        return [
            (
                outcome.step_id,
                outcome.status,
                outcome.result.source,
                outcome.result.text,
                tuple(
                    (item.id, item.kind, item.source, item.provider, tuple(sorted(item.attributes.items())))
                    for item in (outcome.result.data.items if outcome.result.data else ())
                ),
            )
            for outcome in outcomes
        ]

    first, _ = execute(runtime, steps)
    second, _ = execute(runtime, steps)
    assert [outcome.status for outcome in first] == ["succeeded"] * 4
    assert [outcome.status for outcome in second] == ["succeeded"] * 4
    assert fingerprint(first) == fingerprint(second)
    assert [item.id for item in items_of(first[0])] == [item.id for item in items_of(second[0])]


# --------------------------------------------------------------------- deterministic ordering


def test_navigation_distance_tie_breaks_by_id(settings):
    runtime = create_runtime(settings)
    assert search_ids(runtime, "navigation_poi",
                      {"keywords": "sh", "city": "上海", "sort_by": "distance", "limit": 5}) == [
        "nav-sh-01", "nav-sh-02",
    ]


def test_navigation_rating_tie_breaks_by_id(settings):
    runtime = create_runtime(settings)
    assert search_ids(runtime, "navigation_poi",
                      {"keywords": "bj", "city": "北京", "sort_by": "rating", "limit": 5}) == [
        "nav-bj-01", "nav-bj-02",
    ]


def test_navigation_rating_sorted_descending_with_stable_ties(settings):
    runtime = create_runtime(settings)
    outcome, _ = run_one(runtime, "navigation_poi", {"keywords": "nav", "sort_by": "rating", "limit": 10})
    items = items_of(outcome)
    assert len(items) == 10
    assert_ordered(items, "rating", reverse=True)


def test_energy_sorting_and_filter_ties(settings):
    runtime = create_runtime(settings)
    assert search_ids(runtime, "energy_charging",
                      {"city": "上海", "sort_by": "distance", "limit": 5}) == [
        "energy-sh-01", "energy-sh-02",
    ]
    assert search_ids(runtime, "energy_charging",
                      {"city": "北京", "sort_by": "price", "limit": 5}) == [
        "energy-bj-01", "energy-bj-02",
    ]
    assert search_ids(runtime, "energy_charging",
                      {"city": "杭州", "sort_by": "rating", "limit": 5}) == [
        "energy-hz-01", "energy-hz-02",
    ]
    outcome, _ = run_one(runtime, "energy_charging", {"sort_by": "price", "limit": 10})
    assert_ordered(items_of(outcome), "price_cny")


def test_energy_connector_availability_and_near_filters(settings):
    runtime = create_runtime(settings)
    fast, _ = run_one(runtime, "energy_charging", {"connector": "fast", "limit": 10})
    fast_ids = [item.id for item in items_of(fast)]
    assert "energy-cd-02" not in fast_ids
    assert all(item.attributes["fast_chargers"] >= 1 for item in items_of(fast))

    slow, _ = run_one(runtime, "energy_charging", {"connector": "slow", "limit": 10})
    slow_ids = [item.id for item in items_of(slow)]
    assert "energy-sh-02" not in slow_ids
    assert all(item.attributes["slow_chargers"] >= 1 for item in items_of(slow))

    assert search_ids(runtime, "energy_charging", {"min_available": 6, "limit": 10}) == [
        "energy-bj-01", "energy-sz-01",
    ]
    assert search_ids(runtime, "energy_charging", {"near": "科技园", "limit": 10}) == ["energy-hz-01"]


def test_parking_sorting_ties_and_area_filter(settings):
    runtime = create_runtime(settings)
    assert search_ids(runtime, "parking_search", {"city": "上海", "sort_by": "distance", "limit": 5}) == [
        "parking-sh-01", "parking-sh-02",
    ]
    assert search_ids(runtime, "parking_search", {"city": "北京", "sort_by": "price", "limit": 5}) == [
        "parking-bj-01", "parking-bj-02",
    ]
    assert search_ids(runtime, "parking_search", {"area": "步行街", "limit": 5}) == ["parking-gz-02"]
    outcome, _ = run_one(runtime, "parking_search", {"sort_by": "distance", "limit": 10})
    assert_ordered(items_of(outcome), "distance_m")


def test_mock_city_filter_limits_results(settings):
    runtime = create_runtime(settings)
    for tool, arguments, city in (
        ("navigation_poi", {"keywords": "nav", "city": "杭州"}, "杭州"),
        ("energy_charging", {"city": "成都"}, "成都"),
        ("parking_search", {"city": "深圳"}, "深圳"),
    ):
        outcome, _ = run_one(runtime, tool, arguments)
        items = items_of(outcome)
        assert items
        assert all(item.attributes["city"] == city for item in items)


def test_limit_caps_results_without_reordering(settings):
    runtime = create_runtime(settings)
    full = search_ids(runtime, "navigation_poi", {"keywords": "nav", "sort_by": "distance", "limit": 10})
    short = search_ids(runtime, "navigation_poi", {"keywords": "nav", "sort_by": "distance", "limit": 3})
    assert len(short) == 3
    assert short == full[:3]
    assert search_ids(runtime, "energy_charging", {"limit": 1}) == ["energy-bj-01"]


# ------------------------------------------------------------------ provenance and degradation


@pytest.mark.parametrize("tool, arguments", (
    ("navigation_poi", {"keywords": "公园"}),
    ("navigation_route", {"destination": "云杉公园", "origin": "上海站"}),
    ("energy_charging", {"city": "上海"}),
    ("parking_search", {"city": "北京"}),
))
def test_live_without_key_degrades_to_labelled_mock(settings, tool, arguments):
    runtime = create_runtime(replace(settings, mode=Mode.LIVE))
    outcome, session = run_one(runtime, tool, arguments)
    assert outcome.status == "succeeded", outcome.code
    result = outcome.result
    assert result.source == "mock"
    assert result.degraded is True
    assert result.detail == "amap_not_configured"
    assert "模拟" in result.text
    assert not session.operations


@pytest.mark.parametrize("tool, arguments", (
    ("navigation_poi", {"keywords": "公园"}),
    ("navigation_route", {"destination": "云杉公园", "origin": "上海站"}),
    ("energy_charging", {"city": "上海"}),
    ("parking_search", {"city": "北京"}),
))
def test_live_http_failure_degrades_to_mock(settings, monkeypatch, tool, arguments):
    requests = []

    def handler(request):
        requests.append(request.url.path)
        return httpx.Response(500)

    install_amap_transport(monkeypatch, handler)
    runtime = create_runtime(live_keyed(settings))
    outcome, session = run_one(runtime, tool, arguments)
    assert outcome.status == "succeeded", outcome.code
    result = outcome.result
    assert result.source == "mock"
    assert result.degraded is True
    assert result.detail == "amap_unavailable"
    assert requests
    assert not session.operations
    assert session.vehicle.revision == 0


def test_live_poi_uses_real_amap_fields(settings, monkeypatch):
    def handler(request):
        assert request.url.path == "/v3/place/text"
        assert request.url.params["keywords"] == "公园"
        assert request.url.params["city"] == "上海"
        assert request.url.params["offset"] == "10"
        return httpx.Response(200, json={"status": "1", "pois": [{
            "id": "B0FFFAKE001",
            "name": "测试公园",
            "address": "测试路1号",
            "location": "121.473701,31.230416",
            "typecode": "110101",
            "distance": "800",
            "biz_ext": {"rating": "4.6", "cost": "25"},
        }]})

    install_amap_transport(monkeypatch, handler)
    runtime = create_runtime(live_keyed(settings))
    outcome, _ = run_one(runtime, "navigation_poi",
                         {"keywords": "公园", "city": "上海", "sort_by": "rating", "limit": 3})
    assert outcome.status == "succeeded", outcome.code
    result = outcome.result
    assert result.source == "real"
    assert result.degraded is False
    assert result.detail is None
    items = items_of(outcome)
    assert len(items) == 1
    item = items[0]
    assert item.id == "amap-b0fffake001"
    assert item.label == "测试公园"
    assert item.address == "测试路1号"
    assert item.source == "real"
    assert item.provider == "amap"
    assert item.kind == "poi"
    assert item.location.crs == "gcj02"
    assert item.location.longitude == 121.473701
    assert item.location.latitude == 31.230416
    # Only fields the provider returned; no fabricated attribute sneaks in.
    assert set(item.attributes) == {"domain", "distance_m", "rating", "price_cny", "typecode"}
    assert item.attributes["domain"] == "navigation"
    assert item.attributes["distance_m"] == 800
    assert item.attributes["rating"] == 4.6
    assert item.attributes["price_cny"] == 25.0
    assert item.attributes["typecode"] == "110101"
    assert "测试公园" in result.text and "800米" in result.text
    assert_plain_text(result.text)


def test_live_route_uses_real_amap_geometry(settings, monkeypatch):
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/v3/place/text":
            keyword = request.url.params["keywords"]
            if keyword == "上海站":
                return httpx.Response(200, json={"status": "1", "pois": [{
                    "id": "B0FFFAKE001",
                    "name": "上海站",
                    "address": "秣陵路303号",
                    "location": "121.4550,31.2490",
                    "typecode": "150200",
                    "distance": "0",
                }]})
            assert keyword == "云杉公园"
            return httpx.Response(200, json={"status": "1", "pois": [{
                "id": "B0FFFAKE002",
                "name": "云杉公园",
                "address": "湖滨大道12号",
                "location": "121.4805,31.2350",
                "typecode": "110101",
                "distance": "900",
            }]})
        assert request.url.path == "/v3/direction/driving"
        assert request.url.params["origin"] == "121.455000,31.249000"
        assert request.url.params["destination"] == "121.480500,31.235000"
        assert request.url.params["extensions"] == "base"
        return httpx.Response(200, json={"status": "1", "route": {"paths": [{
            "distance": "3200",
            "duration": "600",
            "steps": [{"polyline": "121.455000,31.249000;121.480000,31.235000;121.480500,31.235000"}],
        }]}})

    install_amap_transport(monkeypatch, handler)
    runtime = create_runtime(live_keyed(settings))
    outcome, _ = run_one(runtime, "navigation_route",
                         {"destination": "云杉公园", "origin": "上海站", "city": "上海"})
    assert outcome.status == "succeeded", outcome.code
    assert calls == ["/v3/place/text", "/v3/place/text", "/v3/direction/driving"]
    result = outcome.result
    assert result.source == "real"
    assert result.degraded is False
    route = items_of(outcome)[0]
    assert isinstance(route, RouteItem)
    assert route.source == "real"
    assert route.provider == "amap"
    assert route.distance_m == 3200
    assert route.duration_s == 600
    assert route.geometry.crs == "gcj02"
    assert len(route.geometry.points) == 3
    assert route.geometry.points[0].longitude == 121.455
    assert route.geometry.points[0].latitude == 31.249
    assert route.geometry.points[-1].longitude == 121.4805
    assert route.geometry.points[-1].latitude == 31.235
    assert route.attributes["destination"] == "云杉公园"
    assert route.attributes["origin_simulated"] is False
    assert route.attributes["destination_simulated"] is False
    assert "3.2公里" in result.text
    assert "10分钟" in result.text
    assert "模拟路线" not in result.text
    assert_plain_text(result.text)


def test_live_route_without_origin_asks_for_origin_without_fake_position(settings):
    runtime = create_runtime(live_keyed(settings))
    outcome, _ = run_one(runtime, "navigation_route", {"destination": "云杉公园", "city": "上海"})
    assert outcome.status == "succeeded", outcome.code
    result = outcome.result
    assert result.source == "real"
    assert result.degraded is True
    assert result.detail == "origin_required"
    assert "出发地" in result.text
    assert "模拟起点" not in result.text
    assert result.data is None or not result.data.items



@pytest.mark.parametrize("tool, arguments", (
    ("navigation_poi", {"keywords": "公园"}),
    ("energy_charging", {"city": "上海"}),
    ("parking_search", {"area": "东门"}),
))
def test_live_empty_pois_returns_real_empty_result(settings, monkeypatch, tool, arguments):
    def handler(request):
        return httpx.Response(200, json={"status": "1", "pois": []})

    install_amap_transport(monkeypatch, handler)
    runtime = create_runtime(live_keyed(settings))
    outcome, _ = run_one(runtime, tool, arguments)
    assert outcome.status == "succeeded", outcome.code
    result = outcome.result
    assert result.source == "real"
    assert result.degraded is False
    assert result.detail is None
    assert result.data is not None and result.data.items == ()
    assert "未找到" in result.text


@pytest.mark.parametrize("tool, arguments, fabricated", (
    ("energy_charging", {"city": "上海"}, ("available_chargers", "fast_chargers", "slow_chargers")),
    ("parking_search", {"city": "上海"}, ("available_spaces", "total_spaces", "open_24h")),
))
def test_live_search_does_not_fabricate_availability(settings, monkeypatch, tool, arguments,
                                                     fabricated):
    def handler(request):
        return httpx.Response(200, json={"status": "1", "pois": [{
            "id": "B0FFFAKE003",
            "name": "测试地点",
            "address": "测试路2号",
            "location": "121.470000,31.230000",
            "typecode": "011100",
            "distance": "700",
            "biz_ext": {"rating": "4.2", "cost": "8"},
        }]})

    install_amap_transport(monkeypatch, handler)
    outcome, _ = run_one(create_runtime(live_keyed(settings)), tool, arguments)
    assert outcome.status == "succeeded", outcome.code
    item = items_of(outcome)[0]
    assert item.source == "real" and item.provider == "amap"
    assert set(item.attributes) == {"domain", "distance_m", "rating", "price_cny", "typecode"}
    for name in fabricated:
        assert name not in item.attributes


def test_live_energy_notes_unfiltered_connector_and_availability(settings, monkeypatch):
    def handler(request):
        assert request.url.path == "/v3/place/text"
        assert request.url.params["keywords"] == "充电站 东门"
        return httpx.Response(200, json={"status": "1", "pois": [{
            "id": "B0FFFAKE004",
            "name": "测试充电站",
            "address": "测试路3号",
            "location": "121.471000,31.231000",
            "typecode": "011100",
            "distance": "640",
            "biz_ext": {"rating": "4.1", "cost": "1.5"},
        }]})

    install_amap_transport(monkeypatch, handler)
    outcome, _ = run_one(
        create_runtime(live_keyed(settings)), "energy_charging",
        {"city": "上海", "near": "东门", "connector": "fast", "min_available": 5},
    )
    assert outcome.status == "succeeded", outcome.code
    assert outcome.result.source == "real"
    text = outcome.result.text
    assert "高德未返回充电类型，未按类型过滤。" in text
    assert "高德未返回可用充电桩数量，未按可用数过滤。" in text
    item = items_of(outcome)[0]
    assert "available_chargers" not in item.attributes


# ------------------------------------------------------------------------- UI targets


@pytest.mark.parametrize("domain, kind", (
    ("navigation", "poi"),
    ("dining", "dining"),
    ("energy", "poi"),
    ("parking", "poi"),
))
def test_navigation_route_accepts_cross_domain_ui_target(settings, domain, kind):
    runtime = create_runtime(settings)
    item = target_place(domain, kind=kind)
    outcome, session = run_one(runtime, "navigation_route", {}, ui_target=target_entry(item))
    assert outcome.status == "succeeded", outcome.code
    result = outcome.result
    assert result.source == "mock"
    route = items_of(outcome)[0]
    assert route.attributes["destination"] == item.label
    assert route.attributes["destination_simulated"] is False
    assert route.attributes["origin_simulated"] is True
    assert item.label in result.text
    assert not session.operations
    assert session.vehicle.revision == 0


def test_navigation_route_accepts_matching_item_id(settings):
    runtime = create_runtime(settings)
    item = target_place("dining", kind="dining")
    outcome, _ = run_one(runtime, "navigation_route", {"item_id": item.id},
                         ui_target=target_entry(item))
    assert outcome.status == "succeeded", outcome.code
    assert items_of(outcome)[0].attributes["destination"] == item.label


def test_navigation_route_rejects_mismatched_item_id(settings):
    runtime = create_runtime(settings)
    item = target_place("dining", kind="dining")
    outcome, _ = run_one(runtime, "navigation_route", {"item_id": "other-item"},
                         ui_target=target_entry(item))
    assert outcome.status == "failed"
    assert outcome.code == "ui_target_invalid"


def test_navigation_route_rejects_bare_item_id(settings):
    runtime = create_runtime(settings)
    outcome, _ = run_one(runtime, "navigation_route", {"item_id": "nav-sh-01"})
    assert outcome.status == "failed"
    assert outcome.code == "ui_target_invalid"


def test_navigation_route_rejects_manual_domain_target(settings):
    runtime = create_runtime(settings)
    manual = ListItem(
        kind="item", id="manual-001", label="手册条目", source="mock", provider="fixture-manual",
        attributes={"domain": "manual"},
    )
    outcome, _ = run_one(runtime, "navigation_route", {},
                         ui_target=ViewEntry(id="s1.manual-001", label=manual.label,
                                             source=manual.source, item=manual))
    assert outcome.status == "failed"
    assert outcome.code == "ui_target_invalid"


def test_navigation_route_requires_destination(settings):
    runtime = create_runtime(settings)
    outcome, session = run_one(runtime, "navigation_route", {})
    assert outcome.status == "failed"
    assert outcome.code == "route_destination_required"
    assert not session.operations


def test_energy_detail_from_ui_target(settings):
    runtime = create_runtime(settings)
    item = PlaceItem(
        kind="poi", id="energy-target-01", label="目标充电站", source="mock",
        provider="fixture-energy",
        location=Location(longitude=121.46, latitude=31.23, crs="gcj02"), address="云杉路88号",
        attributes={
            "domain": "energy", "distance_m": 720, "price_cny": 1.6, "rating": 4.6,
            "fast_chargers": 6, "slow_chargers": 4, "available_chargers": 5,
            "connector_types": "fast、slow", "hours": "24小时",
        },
    )
    outcome, session = run_one(runtime, "energy_station_detail", {}, ui_target=target_entry(item))
    assert outcome.status == "succeeded", outcome.code
    result = outcome.result
    assert result.source == "mock"
    assert result.data is None or result.data.items == ()
    for fragment in ("目标充电站详情", "地址：云杉路88号", "电价：1.6元/度", "快充桩：6个",
                     "充电接口：快充、慢充", "模拟数据", "fixture-energy"):
        assert fragment in result.text, fragment
    assert_plain_text(result.text)
    assert not session.operations


def test_energy_detail_fixture_lookup_and_unknown_id(settings):
    runtime = create_runtime(settings)
    outcome, _ = run_one(runtime, "energy_station_detail", {"station_id": "energy-sh-01"})
    assert outcome.status == "succeeded", outcome.code
    assert outcome.result.source == "mock"
    assert "星港购物中心充电站" in outcome.result.text
    assert "电价：1.6元/度" in outcome.result.text
    assert "fixture-energy" in outcome.result.text

    missing, _ = run_one(runtime, "energy_station_detail", {"station_id": "energy-missing"})
    assert missing.status == "failed"
    assert missing.code == "station_not_found"


def test_parking_detail_from_ui_target(settings):
    runtime = create_runtime(settings)
    item = PlaceItem(
        kind="poi", id="parking-target-01", label="目标停车场", source="mock",
        provider="fixture-parking",
        location=Location(longitude=121.45, latitude=31.23, crs="gcj02"), address="云杉路88号",
        attributes={
            "domain": "parking", "distance_m": 600, "price_cny": 12, "total_spaces": 480,
            "available_spaces": 86, "rating": 4.5, "open_24h": True,
        },
    )
    outcome, _ = run_one(runtime, "parking_detail", {}, ui_target=target_entry(item))
    assert outcome.status == "succeeded", outcome.code
    text = outcome.result.text
    for fragment in ("目标停车场详情", "停车费：12元/小时", "总车位：480个",
                     "空余车位：86个", "24小时开放：是", "fixture-parking"):
        assert fragment in text, fragment
    assert_plain_text(text)


def test_parking_detail_fixture_lookup_and_unknown_id(settings):
    runtime = create_runtime(settings)
    outcome, _ = run_one(runtime, "parking_detail", {"lot_id": "parking-bj-01"})
    assert outcome.status == "succeeded", outcome.code
    assert "青禾广场停车场" in outcome.result.text
    assert "空余车位：35个" in outcome.result.text

    missing, _ = run_one(runtime, "parking_detail", {"lot_id": "parking-missing"})
    assert missing.status == "failed"
    assert missing.code == "lot_not_found"


@pytest.mark.parametrize("tool, domain, kind, arguments", (
    ("energy_station_detail", "navigation", "poi", {"station_id": "energy-sh-01"}),
    ("parking_detail", "energy", "poi", {"lot_id": "parking-sh-01"}),
))
def test_detail_rejects_wrong_domain_target(settings, tool, domain, kind, arguments):
    runtime = create_runtime(settings)
    item = target_place(domain, kind=kind)
    outcome, _ = run_one(runtime, tool, arguments, ui_target=target_entry(item))
    assert outcome.status == "failed"
    assert outcome.code == "ui_target_invalid"


@pytest.mark.parametrize("tool, arguments", (
    ("energy_station_detail", {"station_id": "energy-sh-01"}),
    ("parking_detail", {"lot_id": "parking-bj-01"}),
))
def test_live_detail_requires_ui_target(settings, tool, arguments):
    runtime = create_runtime(replace(settings, mode=Mode.LIVE))
    outcome, _ = run_one(runtime, tool, arguments)
    assert outcome.status == "failed"
    assert outcome.code == "ui_target_missing"


# ------------------------------------------------------------------- state integrity


def test_tools_never_mutate_vehicle(settings):
    runtime = create_runtime(settings)
    steps = [step(tool, arguments, f"s{index}")
             for index, (tool, arguments) in enumerate(DEV_CASES, start=1)]
    outcomes, session = execute(runtime, steps)
    assert [outcome.status for outcome in outcomes] == ["succeeded"] * 6
    assert not session.operations
    assert session.vehicle.revision == 0
    assert session.vehicle == Vehicle()
    assert all(outcome.result.source == "mock" for outcome in outcomes)


def test_failed_step_does_not_block_independent_step(settings):
    runtime = create_runtime(settings)
    steps = [
        step("navigation_route", {"origin": "云杉公园"}, "bad"),
        step("parking_search", {"city": "北京"}, "park"),
    ]
    outcomes, session = execute(runtime, steps)
    assert [outcome.status for outcome in outcomes] == ["failed", "succeeded"]
    assert outcomes[0].code == "route_destination_required"
    assert outcomes[0].invoked is True
    assert outcomes[1].result.source == "mock"
    assert not session.operations
    assert session.vehicle.revision == 0


def test_injected_tool_fault_is_isolated(settings):
    runtime = create_runtime(settings)
    fault = Fault(kind="tool_failure", tool="navigation_poi")
    steps = [
        step("navigation_poi", {"keywords": "公园"}, "nav"),
        step("energy_charging", {"city": "上海"}, "energy"),
    ]
    outcomes, session = execute(runtime, steps, fault=fault)
    assert outcomes[0].status == "failed"
    assert outcomes[0].injected is True
    assert outcomes[0].invoked is False
    assert outcomes[0].code == "tool_failure"
    assert outcomes[1].status == "succeeded"
    assert outcomes[1].result.source == "mock"
    assert not session.operations
    assert session.vehicle.revision == 0


# ------------------------------------------------------------------------- secret handling


class LocalPlanner:
    """Deterministic planner used to exercise runtime.turn without a model call."""

    provider = "local-test"
    model = "local-test"

    def __init__(self, steps):
        self._steps = steps

    async def plan(self, messages, attempt):
        return Plan.model_validate({"steps": self._steps})


def test_live_degradation_does_not_leak_key_into_ledger(settings, monkeypatch):
    secret = "fake-amap-key-do-not-leak-0001"

    def handler(request):
        assert request.url.params["key"] == secret
        return httpx.Response(500)

    install_amap_transport(monkeypatch, handler)
    live = replace(settings, mode=Mode.LIVE, amap_web_key=SecretStr(secret))
    runtime = create_runtime(live, planner=LocalPlanner([step("navigation_poi", {"keywords": "公园"})]))
    result = asyncio.run(runtime.turn(TurnRequest(query="查找附近的公园")))

    assert result.status == "success"
    assert result.path == "slow"
    assert len(result.actual_calls) == 1
    assert result.actual_calls[0].result.source == "mock"
    assert result.actual_calls[0].result.degraded is True
    assert result.actual_calls[0].result.detail == "amap_unavailable"

    ledger = settings.ledger_path.read_text(encoding="utf-8")
    assert ledger
    assert secret not in ledger
    assert "amap_unavailable" in ledger


# --------------------------------------------------------------------------- fixtures


def test_fixture_catalog_is_complete_and_consistent(catalogs):
    cities = json.loads((DATA / "cities.json").read_text(encoding="utf-8"))
    assert len(cities) == 14
    required = {
        "navigation": {"id", "label", "city", "address", "longitude", "latitude",
                       "distance_m", "rating", "typecode", "tags"},
        "energy": {"id", "label", "city", "address", "longitude", "latitude", "distance_m",
                   "price_cny", "rating", "fast_chargers", "slow_chargers",
                   "available_chargers", "connector_types", "hours", "tags"},
        "parking": {"id", "label", "city", "address", "longitude", "latitude", "distance_m",
                    "price_cny", "total_spaces", "available_spaces", "rating", "open_24h", "tags"},
    }
    numeric = {
        "navigation": {"longitude", "latitude", "distance_m", "rating"},
        "energy": {"longitude", "latitude", "distance_m", "price_cny", "rating",
                   "fast_chargers", "slow_chargers", "available_chargers"},
        "parking": {"longitude", "latitude", "distance_m", "price_cny", "total_spaces",
                    "available_spaces", "rating"},
    }
    boolean = {"navigation": set(), "energy": set(), "parking": {"open_24h"}}
    list_fields = {"navigation": {"tags"}, "energy": {"tags", "connector_types"}, "parking": {"tags"}}

    for name, catalog in catalogs.items():
        assert isinstance(catalog, dict)
        items = catalog["items"]
        assert isinstance(items, list) and len(items) >= 10
        ids = [row["id"] for row in items]
        assert len(set(ids)) == len(ids)
        seen_cities = set()
        for row in items:
            assert ID_PATTERN.fullmatch(row["id"]), row["id"]
            assert isinstance(row["label"], str) and row["label"].strip()
            assert row["city"] in cities, row["city"]
            seen_cities.add(row["city"])
            assert required[name] <= set(row), (name, row["id"])
            longitude, latitude = row["longitude"], row["latitude"]
            assert type(longitude) in (int, float) and type(latitude) in (int, float)
            assert -180 <= longitude <= 180 and -90 <= latitude <= 90
            centre = cities[row["city"]]
            assert abs(longitude - centre["longitude"]) < 0.5
            assert abs(latitude - centre["latitude"]) < 0.5
            assert type(row["distance_m"]) is int and row["distance_m"] >= 0
            for field in numeric[name]:
                assert type(row[field]) in (int, float), (name, row["id"], field)
                assert not isinstance(row[field], bool)
            for field in boolean[name]:
                assert isinstance(row[field], bool), (name, row["id"], field)
            for field in list_fields[name]:
                values = row[field]
                assert isinstance(values, list) and values
                assert all(isinstance(value, str) and value for value in values)
        assert len(seen_cities) >= 4


def test_mock_route_uses_simulated_city_centre_for_unknown_destination(settings):
    runtime = create_runtime(settings)
    outcome, _ = run_one(runtime, "navigation_route",
                         {"destination": "qqqq", "city": "上海"})
    assert outcome.status == "succeeded", outcome.code
    result = outcome.result
    assert result.source == "mock"
    assert "模拟路线" in result.text
    assert "模拟目的地" in result.text
    route = items_of(outcome)[0]
    assert route.attributes["destination"] == "qqqq"
    assert route.attributes["destination_simulated"] is True
    assert abs(route.geometry.points[-1].longitude - 121.473701) < 0.001
    assert abs(route.geometry.points[-1].latitude - 31.230416) < 0.001


def test_mock_route_resolves_fixture_origin(settings):
    runtime = create_runtime(settings)
    outcome, _ = run_one(runtime, "navigation_route",
                         {"origin": "云杉公园", "destination": "星港购物中心", "city": "上海"})
    assert outcome.status == "succeeded", outcome.code
    route = items_of(outcome)[0]
    assert route.attributes["origin_simulated"] is False
    assert route.attributes["destination"] == "星港购物中心"
    assert "模拟起点" not in outcome.result.text


def test_live_route_unresolved_destination_degrades_with_no_results(settings, monkeypatch):
    def handler(request):
        assert request.url.path == "/v3/place/text"
        if request.url.params["keywords"] == "上海站":
            return httpx.Response(200, json={"status": "1", "pois": [{
                "id": "B0FFFAKE001", "name": "上海站", "address": "秣陵路303号",
                "location": "121.4550,31.2490", "typecode": "150200", "distance": "0",
            }]})
        return httpx.Response(200, json={"status": "1", "pois": []})

    install_amap_transport(monkeypatch, handler)
    outcome, _ = run_one(create_runtime(live_keyed(settings)), "navigation_route",
                         {"destination": "qqqq", "origin": "上海站", "city": "上海"})
    assert outcome.status == "succeeded", outcome.code
    result = outcome.result
    assert result.source == "mock"
    assert result.degraded is True
    assert result.detail == "amap_no_results"
    route = items_of(outcome)[0]
    assert route.attributes["destination_simulated"] is True


# --------------------------------------------------------------- parameter validation


@pytest.mark.parametrize("model, payload", (
    (NavigationQuery, {"keywords": ""}),
    (NavigationQuery, {"keywords": "x", "city": ""}),
    (NavigationQuery, {"keywords": "x", "sort_by": "speed"}),
    (NavigationQuery, {"keywords": "x", "limit": 0}),
    (NavigationQuery, {"keywords": "x", "limit": 11}),
    (NavigationQuery, {"keywords": "x", "limit": "5"}),
    (NavigationQuery, {"keywords": "x", "limit": True}),
    (NavigationQuery, {"keywords": "x", "unexpected": 1}),
    (NavigationQuery, {"keywords": "x" * 41}),
    (NavigationRoute, {"destination": ""}),
    (NavigationRoute, {"item_id": "x" * 65}),
    (EnergyQuery, {"connector": "medium"}),
    (EnergyQuery, {"min_available": -1}),
    (EnergyQuery, {"min_available": 101}),
    (EnergyQuery, {"limit": True}),
    (EnergyQuery, {"sort_by": "near"}),
    (EnergyDetail, {"station_id": ""}),
    (ParkingQuery, {"sort_by": "rating"}),
    (ParkingQuery, {"limit": "5"}),
    (ParkingDetail, {"lot_id": "x" * 65}),
))
def test_parameter_models_reject_invalid_arguments(model, payload):
    with pytest.raises(ValidationError):
        model.model_validate(payload)


def test_parameter_boundaries_are_accepted():
    assert NavigationQuery.model_validate({"keywords": "x", "limit": 1}).limit == 1
    assert NavigationQuery.model_validate({"keywords": "x" * 40, "limit": 10}).limit == 10
    assert EnergyQuery.model_validate({"min_available": 0}).min_available == 0
    assert EnergyQuery.model_validate({"min_available": 100}).min_available == 100
    assert ParkingQuery.model_validate({"limit": 10}).limit == 10
    assert NavigationRoute.model_validate({}).destination is None
    assert EnergyDetail.model_validate({}).station_id is None
    assert ParkingDetail.model_validate({}).lot_id is None


def test_executor_maps_bad_calls_to_safe_codes(settings):
    runtime = create_runtime(settings)
    steps = [
        step("navigation_poi", {"keywords": "公园", "limit": 99}, "bad-limit"),
        step("parking_search", {"city": "北京", "unexpected": 1}, "bad-extra"),
        step("not_a_registered_tool", {}, "unknown"),
    ]
    outcomes, session = execute(runtime, steps)
    assert [outcome.status for outcome in outcomes] == ["failed", "failed", "failed"]
    assert [outcome.code for outcome in outcomes] == [
        "invalid_arguments", "invalid_arguments", "tool_unavailable",
    ]
    assert not any(outcome.invoked for outcome in outcomes)
    assert not session.operations
    assert session.vehicle.revision == 0


@pytest.mark.parametrize("tool, arguments, noun", (
    ("navigation_poi", {"keywords": "qqqq"}, "地点"),
    ("energy_charging", {"near": "qqqq"}, "充电站"),
    ("parking_search", {"area": "qqqq"}, "停车场"),
))
def test_mock_searches_return_empty_result_without_matches(settings, tool, arguments, noun):
    runtime = create_runtime(settings)
    outcome, session = run_one(runtime, tool, arguments)
    assert outcome.status == "succeeded", outcome.code
    result = outcome.result
    assert result.source == "mock"
    assert result.degraded is False
    assert result.detail is None
    assert result.data is not None and result.data.items == ()
    assert "未找到" in result.text
    assert noun in result.text
    assert_plain_text(result.text)
    assert not session.operations
    assert session.vehicle.revision == 0
