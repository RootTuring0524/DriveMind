"""F2/F3 W05 business-quality tests for dining / cinema / manual / music.

All tests are offline: mock/contest paths must never open an HTTP client, and
live dining tests replace provider traffic with a local ``httpx.MockTransport``
substitute. Nothing here performs a real booking, payment or third-party call.

Covered W05 goals:
* ``Provenance`` (source / provider / observed_at / valid_until / unknowns) on
  results and structured items, with mock/simulated vs real clearly separated.
* Explicit unknown price/rating/availability instead of invented values, and
  documented missing-field filtering semantics (unknown never becomes 0/free).
* Cinema self-authored cinema coordinates and cross-domain showtime candidate
  items (coordinates, time window, arrival deadline) plus a clearly simulated,
  non-transactional seat lock.
* Manual article source/version/citation and an explicit unsupported answer.
* Music catalog version/license metadata and legal-mock limitations.
* Cross-domain IDs/fields useful to trip/navigation consumers.
"""

import asyncio
import json
from dataclasses import replace
from datetime import datetime
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import (
    BusinessData, Mode, PlaceItem, Provenance, SeatItem, ToolResult, ViewEntry,
)
from drivemind.core.state import Session
from drivemind.services import fixtures
from drivemind.services.dining import DiningQuery
from drivemind.services.fixtures import fixture_items, load, normalize_city

FAKE_KEY = "fake-amap-web-key-not-real-w05-0001"
REAL_ASYNC_CLIENT = httpx.AsyncClient
MOCK_PROVIDERS = {
    "music": "fixture-music",
    "dining": "fixture-dining",
    "cinema": "fixture-cinema",
    "manual": "fixture-manual",
}
LEGACY_PROVENANCE = {"real": "real", "mock": "simulated", "simulator": "simulated"}


# ------------------------------------------------------------------ helpers

@pytest.fixture
def settings(tmp_path):
    return Settings(catalog="all10", ledger_path=tmp_path / "ledger.jsonl")


@pytest.fixture
def runtime(settings):
    return create_runtime(settings)


def live_keyed(settings):
    return replace(settings, mode=Mode.LIVE, amap_web_key=SecretStr(FAKE_KEY))


class Transport:
    """Local AMap substitute: records requests, returns scripted responses."""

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


def amap_place_response(*pois):
    return httpx.Response(200, json={"status": "1", "pois": list(pois)})


def poi(poi_id="B0FFG0001", name="示例餐厅", location="121.4560,31.2310", address="示例路1号",
        rating=None, cost=None, distance=None, typecode="050100"):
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


def run_tool(runtime, name, arguments=None, *, ui_target=None, session=None):
    from drivemind.contracts import Plan

    plan = Plan.model_validate({"steps": [{"id": "s1", "tool": name, "arguments": arguments or {}}]})
    session = session if session is not None else Session()

    async def go():
        return await runtime.executor.execute(plan, session, uuid4(), "driver", None, ui_target=ui_target)

    return asyncio.run(go())[0]


def ok(outcome):
    assert outcome.status == "succeeded", f"{outcome.tool} failed with {outcome.code}"
    result = outcome.result
    assert isinstance(result, ToolResult)
    # Contract round-trip: provenance/unknowns must survive validation.
    ToolResult.model_validate(result.model_dump())
    assert result.data is not None
    BusinessData.model_validate(result.data.model_dump())
    return result


def items_of(result):
    assert result.data is not None
    return list(result.data.items)


def assert_provenance_contract(provenance: Provenance | None, source: str) -> Provenance:
    assert provenance is not None, "W05 results must carry provenance"
    assert provenance.kind == LEGACY_PROVENANCE[source]
    assert provenance.provider
    assert provenance.observed_at is not None and provenance.observed_at.tzinfo is not None
    if provenance.valid_until is not None:
        assert provenance.valid_until > provenance.observed_at
    assert len(set(provenance.unknowns)) == len(provenance.unknowns)
    return provenance


