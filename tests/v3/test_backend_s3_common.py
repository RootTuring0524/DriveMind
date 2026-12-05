"""Shared DSH business helpers: determinism, provenance selection and AMap wire."""

import asyncio

import httpx
import pytest
from pydantic import SecretStr

from drivemind.config import Settings
from drivemind.contracts import (
    Location, Mode, PlaceItem, SeatItem, ToolResult,
)
from drivemind.core.registry import ToolFailure
from drivemind.services import common, fixtures
from drivemind.services.amap import Amap, Drive, GeoPoint, Poi, with_amap

REAL_ASYNC_CLIENT = httpx.AsyncClient


def test_stable_id_is_contract_safe_and_deterministic():
    assert common.stable_id("amap", "B0FFG123") == common.stable_id("amap", "B0FFG123")
    assert common.stable_id("上海", "餐厅") != common.stable_id("北京", "餐厅")
    for value in ("上海", "a" * 120, "充电站/星港", "  "):
        identifier = common.stable_id(value)
        assert 1 <= len(identifier) <= 64
        assert all(character.isalnum() or character in "_-" for character in identifier)


def test_place_list_route_and_seat_builders_validate_contract():
    place = common.place_item(item_id="dining-a", label="甲餐厅", source="mock", provider="fixture-dining",
                              domain="dining", longitude=121.47, latitude=31.23, address="示例路1号",
                              attributes={"price_cny": 59, "distance_m": 800, "rating": 4.6},
                              kind="dining")
    assert place.location.crs == "gcj02" and place.attributes["domain"] == "dining"
    seat = common.seat_item(item_id="show-a1-c3", label="C排3座", source="mock", provider="fixture-cinema",
                            domain="cinema", row="C", number_=3, available=True)
    assert isinstance(seat, SeatItem) and seat.number == 3
    points, distance, duration = common.simulated_route(common.gcj_location(121.47, 31.23),
                                                        common.gcj_location(121.50, 31.24))
    route = common.route_item(item_id="route-a", label="模拟路线", source="mock", provider="fixture-navigation",
                              domain="navigation", points=points, distance_m=distance, duration_s=duration)
    assert route.distance_m > 0 and route.duration_s > 0 and len(route.geometry.points) >= 2
    assert common.business(place, route, seat).items[0].id == place.id
    with pytest.raises(ValueError):
        common.business(place, place)


def test_sorted_items_metric_then_stable_id():
    def item(item_id, distance=None, price=None, rating=None):
        attributes = {}
        if distance is not None:
            attributes["distance_m"] = distance
        if price is not None:
            attributes["price_cny"] = price
        if rating is not None:
            attributes["rating"] = rating
        return common.list_item(item_id=item_id, label=item_id, source="mock", provider="fixture",
                                domain="dining", attributes=attributes)

    items = [item("b", distance=9), item("a", distance=9), item("c", distance=3), item("z")]
    ordered = common.sorted_items(items, "distance")
    assert [entry.id for entry in ordered] == ["c", "a", "b", "z"]  # tie by id, missing last
    prices = [item("p1", price=30), item("p2", price=10), item("p3", price=20)]
    assert [entry.id for entry in common.sorted_items(prices, "price")] == ["p2", "p3", "p1"]
    ratings = [item("r1", rating=4.2), item("r2", rating=4.8)]
    assert [entry.id for entry in common.sorted_items(ratings, "rating")] == ["r2", "r1"]
    assert [entry.id for entry in common.sorted_items(ratings, None)] == ["r1", "r2"]


def test_limited_respects_provider_cap():
    items = [common.list_item(item_id=f"i{index}", label=str(index), source="mock", provider="f",
                              domain="manual") for index in range(30)]
    assert len(common.limited(items, 5)) == 5
    assert len(common.limited(items, 500)) == common.MAX_ITEMS


def test_require_target_validates_domain_and_kind():
    from drivemind.contracts import ViewEntry
    from drivemind.core.state import Session, ToolContext
    from uuid import uuid4

    dining = common.place_item(item_id="dining-a", label="甲餐厅", source="mock", provider="f",
                               domain="dining", longitude=121.4, latitude=31.2, kind="dining")
    entry = ViewEntry(id="s1.dining-a", label="甲餐厅", source="mock", item=dining)
    context = ToolContext(Session(), uuid4(), "s1", "dining_detail", "driver", entry)
    assert common.require_target(context, domain="dining", kinds=("dining",)).id == "dining-a"
    with pytest.raises(ToolFailure) as wrong_domain:
        common.require_target(context, domain="manual")
    assert str(wrong_domain.value) == "ui_target_invalid"
    empty = ToolContext(Session(), uuid4(), "s1", "dining_detail", "driver", None)
    with pytest.raises(ToolFailure) as missing:
        common.require_target(empty, domain="dining")
    assert str(missing.value) == "ui_target_missing"


def test_fixture_city_table_and_normalisation():
    assert len(fixtures.city_names()) == 14
    assert fixtures.normalize_city("上海市") == "上海"
    assert fixtures.normalize_city(None) == "上海"
    shanghai = fixtures.city_location("上海市")
    assert (shanghai.longitude, shanghai.latitude, shanghai.crs) == (121.473701, 31.230416, "gcj02")
    fallback = fixtures.city_location("未知城市")
    assert (fallback.longitude, fallback.latitude) == (121.473701, 31.230416)


def test_with_amap_provenance_matrix():
    settings = Settings()

    def mock(reason):
        return common.result(source="mock", title="地点", text="模拟", degraded=reason is not None, detail=reason)

    real = common.result(source="real", title="地点", text="真实")

    assert asyncio.run(with_amap(settings, Amap(settings), _real(real), mock)).source == "mock"
    live = Settings(mode=Mode.LIVE)
    not_configured = asyncio.run(with_amap(live, Amap(live), _real(real), mock))
    assert not_configured.source == "mock" and not_configured.degraded
    assert not_configured.detail == "amap_not_configured"
    configured = Settings(mode=Mode.LIVE, amap_web_key=SecretStr("fake-key"))
    assert asyncio.run(with_amap(configured, Amap(configured), _real(real), mock)).source == "real"
    unavailable = asyncio.run(with_amap(configured, Amap(configured), _real_failure("amap_unavailable"), mock))
    assert unavailable.source == "mock" and unavailable.detail == "amap_unavailable"
    timeout = asyncio.run(with_amap(configured, Amap(configured), _real_timeout(), mock, ))
    assert timeout.source == "mock" and timeout.detail == "amap_timeout"


def _real(result: ToolResult):
    async def call():
        return result
    return call


def _real_failure(code: str):
    async def call():
        raise ToolFailure(code)
    return call


def _real_timeout():
    async def call():
        raise TimeoutError
    return call


class _Transport:
    def __init__(self, routes):
        self.routes = routes
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        for predicate, response in self.routes:
            if predicate(request):
                return response(request)
        raise AssertionError(f"unexpected AMap request: {request.url.path}")


def _amap(monkeypatch, transport, key="fake-key"):
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **params: REAL_ASYNC_CLIENT(transport=httpx.MockTransport(transport), **params))
    return Settings(mode=Mode.LIVE, amap_web_key=SecretStr(key))


def test_amap_geocode_city_protocol(monkeypatch):
    transport = _Transport([(
        lambda request: request.url.path == "/v3/geocode/geo",
        lambda request: httpx.Response(200, json={"status": "1", "geocodes": [
            {"city": "上海市", "province": "上海市", "level": "市", "adcode": "310000",
             "location": "121.473701,31.230416"},
            {"city": "上海市", "province": "上海市", "level": "区", "adcode": "310101",
             "location": "121.48,31.22"},
        ]}),
    )])
    settings = _amap(monkeypatch, transport)
    point = asyncio.run(Amap(settings).geocode_city("上海市"))
    assert isinstance(point, GeoPoint) and point.adcode == "310000"
    assert point.location.crs == "gcj02"
    assert transport.requests[0].url.params["address"] == "上海"
    assert transport.requests[0].url.params["key"] == "fake-key"


def test_amap_geocode_ambiguous_city_fails_safely(monkeypatch):
    transport = _Transport([(
        lambda request: request.url.path == "/v3/geocode/geo",
        lambda request: httpx.Response(200, json={"status": "1", "geocodes": [
            {"city": "甲市", "province": "甲省", "level": "市", "adcode": "111111", "location": "110.0,30.0"},
            {"city": "甲市", "province": "乙省", "level": "市", "adcode": "222222", "location": "111.0,31.0"},
        ]}),
    )])
    with pytest.raises(ToolFailure) as error:
        asyncio.run(Amap(_amap(monkeypatch, transport)).geocode_city("甲市"))
    assert str(error.value) == "map_city_ambiguous"