def assert_item_unknowns_have_no_values(items):
    for item in items:
        provenance = item.provenance
        assert provenance is not None, f"item {item.id} lacks provenance"
        assert provenance.kind == LEGACY_PROVENANCE[item.source]
        for name in provenance.unknowns:
            assert item.attributes.get(name) is None, f"{item.id} invented a value for unknown {name}"
        for value in item.attributes.values():
            assert value is None or type(value) in (str, int, float, bool)


def entry_for(item):
    return ViewEntry(id=f"s1.{item.id}", label=item.label, source=item.source, item=item)


# ------------------------------------------------------------------ dining mock

def test_dining_mock_results_are_simulated_with_cross_domain_fields(runtime, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("mock dining must not open HTTP clients")

    monkeypatch.setattr(httpx, "AsyncClient", no_network)
    result = ok(run_tool(runtime, "dining_search", {"city": "上海", "sort_by": "price", "limit": 4}))
    assert result.source == "mock"
    provenance = assert_provenance_contract(result.provenance, "mock")
    assert provenance.provider == MOCK_PROVIDERS["dining"]
    assert "live_provider_data" in provenance.unknowns
    assert "模拟" in result.text and "不支持真实预订" in result.text

    items = items_of(result)
    assert len(items) == 4
    assert_item_unknowns_have_no_values(items)
    for item in items:
        assert isinstance(item, PlaceItem) and item.kind == "dining"
        assert item.provider == MOCK_PROVIDERS["dining"]
        assert item.location.crs == "gcj02"
        assert item.attributes["place_id"] == item.id
        assert item.attributes["price_scope"] == "average_spend_cny"
        assert item.attributes["distance_kind"] == "simulated"
        assert item.attributes["reservation_status"] == "not_supported"
        assert item.attributes["catalog_version"] == "w05-mock-1"


def test_dining_mock_repeat_is_byte_identical(runtime):
    first = ok(run_tool(runtime, "dining_search", {"city": "上海", "limit": 3}))
    second = ok(run_tool(runtime, "dining_search", {"city": "上海", "limit": 3}))
    assert [item.id for item in items_of(first)] == [item.id for item in items_of(second)]
    assert first.text == second.text
    # Fixed catalog observation window keeps simulation evidence deterministic.
    assert first.model_dump(mode="json") == second.model_dump(mode="json")


def test_dining_mock_missing_fields_are_unknowns_and_not_filtered(runtime, monkeypatch):
    """Scripted fixture row without price/rating/distance: filtered but flagged."""
    import drivemind.services.dining as dining_module

    rows = list(dining_module._rows())
    rows.append({
        "id": "dining-tmp-unknown", "label": "缺字段模拟餐厅", "city": "上海",
        "address": "测试路9号", "longitude": 121.4500, "latitude": 31.2200,
        "cuisine": "测试菜", "tags": [],
    })
    monkeypatch.setattr(dining_module, "_rows", lambda: tuple(rows))

    listed = ok(run_tool(runtime, "dining_search", {"city": "上海", "limit": 10}))
    unknown_item = next(item for item in items_of(listed) if item.id == "dining-tmp-unknown")
    assert unknown_item.provenance is not None
    assert {"price_cny", "rating", "distance_m", "open_hours"} <= set(unknown_item.provenance.unknowns)
    for name in ("price_cny", "rating", "distance_m", "open_hours"):
        assert name not in unknown_item.attributes
    assert "人均未知" in listed.text and "评分未知" in listed.text

    cheap = ok(run_tool(runtime, "dining_search", {"city": "上海", "max_price": 60, "limit": 10}))
    assert "dining-tmp-unknown" in {item.id for item in items_of(cheap)}
    assert "价格未知" in cheap.text and "不代表便宜或免费" in cheap.text

    rated = ok(run_tool(runtime, "dining_search", {"city": "上海", "min_rating": 4.6, "limit": 10}))
    assert "dining-tmp-unknown" in {item.id for item in items_of(rated)}
    assert "评分未知" in rated.text


def test_dining_mock_detail_has_provenance_and_reservation_disclaimer(runtime):
    outcome = run_tool(runtime, "dining_detail", {"restaurant_id": "dining-sh-001"})
    result = ok(outcome)
    assert result.source == "mock"
    assert_provenance_contract(result.provenance, "mock")
    detail = items_of(result)[0]
    assert detail.id == "dining-sh-001"
    assert_item_unknowns_have_no_values([detail])
    assert "营业时间" in result.text
    assert "自造模拟数据" in result.text
    assert "不提供真实预订或交易" in result.text
    assert "未知" in result.text


# ------------------------------------------------------------------ dining live

LIVE_POIS = (
    poi("B0FFG0001", "示例本帮菜馆", rating="4.7", cost="88", distance="620"),
    poi("B0FFG0002", "示例面馆", rating="4.3", cost="32", distance="1200"),
    poi("B0FFG0003", "未返回评分与价格的餐厅", location="121.4700,31.2400"),
)


def test_dining_live_provenance_is_real_and_unknown_fields_stay_unknown(settings, monkeypatch):
    transport = install_transport(monkeypatch, lambda request: amap_place_response(*LIVE_POIS))
    result = ok(run_tool(create_runtime(live_keyed(settings)), "dining_search",
                         {"city": "上海", "keywords": "本帮", "limit": 5}))
    assert result.source == "real" and result.degraded is False
    provenance = assert_provenance_contract(result.provenance, "real")
    assert provenance.provider == "amap"
    items = items_of(result)
    assert [item.id for item in items] == ["amap-b0ffg0001", "amap-b0ffg0002", "amap-b0ffg0003"]
    assert all(item.source == "real" and item.provider == "amap" for item in items)
    # The provider-returned fields are exposed exactly.
    first = items[0]
    assert first.provenance is not None and first.provenance.kind == "real"
    assert first.attributes["rating"] == 4.7 and first.attributes["price_cny"] == 88.0
    assert first.attributes["distance_m"] == 620
    # Fields AMap never returns stay explicit unknowns, not invented values.
    for item in items:
        assert item.provenance is not None
        assert {"open_hours", "queue_wait_min", "reservation_availability"} <= set(item.provenance.unknowns)
        assert "open_hours" not in item.attributes
    third = items[2]
    assert third.provenance is not None
    assert {"rating", "price_cny", "distance_m"} <= set(third.provenance.unknowns)
    assert "rating" not in third.attributes
    assert "price_cny" not in third.attributes
    assert "distance_m" not in third.attributes
    assert "未由高德返回的字段按未知处理" in result.text
    assert "营业" not in result.text  # provider did not return opening hours
    assert "available" not in json.dumps([item.attributes for item in items])
    assert transport.requests[0].url.params["key"] == FAKE_KEY


def test_dining_live_filters_do_not_turn_unknown_into_zero_or_free(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: amap_place_response(*LIVE_POIS))
    runtime = create_runtime(live_keyed(settings))
    cheap = ok(run_tool(runtime, "dining_search", {"city": "上海", "max_price": 50}))
    cheap_items = items_of(cheap)
    # Known-cheap item is kept, too-expensive known item is rejected, unknown stays
    # visible but flagged: never treated as "cheap".
    assert [item.id for item in cheap_items] == ["amap-b0ffg0002", "amap-b0ffg0003"]
    unknown_price = cheap_items[-1]
    assert "price_cny" not in unknown_price.attributes
    assert "price_cny" in unknown_price.provenance.unknowns
    assert "价格未知" in cheap.text and "不代表便宜或免费" in cheap.text

    rated = ok(run_tool(runtime, "dining_search", {"city": "上海", "min_rating": 4.5}))
    assert [item.id for item in items_of(rated)] == ["amap-b0ffg0001", "amap-b0ffg0003"]
    assert "评分未知" in rated.text

    # Unknown numeric values sort last instead of being treated as best.
    sorted_result = ok(run_tool(runtime, "dining_search", {"city": "上海", "sort_by": "distance"}))
    distances = [item.attributes.get("distance_m") for item in items_of(sorted_result)]
    known = [value for value in distances if isinstance(value, (int, float))]
    assert known == sorted(known)
    assert distances[-1] is None


def test_dining_live_provider_failure_degrades_with_consistent_provenance(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: httpx.Response(500, json={"status": "0"}))
    result = ok(run_tool(create_runtime(live_keyed(settings)), "dining_search", {"city": "上海"}))
    assert result.source == "mock" and result.degraded is True
    assert result.detail == "amap_unavailable"
    provenance = assert_provenance_contract(result.provenance, "mock")
    assert provenance.degraded is True  # must match ToolResult.degraded
    assert all(item.provenance is not None and item.provenance.kind == "simulated"
               for item in items_of(result))
    assert "amap_unavailable" in result.text

    no_key = ok(run_tool(create_runtime(replace(settings, mode=Mode.LIVE)),
                         "dining_search", {"city": "上海"}))
    assert no_key.source == "mock" and no_key.degraded is True
    assert no_key.detail == "amap_not_configured"
    assert no_key.provenance is not None and no_key.provenance.degraded is True


def test_dining_live_detail_requires_ui_target_and_uses_real_item(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: amap_place_response(*LIVE_POIS))
    runtime = create_runtime(live_keyed(settings))
    missing = run_tool(runtime, "dining_detail", {"restaurant_id": "dining-sh-001"})
    assert missing.status == "failed" and missing.code == "ui_target_missing"

    listed = ok(run_tool(runtime, "dining_search", {"city": "上海", "limit": 2}))
    target = items_of(listed)[0]
    detail = ok(run_tool(runtime, "dining_detail", {}, ui_target=entry_for(target)))
    assert detail.source == "real"
    assert detail.provenance is not None and detail.provenance.kind == "real"
    detail_item = items_of(detail)[0]
    assert detail_item.id == target.id and detail_item.source == "real"
    assert "高德地图实时数据" in detail.text
    assert "未知" in detail.text


def test_dining_parameter_model_keeps_frozen_contract():
    from pydantic import ValidationError

    assert set(DiningQuery.model_fields) == {
        "keywords", "cuisine", "city", "max_price", "min_rating", "sort_by", "limit"}
    with pytest.raises(ValidationError):
        DiningQuery(max_price=0)


# ------------------------------------------------------------------ cinema

def test_cinema_fixture_has_self_authored_coordinates_and_catalog_metadata():
    catalog = load("cinema")
    metadata = catalog["catalog"]
    assert metadata["version"] == "w05-mock-1"
    assert metadata["license"].startswith("self-authored")
    assert metadata["transaction"] == "simulated-no-real-booking"
    cinemas = {row["id"]: row for row in catalog["cinemas"]}
    for cinema in cinemas.values():
        assert cinema["address"]
        assert -180 <= cinema["longitude"] <= 180 and -90 <= cinema["latitude"] <= 90
        assert normalize_city(cinema["city"]) in fixtures.city_names()
    # Every showtime references a real fixture cinema id / movie id.
    movie_ids = {row["id"] for row in catalog["movies"]}
    for show in catalog["showtimes"]:
        assert show["movie_id"] in movie_ids and show["cinema_id"] in cinemas


def test_cinema_showtimes_are_cross_domain_candidate_items(runtime, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("mock cinema must not open HTTP clients")

    monkeypatch.setattr(httpx, "AsyncClient", no_network)
    result = ok(run_tool(runtime, "cinema_showtimes", {"city": "上海", "limit": 10}))
    assert result.source == "mock"
    provenance = assert_provenance_contract(result.provenance, "mock")
    assert provenance.provider == MOCK_PROVIDERS["cinema"]
    assert {"real_occupancy", "real_ticket_price"} <= set(provenance.unknowns)
    items = items_of(result)
    assert len(items) == 6
    assert_item_unknowns_have_no_values(items)
    cinemas = {row["id"]: row for row in load("cinema")["cinemas"]}
    for item in items:
        attributes = item.attributes
        assert attributes["candidate_kind"] == "cinema_showtime"
        assert attributes["show_id"] == item.id
        assert attributes["movie_id"] and attributes["cinema_id"] and attributes["city"]
        assert attributes["place_id"] == attributes["cinema_id"]
        cinema = cinemas[attributes["cinema_id"]]
        assert attributes["cinema"] == cinema["name"]
        assert attributes["latitude"] == cinema["latitude"]
        assert attributes["longitude"] == cinema["longitude"]
        assert -180 <= attributes["longitude"] <= 180
        assert attributes["distance_m"] >= 0
        assert attributes["distance_kind"] == "simulated_straight_line"
        assert attributes["price_scope"] == "simulated_ticket_price_cny"
        start = clock_minutes(attributes["start_time"])
        assert clock_minutes(attributes["arrival_by"]) < start
        assert clock_minutes(attributes["end_time"]) > start
        assert attributes["duration_min"] == clock_minutes(attributes["end_time"]) - start
    assert "模拟" in result.text and "候选" in result.text
    assert "不支持真实购票" in result.text


def clock_minutes(text):
    hours, minutes = text.split(":")
    return int(hours) * 60 + int(minutes)


def test_cinema_showtimes_candidate_fields_are_deterministic(runtime):
    first = ok(run_tool(runtime, "cinema_showtimes", {"city": "上海"}))
    second = ok(run_tool(runtime, "cinema_showtimes", {"city": "上海"}))
    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    assert [item.id for item in items_of(first)] == [item.id for item in items_of(second)]


def test_cinema_movies_provenance_and_no_real_box_office_claims(runtime):
    result = ok(run_tool(runtime, "cinema_movies", {"limit": 10}))
    provenance = assert_provenance_contract(result.provenance, "mock")
    assert provenance.provider == MOCK_PROVIDERS["cinema"]
    movies = items_of(result)
    assert len(movies) == 7
    assert_item_unknowns_have_no_values(movies)
    for movie in movies:
        assert movie.attributes["catalog_version"] == "w05-mock-1"
        assert movie.attributes["city"] in fixtures.city_names()
    assert "不含真实影院排片、票房或购票信息" in result.text


def test_cinema_seats_have_simulated_provenance_and_contract_fields(runtime):
    first = ok(run_tool(runtime, "cinema_seats", {"show_id": "show-004"}))
    second = ok(run_tool(runtime, "cinema_seats", {"show_id": "show-004"}))
    provenance = assert_provenance_contract(first.provenance, "mock")
    assert "real_occupancy" in provenance.unknowns
    seats = items_of(first)
    assert len(seats) == 48 and len(seats) <= 100
    assert all(isinstance(item, SeatItem) for item in seats)
    assert [item.id for item in seats] == [item.id for item in items_of(second)]
    assert [(item.id, item.available) for item in seats] == [
        (item.id, item.available) for item in items_of(second)]
    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    for item in seats:
        assert item.provenance is not None and item.provenance.kind == "simulated"
        assert item.attributes["show_id"] == "show-004"
        assert item.attributes["cinema_id"] == "cinema-sh-02"
        assert item.attributes["start_time"] == "09:40"
    assert "不反映真实影院占座" in first.text


def test_cinema_book_is_simulated_candidate_without_real_transaction(runtime):
    first = ok(run_tool(runtime, "cinema_book", {"show_id": "show-004", "count": 3}))
    second = ok(run_tool(runtime, "cinema_book", {"show_id": "show-004", "count": 3}))
    provenance = assert_provenance_contract(first.provenance, "mock")
    assert {"real_transaction", "real_ticket"} <= set(provenance.unknowns)
    booking = items_of(first)[0]
    assert booking.attributes["simulated"] is True
    assert booking.attributes["booking_state"] == "simulated_hold_candidate"
    assert booking.attributes["payment_required"] is False
    assert booking.attributes["transaction_performed"] is False
    assert booking.attributes["booking_id"] == booking.id
    assert booking.attributes["seats"] == "C3,C4,C5"
    assert booking.attributes["seat_count"] == 3
    assert booking.attributes["total_price_cny"] == 38 * 3
    assert booking.attributes["cinema_id"] == "cinema-sh-02"
    assert booking.attributes["latitude"] == 31.2365
    assert booking.provenance is not None and booking.provenance.kind == "simulated"
    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    assert "模拟" in first.text
    assert "不存在真实订单" in first.text and "无法用于影院进场" in first.text
    assert "支付成功" not in first.text
    assert "已出票" not in first.text


def test_cinema_book_unchanged_failure_for_sold_out_show(runtime):
    outcome = run_tool(runtime, "cinema_book", {"show_id": "show-018", "count": 2})
    assert outcome.status == "failed" and outcome.code == "no_adjacent_seats"


# ------------------------------------------------------------------ manual

def test_manual_catalog_and_articles_expose_source_version_citation():
    catalog = load("manual")
    metadata = catalog["catalog"]
    assert metadata["source"] == "self-authored-mock"
    assert metadata["version"] == "w05-mock-1"
    assert metadata["review_status"] == "not_officially_reviewed"
    assert metadata["applicable_models"]
    for article in catalog["items"]:
        assert article["version"] == "w05-mock-1"
        assert article["review_status"] == "not_officially_reviewed"


def test_manual_search_items_include_citation_metadata_and_provenance(runtime):
    result = ok(run_tool(runtime, "manual_search", {"query": "空调"}))
    provenance = assert_provenance_contract(result.provenance, "mock")
    assert provenance.provider == MOCK_PROVIDERS["manual"]
    assert "official_manual_verification" in provenance.unknowns
    articles = items_of(result)
    assert len(articles) == 2
    assert_item_unknowns_have_no_values(articles)
    body_by_id = {row["id"]: row["body"] for row in fixture_items("manual")}
    for article in articles:
        attributes = article.attributes
        assert attributes["source"] == "self-authored-mock"
        assert attributes["version"] == "w05-mock-1"
        assert attributes["applicable_models"]
        assert attributes["review_status"] == "not_officially_reviewed"
        assert attributes["citation"] and attributes["quote"]
        assert attributes["quote"] in attributes["citation"]
        assert attributes["quote"].rstrip("。") in body_by_id[article.id]
        assert attributes["article_id"] == article.id
    assert "非厂商官方手册" in result.text and "引用原文" in result.text


def test_manual_read_returns_citation_version_and_disclaimer(runtime):
    result = ok(run_tool(runtime, "manual_read", {"article_id": "manual-001"}))
    provenance = assert_provenance_contract(result.provenance, "mock")
    assert {"official_manual_verification", "manufacturer_service_bulletin"} <= set(provenance.unknowns)
    article = items_of(result)[0]
    assert article.id == "manual-001"
    assert article.attributes["version"] == "w05-mock-1"
    assert "如何调节主驾空调温度" in result.text
    assert "第42页" in result.text
    assert "引用原文" in result.text
    assert "非厂商官方手册" in result.text
    assert "不构成维修建议" in result.text
    assert "主驾温区" in result.text  # original quoted article body stays intact


def test_manual_unsupported_query_is_explicit_and_never_invents_content(runtime):
    result = ok(run_tool(runtime, "manual_search", {"query": "量子发动机"}))
    assert result.source == "mock" and result.detail == "manual_unsupported"
    assert result.data is not None and result.data.items == ()
    provenance = assert_provenance_contract(result.provenance, "mock")
    assert "manual_answer" in provenance.unknowns
    assert "无法从" in result.text
    assert "官方手册" in result.text
    assert "量子发动机" in result.text

    section_result = ok(run_tool(runtime, "manual_search", {"query": "空调", "section": "不存在章节"}))
    assert section_result.detail == "manual_unsupported"
    assert section_result.data is not None and section_result.data.items == ()


# ------------------------------------------------------------------ music

def test_music_catalog_metadata_and_legal_mock_limitations(runtime, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("mock music must not open HTTP clients")

    monkeypatch.setattr(httpx, "AsyncClient", no_network)
    catalog = load("music")["catalog"]
    assert catalog["version"] == "w05-mock-1"
    assert catalog["license"].startswith("self-authored")
    assert catalog["audio"] == "none"
    result = ok(run_tool(runtime, "music_search", {"limit": 3}))
    provenance = assert_provenance_contract(result.provenance, "mock")
    assert provenance.provider == MOCK_PROVIDERS["music"]
    assert "audio_stream" in provenance.unknowns
    songs = items_of(result)
    assert len(songs) == 3
    assert_item_unknowns_have_no_values(songs)
    for song in songs:
        assert song.attributes["license"] == "self-authored-mock-no-third-party"
        assert song.attributes["catalog_version"] == "w05-mock-1"
        assert song.attributes["audio_available"] is False
        assert song.attributes["media_id"] == song.id
    assert "无第三方版权音频" in result.text
    assert "不提供真实流媒体播放" in result.text


def test_music_search_filtering_and_playback_state_unchanged(runtime):
    from drivemind.contracts import Plan

    artist = ok(run_tool(runtime, "music_search", {"artist": "晨雾电台", "limit": 10}))
    assert len(items_of(artist)) == 3
    genre = ok(run_tool(runtime, "music_search", {"genre": "民谣", "limit": 10}))
    assert len(items_of(genre)) == 4
    session = Session()
    outcomes = asyncio.run(runtime.executor.execute(
        Plan.model_validate({"steps": [{"id": "m", "tool": "music_search", "arguments": {}}]}),
        session, uuid4(), "driver", None,
    ))
    assert outcomes[0].status == "succeeded"
    assert session.vehicle.revision == 0 and session.vehicle.playing is False
    assert not session.operations


# ------------------------------------------------------------------ contract-wide

@pytest.mark.parametrize("tool, arguments", [
    ("music_search", {}),
    ("dining_search", {"city": "上海", "limit": 3}),
    ("dining_detail", {"restaurant_id": "dining-sh-001"}),
    ("cinema_movies", {}),
    ("cinema_showtimes", {"movie_id": "movie-001"}),
    ("cinema_seats", {"show_id": "show-004"}),
    ("cinema_book", {"show_id": "show-004", "count": 2}),
    ("manual_search", {"query": "胎压"}),
    ("manual_read", {"article_id": "manual-007"}),
])
def test_successful_mock_results_carry_valid_provenance(runtime, tool, arguments):
    result = ok(run_tool(runtime, tool, arguments))
    assert result.source == "mock"
    provenance = assert_provenance_contract(result.provenance, "mock")
    assert provenance.provider in MOCK_PROVIDERS.values()
    items = items_of(result)
    if items:
        assert_item_unknowns_have_no_values(items)


def test_all_business_tools_leave_the_authoritative_vehicle_untouched(runtime):
    from drivemind.contracts import Plan

    steps = [
        {"id": "m", "tool": "music_search", "arguments": {}},
        {"id": "d", "tool": "dining_search", "arguments": {"city": "上海"}},
        {"id": "c", "tool": "cinema_seats", "arguments": {"show_id": "show-004"}},
        {"id": "b", "tool": "cinema_book", "arguments": {"show_id": "show-004", "count": 2}},
        {"id": "r", "tool": "manual_read", "arguments": {"article_id": "manual-001"}},
    ]
    session = Session()
    outcomes = asyncio.run(runtime.executor.execute(
        Plan.model_validate({"steps": steps}), session, uuid4(), "driver", None))
    assert [outcome.status for outcome in outcomes] == ["succeeded"] * 5
    assert session.vehicle.revision == 0
    assert not session.operations
    assert session.vehicle.playing is False


def test_cross_domain_reference_fields_are_stable(settings):
    """IDs/fields needed by trip/navigation stay stable between calls."""
    runtime = create_runtime(settings)
    first = ok(run_tool(runtime, "dining_search", {"city": "上海", "limit": 1}))
    second = ok(run_tool(runtime, "dining_search", {"city": "上海", "limit": 1}))
    first_item, second_item = items_of(first)[0], items_of(second)[0]
    assert first_item.id == second_item.id == first_item.attributes["place_id"]
    assert first_item.location == second_item.location

    show = ok(run_tool(runtime, "cinema_showtimes", {"movie_id": "movie-001"}))
    show_a, show_b = items_of(show)[0], items_of(show)[0]
    assert show_a.id == show_b.id
    assert show_a.attributes["show_id"] == show_a.id
    assert show_a.attributes["latitude"] and show_a.attributes["longitude"]


def test_observed_at_is_aware_and_static_catalog_window_is_ordered():
    for name, _provider in (
        ("dining", "fixture-dining"), ("cinema", "fixture-cinema"),
        ("manual", "fixture-manual"), ("music", "fixture-music"),
    ):
        catalog = load(name)["catalog"]
        observed = datetime.fromisoformat(catalog["observed_at"])
        valid = datetime.fromisoformat(catalog["valid_until"])
        assert observed.tzinfo is not None
        assert valid.tzinfo is not None and valid > observed
        assert catalog["version"] == "w05-mock-1"