def test_amap_text_search_parses_real_fields_and_provenance(monkeypatch):
    def response(request):
        return httpx.Response(200, json={"status": "1", "pois": [
            {"id": "B0FFG123", "name": "星港充电站", "address": "示例路 1 号", "location": "121.47,31.23",
             "typecode": "011000", "biz_ext": {"rating": "4.5", "cost": "1.80"}, "distance": "820"},
            {"id": "B0FFG456", "name": "云栖充电站", "address": "", "location": "121.50,31.24",
             "typecode": "011000", "biz_ext": {}, "distance": "1500"},
            {"id": "B0FFG789", "name": "无坐标站", "location": [], "biz_ext": {}},
        ]})

    transport = _Transport([(lambda request: request.url.path == "/v3/place/text", response)])
    settings = _amap(monkeypatch, transport)
    pois = asyncio.run(Amap(settings).text_search("充电站", city="上海市", limit=5))
    assert [poi.id for poi in pois] == ["B0FFG123", "B0FFG456"]
    assert pois[0].rating == 4.5 and pois[0].cost == 1.8 and pois[0].distance_m == 820
    assert pois[1].rating is None and pois[1].cost is None
    assert transport.requests[0].url.params["city"] == "上海"


def test_amap_text_search_empty_and_failure_codes(monkeypatch):
    def empty(request):
        return httpx.Response(200, json={"status": "1", "pois": []})

    transport = _Transport([(lambda request: request.url.path == "/v3/place/text", empty)])
    settings = _amap(monkeypatch, transport)
    with pytest.raises(ToolFailure) as no_results:
        asyncio.run(Amap(settings).text_search("不存在的地点"))
    assert str(no_results.value) == "amap_no_results"

    def server_error(request):
        return httpx.Response(500, json={"status": "0"})

    failing = _Transport([(lambda request: request.url.path == "/v3/place/text", server_error)])
    with pytest.raises(ToolFailure) as unavailable:
        asyncio.run(Amap(_amap(monkeypatch, failing)).text_search("充电站"))
    assert str(unavailable.value) == "amap_unavailable"


def test_amap_driving_protocol_and_geometry(monkeypatch):
    polyline = "121.470000,31.230000;121.475000,31.235000;121.480000,31.240000"

    def route(request):
        assert request.url.params["origin"] == "121.470000,31.230000"
        assert request.url.params["destination"] == "121.480000,31.240000"
        return httpx.Response(200, json={"status": "1", "route": {"paths": [
            {"distance": "1520", "duration": "420", "steps": [{"polyline": polyline}]},
        ]}})

    transport = _Transport([(lambda request: request.url.path == "/v3/direction/driving", route)])
    settings = _amap(monkeypatch, transport)
    drive = asyncio.run(Amap(settings).driving(common.gcj_location(121.47, 31.23),
                                               common.gcj_location(121.48, 31.24)))
    assert isinstance(drive, Drive)
    assert (drive.distance_m, drive.duration_s) == (1520, 420)
    assert len(drive.points) == 3 and drive.points[0].crs == "gcj02"


def test_amap_driving_reports_unavailable_route(monkeypatch):
    def empty(request):
        return httpx.Response(200, json={"status": "1", "route": {"paths": []}})

    transport = _Transport([(lambda request: request.url.path == "/v3/direction/driving", empty)])
    with pytest.raises(ToolFailure) as error:
        asyncio.run(Amap(_amap(monkeypatch, transport)).driving(common.gcj_location(121.47, 31.23),
                                                               common.gcj_location(121.48, 31.24)))
    assert str(error.value) == "map_route_unavailable"


def test_amap_never_exposes_the_web_key_in_failures(monkeypatch):
    def broken(request):
        raise httpx.ConnectError("boom")

    transport = _Transport([(lambda request: request.url.path == "/v3/place/text", broken)])
    settings = _amap(monkeypatch, transport, key="super-secret-amap-key")
    with pytest.raises(ToolFailure) as error:
        asyncio.run(Amap(settings).text_search("充电站"))
    assert "super-secret-amap-key" not in str(error.value)
    assert str(error.value) == "amap_unavailable"
