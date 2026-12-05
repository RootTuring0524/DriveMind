"""Tests for the DSH S3 dining / cinema / trip / manual / music domains.

Every test exercises the shared executor and registry with the mock fixtures
only; no network, vehicle control or real transaction is involved.
"""

import asyncio
import hashlib
import re
from uuid import uuid4

import pytest
from pydantic import ValidationError

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import BusinessData, Domain, ListItem, PlaceItem, Plan, SeatItem, ToolResult, ViewEntry
from drivemind.core.state import Session
from drivemind.services import fixtures
from drivemind.services.cinema import CinemaBook, CinemaMovies, CinemaSeats, CinemaShowtimes
from drivemind.services.dining import DiningDetail, DiningQuery
from drivemind.services.fixtures import city_names, fixture_items, load, normalize_city
from drivemind.services.manual import ManualRead, ManualSearch
from drivemind.services.music import MusicQuery
from drivemind.services.trip import TripPlan

IDENTIFIER = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
EXTENSION_TOOLS = (
    "dining_search", "dining_detail",
    "cinema_movies", "cinema_showtimes", "cinema_seats", "cinema_book",
    "trip_plan", "manual_search", "manual_read",
)
PROVIDERS = {
    "music": "fixture-music",
    "dining": "fixture-dining",
    "cinema": "fixture-cinema",
    "trip": "fixture-trip",
    "manual": "fixture-manual",
}


@pytest.fixture
def runtime(tmp_path):
    return create_runtime(Settings(catalog="all10", ledger_path=tmp_path / "ledger.jsonl"))


@pytest.fixture
def base_runtime(tmp_path):
    return create_runtime(Settings(catalog="base3", ledger_path=tmp_path / "ledger.jsonl"))


def execute(runtime, steps, *, session=None, ui_target=None):
    plan = Plan.model_validate({"steps": steps})
    session = session if session is not None else Session()
    outcomes = asyncio.run(
        runtime.executor.execute(plan, session, uuid4(), "driver", None, ui_target=ui_target)
    )
    return outcomes, session


def run_tool(runtime, tool, arguments=None, *, ui_target=None):
    outcomes, _ = execute(
        runtime, [{"id": "s1", "tool": tool, "arguments": arguments or {}}], ui_target=ui_target,
    )
    return outcomes[0]


def ok(outcome):
    assert outcome.status == "succeeded", f"{outcome.tool} failed with {outcome.code}"
    assert outcome.invoked is True
    result = outcome.result
    assert isinstance(result, ToolResult)
    # Round-trip the wire contract so nested BusinessData is validated again.
    ToolResult.model_validate(result.model_dump())
    assert result.data is not None, f"{outcome.tool} returned no data"
    BusinessData.model_validate(result.data.model_dump())
    assert result.source == "mock"
    return result


def items_of(result):
    assert result.data is not None
    return list(result.data.items)


def assert_mock_items(result, *, kind, domain, provider=PROVIDERS):
    """Validate the shared structured-item contract for a mock domain result."""
    assert isinstance(result, ToolResult)
    ToolResult.model_validate(result.model_dump())
    assert result.data is not None
    BusinessData.model_validate(result.data.model_dump())
    assert result.source == "mock"
    items = list(result.data.items)
    ids = [item.id for item in items]
    assert len(ids) == len(set(ids)), "business item IDs must be unique"
    for item in items:
        assert IDENTIFIER.fullmatch(item.id), item.id
        assert item.source == "mock"
        assert item.kind == kind
        assert item.provider == provider
        assert item.attributes.get("domain") == domain
        for value in item.attributes.values():
            assert value is None or isinstance(value, (str, int, float, bool)), value
        if kind == "seat":
            assert isinstance(item, SeatItem)
            assert item.row and item.number >= 1
            assert item.label == f"{item.row}排{item.number}座"
        elif kind == "dining":
            assert isinstance(item, PlaceItem)
            assert item.kind == "dining"
            assert item.address
            assert item.location.crs == "gcj02"
        else:
            assert isinstance(item, ListItem)
            assert item.kind == "item"
    return items


def entry_for(item):
    return ViewEntry(id=f"s1.{item.id}", label=item.label, source="mock", item=item)


def test_extension_tools_registered_only_in_all10_catalog(runtime, base_runtime):
    assert runtime.registry.get("music_search") is not None
    assert base_runtime.registry.get("music_search") is not None
    for name in EXTENSION_TOOLS:
        assert runtime.registry.get(name) is not None, name
        assert base_runtime.registry.get(name) is None, name
    assert runtime.registry.get("music_search").domain == Domain.MUSIC
    assert runtime.registry.get("dining_search").domain == Domain.DINING
    assert runtime.registry.get("cinema_book").domain == Domain.CINEMA
    assert runtime.registry.get("trip_plan").domain == Domain.TRIP
    assert runtime.registry.get("manual_read").domain == Domain.MANUAL
    assert runtime.registry.get("dining_search").parameters is DiningQuery
    assert runtime.registry.get("cinema_seats").parameters is CinemaSeats


def test_music_search_orders_filters_and_is_deterministic(runtime):
    first = ok(run_tool(runtime, "music_search", {}))
    items = assert_mock_items(first, kind="item", domain="music", provider=PROVIDERS["music"])
    assert len(items) == 5  # default limit
    keys = [(item.attributes["artist"], item.label, item.id) for item in items]
    assert keys == sorted(keys)  # deterministic artist/title/id order
    assert all({"artist", "genre", "duration_s"} <= set(item.attributes) for item in items)

    second = ok(run_tool(runtime, "music_search", {}))
    assert [item.id for item in items_of(second)] == [item.id for item in items]
    assert second.text == first.text

    artist = ok(run_tool(runtime, "music_search", {"artist": "晨雾电台", "limit": 10}))
    artist_items = assert_mock_items(artist, kind="item", domain="music", provider=PROVIDERS["music"])
    assert len(artist_items) == 3
    assert all(item.attributes["artist"] == "晨雾电台" for item in artist_items)

    genre = ok(run_tool(runtime, "music_search", {"genre": "民谣", "limit": 10}))
    assert len(items_of(genre)) == 4

    limited = ok(run_tool(runtime, "music_search", {"limit": 2}))
    assert len(items_of(limited)) == 2

    keyword = ok(run_tool(runtime, "music_search", {"keywords": "晚风"}))
    assert any("晚风" in item.label for item in items_of(keyword))


def test_music_search_runs_in_base3_catalog(base_runtime):
    result = ok(run_tool(base_runtime, "music_search", {"limit": 1}))
    assert len(items_of(result)) == 1
    assert result.data.items[0].attributes["domain"] == "music"


def test_dining_search_filters_city_cuisine_price_and_rating(runtime):
    shanghai = ok(run_tool(runtime, "dining_search", {"city": "上海", "limit": 10}))
    items = assert_mock_items(shanghai, kind="dining", domain="dining", provider=PROVIDERS["dining"])
    assert len(items) == 4
    assert all(item.attributes["city"] == "上海" for item in items)

    cuisine = ok(run_tool(runtime, "dining_search", {"cuisine": "川菜", "limit": 10}))
    assert [item.label for item in items_of(cuisine)] == ["蜀香小厨"]

    cheap = ok(run_tool(runtime, "dining_search", {"max_price": 60, "limit": 10}))
    cheap_items = assert_mock_items(cheap, kind="dining", domain="dining", provider=PROVIDERS["dining"])
    assert all(item.attributes["price_cny"] <= 60 for item in cheap_items)

    rated = ok(run_tool(runtime, "dining_search", {"min_rating": 4.6, "limit": 10}))
    rated_items = assert_mock_items(rated, kind="dining", domain="dining", provider=PROVIDERS["dining"])
    assert all(item.attributes["rating"] >= 4.6 for item in rated_items)

    keyword = ok(run_tool(runtime, "dining_search", {"keywords": "面", "limit": 10}))
    labels = {item.label for item in items_of(keyword)}
    assert {"巷尾面铺", "运河面馆"} <= labels


@pytest.mark.parametrize("sort_by, metric, reverse", [
    ("price", "price_cny", False),
    ("rating", "rating", True),
    ("distance", "distance_m", False),
])
def test_dining_search_sorts_and_limits(runtime, sort_by, metric, reverse):
    result = ok(run_tool(runtime, "dining_search", {"sort_by": sort_by, "limit": 8}))
    items = assert_mock_items(result, kind="dining", domain="dining", provider=PROVIDERS["dining"])
    assert len(items) == 8
    values = [item.attributes[metric] for item in items]
    assert values == sorted(values, reverse=reverse)


def test_dining_detail_prefers_ui_target_and_accepts_explicit_id(runtime):
    listed = ok(run_tool(runtime, "dining_search", {"cuisine": "本帮菜"}))
    target = items_of(listed)[0]
    detail = ok(run_tool(runtime, "dining_detail", {"restaurant_id": "dining-sh-002"},
                         ui_target=entry_for(target)))
    detail_items = assert_mock_items(detail, kind="dining", domain="dining", provider=PROVIDERS["dining"])
    assert [item.id for item in detail_items] == [target.id]  # UI target wins over explicit ID
    assert target.label in detail.text and "模拟" in detail.text

    by_id = ok(run_tool(runtime, "dining_detail", {"restaurant_id": "dining-sh-003"}))
    assert items_of(by_id)[0].label == "江畔茶餐厅"
    assert "营业时间" in by_id.text and "不提供真实预订或交易" in by_id.text


def test_cinema_movies_orders_by_rating_and_filters_city(runtime):
    all_movies = ok(run_tool(runtime, "cinema_movies", {"limit": 10}))
    movies = assert_mock_items(all_movies, kind="item", domain="cinema", provider=PROVIDERS["cinema"])
    assert len(movies) == 7
    ratings = [item.attributes["rating"] for item in movies]
    assert ratings == sorted(ratings, reverse=True)

    beijing = ok(run_tool(runtime, "cinema_movies", {"city": "北京"}))
    assert {item.label for item in items_of(beijing)} == {"雪线之上", "胡同里的风"}

    scifi = ok(run_tool(runtime, "cinema_movies", {"genre": "科幻"}))
    assert [item.label for item in items_of(scifi)] == ["星际邮差"]

    limited = ok(run_tool(runtime, "cinema_movies", {"limit": 2}))
    assert len(items_of(limited)) == 2


def test_cinema_showtimes_filter_sort_and_prefer_time(runtime):
    shanghai = ok(run_tool(runtime, "cinema_showtimes", {"city": "上海", "limit": 10}))
    shows = assert_mock_items(shanghai, kind="item", domain="cinema", provider=PROVIDERS["cinema"])
    assert len(shows) == 6
    keys = [(item.attributes["start_time"], item.attributes["cinema"], item.id) for item in shows]
    assert keys == sorted(keys)
    assert all({"movie_id", "cinema", "start_time", "date", "price_cny", "hall"} <= set(item.attributes)
               for item in shows)

    movie = ok(run_tool(runtime, "cinema_showtimes", {"movie_id": "movie-001", "limit": 10}))
    movie_shows = assert_mock_items(movie, kind="item", domain="cinema", provider=PROVIDERS["cinema"])
    assert len(movie_shows) == 3
    assert all(item.attributes["movie_id"] == "movie-001" for item in movie_shows)

    # A previously displayed movie card can resolve the showtime lookup too.
    movie_card = items_of(ok(run_tool(runtime, "cinema_movies", {"genre": "科幻"})))[0]
    from_card = ok(run_tool(runtime, "cinema_showtimes", {"limit": 10}, ui_target=entry_for(movie_card)))
    assert {item.attributes["movie_id"] for item in items_of(from_card)} == {"movie-001"}

    preferred = ok(run_tool(runtime, "cinema_showtimes",
                            {"city": "上海", "prefer_time": "18:00", "limit": 10}))
    preferred_shows = assert_mock_items(preferred, kind="item", domain="cinema", provider=PROVIDERS["cinema"])
    assert [item.attributes["start_time"] for item in preferred_shows] == ["19:40", "22:10"]


def test_cinema_showtimes_falls_back_when_prefer_time_has_no_match(runtime):
    result = ok(run_tool(runtime, "cinema_showtimes",
                         {"city": "上海", "prefer_time": "23:59", "limit": 10}))
    shows = assert_mock_items(result, kind="item", domain="cinema", provider=PROVIDERS["cinema"])
    assert len(shows) == 6  # all shows retained, only explained in text
    assert "23:59" in result.text and "全部模拟场次" in result.text


def test_cinema_seats_layout_is_deterministic(runtime):
    first = ok(run_tool(runtime, "cinema_seats", {"show_id": "show-004"}))
    second = ok(run_tool(runtime, "cinema_seats", {"show_id": "show-004"}))
    seats = assert_mock_items(first, kind="seat", domain="cinema", provider=PROVIDERS["cinema"])
    assert len(seats) == 48
    assert [item.id for item in seats] == [item.id for item in items_of(second)]
    assert [(item.id, item.available) for item in seats] == [
        (item.id, item.available) for item in items_of(second)
    ]
    assert first.text == second.text
    # Row-major deterministic order and labels.
    assert [(item.row, item.number) for item in seats] == [
        (row, number) for row in ["A", "B", "C", "D", "E", "F"] for number in range(1, 9)
    ]
    # Recompute the documented availability rule independently.
    show = next(row for row in load("cinema")["showtimes"] if row["id"] == "show-004")
    blocked = set(show["unavailable"])
    recomputed = {}
    for item in seats:
        key = f"{item.row}{item.number}"
        if key in blocked:
            expected = False
        else:
            expected = hashlib.sha256(f"{show['id']}:{key}".encode("utf-8")).digest()[0] % 5 != 0
        recomputed[key] = expected
        assert item.available is expected
    assert any(value for value in recomputed.values())
    assert not all(recomputed.values())


def test_cinema_seats_truncates_large_hall_to_contract_limit(runtime):
    big = ok(run_tool(runtime, "cinema_seats", {"show_id": "show-003"}))
    seats = assert_mock_items(big, kind="seat", domain="cinema", provider=PROVIDERS["cinema"])
    assert len(seats) == 100  # BusinessData cap; 10 rows x 12 columns = 120 seats
    assert "仅展示前100个" in big.text
    assert len({item.id for item in seats}) == 100


def test_cinema_book_selects_adjacent_available_seats_deterministically(runtime):
    first = ok(run_tool(runtime, "cinema_book", {"show_id": "show-004", "count": 3}))
    second = ok(run_tool(runtime, "cinema_book", {"show_id": "show-004", "count": 3}))
    booked = assert_mock_items(first, kind="item", domain="cinema", provider=PROVIDERS["cinema"])
    assert len(booked) == 1
    booking = booked[0]
    assert booking.attributes["simulated"] is True
    assert booking.attributes["show_id"] == "show-004"
    assert booking.attributes["seats"] == "C3,C4,C5"
    assert booking.attributes["booking_id"] == booking.id
    assert booking.attributes["total_price_cny"] == 38 * 3
    assert [item.attributes["seats"] for item in items_of(second)] == [booking.attributes["seats"]]
    assert [item.attributes["booking_id"] for item in items_of(second)] == [
        booking.attributes["booking_id"]
    ]
    assert second.text == first.text

    # Every booked seat exists in the seat map, is available and is adjacent in one row.
    seat_map = {f"{item.row}{item.number}": item for item in items_of(
        ok(run_tool(runtime, "cinema_seats", {"show_id": "show-004"}))
    )}
    row = booking.attributes["seats"].split(",")[0][0]
    numbers = [int(value[1:]) for value in booking.attributes["seats"].split(",")]
    assert len(numbers) == 3
    assert numbers == list(range(numbers[0], numbers[0] + 3))
    assert all(seat_map[f"{row}{number}"].available for number in numbers)
    assert {seat_map[f"{row}{number}"].row for number in numbers} == {row}


def test_cinema_book_sold_out_show_has_no_adjacent_seats(runtime):
    outcome = run_tool(runtime, "cinema_book", {"show_id": "show-018", "count": 2})
    assert outcome.status == "failed"
    assert outcome.code == "no_adjacent_seats"
    assert outcome.invoked is True
    seats = ok(run_tool(runtime, "cinema_seats", {"show_id": "show-018"}))
    assert len(items_of(seats)) == 8
    assert all(item.available is False for item in items_of(seats))


def test_cinema_book_is_explicitly_simulated(runtime):
    result = ok(run_tool(runtime, "cinema_book", {"show_id": "show-005", "count": 2}))
    assert "模拟" in result.text
    assert "支付成功" not in result.text
    assert "已出票" not in result.text
    for item in items_of(result):
        assert item.source == "mock"
        assert item.attributes["simulated"] is True


def test_trip_plan_from_template_is_ordered_and_deterministic(runtime):
    first = ok(run_tool(runtime, "trip_plan", {"destination": "镜湖景区"}))
    stops = assert_mock_items(first, kind="item", domain="trip", provider=PROVIDERS["trip"])
    assert [item.label for item in stops] == ["镜湖东门", "湖心观景台", "竹影步道", "湖畔茶舍"]
    assert [item.attributes["order"] for item in stops] == [1, 2, 3, 4]
    assert [item.attributes["day"] for item in stops] == [1, 1, 1, 1]
    arrivals = []
    for item in stops:
        assert item.attributes["simulated"] is True
        assert item.attributes["distance_m"] >= 0
        assert item.attributes["stay_min"] >= 1
        assert item.attributes["category"]
        hours, minutes = item.attributes["arrive_time"].split(":")
        arrivals.append(int(hours) * 60 + int(minutes))
    assert arrivals == sorted(arrivals) and len(set(arrivals)) == len(arrivals)
    assert "模拟" in first.text and "总行驶" in first.text
    assert "总时长" in first.text and "总停留" in first.text

    second = ok(run_tool(runtime, "trip_plan", {"destination": "镜湖景区"}))
    assert [item.id for item in items_of(second)] == [item.id for item in stops]
    assert second.text == first.text


def test_trip_plan_honours_custom_stops_and_day_grouping(runtime):
    result = ok(run_tool(runtime, "trip_plan", {
        "destination": "镜湖景区",
        "stops": ["湖畔茶舍", "未知露营地", "镜湖东门"],
        "days": 2,
    }))
    stops = assert_mock_items(result, kind="item", domain="trip", provider=PROVIDERS["trip"])
    assert [item.label for item in stops] == ["湖畔茶舍", "未知露营地", "镜湖东门"]
    assert stops[1].attributes["category"] == "自定义"
    assert [item.attributes["order"] for item in stops] == [1, 2, 3]
    assert [item.attributes["day"] for item in stops] == [1, 1, 2]
    for day in {1, 2}:
        times = []
        for item in (stop for stop in stops if stop.attributes["day"] == day):
            hours, minutes = item.attributes["arrive_time"].split(":")
            times.append(int(hours) * 60 + int(minutes))
        assert times == sorted(times)

    repeated = ok(run_tool(runtime, "trip_plan", {
        "destination": "镜湖景区",
        "stops": ["湖畔茶舍", "未知露营地", "镜湖东门"],
        "days": 2,
    }))
    assert repeated.text == result.text

    three_days = ok(run_tool(runtime, "trip_plan", {
        "destination": "镜湖景区",
        "stops": ["镜湖东门", "竹影步道", "湖畔茶舍"],
        "days": 3,
    }))
    assert [item.attributes["day"] for item in items_of(three_days)] == [1, 2, 3]


def test_trip_plan_uses_cross_domain_ui_target_destination(runtime):
    location = fixtures.city_location("上海")
    target = ViewEntry.model_validate({
        "id": "s1.poi-yunshan", "label": "云杉古镇", "source": "mock",
        "item": {
            "kind": "poi", "id": "poi-yunshan", "label": "云杉古镇", "source": "mock",
            "provider": "fixture-navigation", "location": location.model_dump(),
            "attributes": {"domain": "navigation", "city": "上海"},
        },
    })
    result = ok(run_tool(runtime, "trip_plan", {}, ui_target=target))
    stops = assert_mock_items(result, kind="item", domain="trip", provider=PROVIDERS["trip"])
    assert [item.label for item in stops] == ["古镇牌坊", "老手艺街", "石桥码头", "古巷饭馆"]

    music_target = ViewEntry.model_validate({
        "id": "s1.song-001", "label": "歌曲", "source": "mock",
        "item": {"kind": "item", "id": "song-001", "label": "歌曲", "source": "mock",
                 "provider": "fixture-music", "attributes": {"domain": "music"}},
    })
    outcome = run_tool(runtime, "trip_plan", {}, ui_target=music_target)
    assert outcome.status == "failed" and outcome.code == "ui_target_invalid"


def test_trip_plan_requires_a_destination(runtime):
    outcome = run_tool(runtime, "trip_plan", {})
    assert outcome.status == "failed"
    assert outcome.code == "trip_destination_required"

    by_city = ok(run_tool(runtime, "trip_plan", {"city": "杭州"}))
    assert [item.label for item in items_of(by_city)] == [
        "镜湖东门", "湖心观景台", "竹影步道", "湖畔茶舍",
    ]
    custom = ok(run_tool(runtime, "trip_plan", {"destination": "海边露营地"}))
    assert [item.label for item in items_of(custom)] == [
        "海边露营地主入口", "海边露营地观景区", "海边露营地休息站",
    ]


def test_manual_search_scores_keyword_hits_and_filters_section(runtime):
    first = ok(run_tool(runtime, "manual_search", {"query": "空调"}))
    articles = assert_mock_items(first, kind="item", domain="manual", provider=PROVIDERS["manual"])
    assert articles[0].label == "如何调节主驾空调温度"  # highest hit count
    assert all({"section", "page", "keywords"} <= set(item.attributes) for item in articles)
    assert len(articles) == 2

    second = ok(run_tool(runtime, "manual_search", {"query": "空调"}))
    assert [item.id for item in items_of(second)] == [item.id for item in articles]
    assert second.text == first.text

    limited = ok(run_tool(runtime, "manual_search", {"query": "座椅", "section": "座椅与空间", "limit": 1}))
    assert len(items_of(limited)) == 1
    assert items_of(limited)[0].attributes["section"] == "座椅与空间"

    filtered = ok(run_tool(runtime, "manual_search", {"query": "安全", "section": "轮胎与车轮", "limit": 10}))
    assert all(item.attributes["section"] == "轮胎与车轮" for item in items_of(filtered))


def test_manual_read_prefers_ui_target_then_id_then_section(runtime):
    listed = ok(run_tool(runtime, "manual_search", {"query": "空调"}))
    target = items_of(listed)[0]
    by_target = ok(run_tool(runtime, "manual_read", {"article_id": "manual-007"}, ui_target=entry_for(target)))
    assert items_of(by_target)[0].id == target.id
    assert "主驾温区" in by_target.text

    by_id = ok(run_tool(runtime, "manual_read", {"article_id": "manual-007"}))
    by_id_items = assert_mock_items(by_id, kind="item", domain="manual", provider=PROVIDERS["manual"])
    assert by_id_items[0].label == "胎压报警灯亮起怎么办"
    assert "胎压报警灯亮起时" in by_id.text

    by_section = ok(run_tool(runtime, "manual_read", {"section": "轮胎与车轮"}))
    assert items_of(by_section)[0].id == "manual-007"


WRONG_DOMAIN_ENTRY = ViewEntry.model_validate({
    "id": "s1.song-001", "label": "歌曲", "source": "mock",
    "item": {"kind": "item", "id": "song-001", "label": "歌曲", "source": "mock",
             "provider": "fixture-music", "attributes": {"domain": "music"}},
})


@pytest.mark.parametrize("tool, arguments", [
    ("dining_detail", {}),
    ("cinema_seats", {}),
    ("cinema_book", {}),
    ("manual_read", {}),
])
def test_wrong_domain_ui_target_is_rejected(runtime, tool, arguments):
    outcome = run_tool(runtime, tool, arguments, ui_target=WRONG_DOMAIN_ENTRY)
    assert outcome.status == "failed"
    assert outcome.code == "ui_target_invalid"


@pytest.mark.parametrize("tool, arguments", [
    ("dining_detail", {}),
    ("cinema_seats", {}),
    ("cinema_book", {}),
    ("manual_read", {}),
])
def test_missing_ui_target_and_id_is_reported(runtime, tool, arguments):
    outcome = run_tool(runtime, tool, arguments)
    assert outcome.status == "failed"
    assert outcome.code == "ui_target_missing"


@pytest.mark.parametrize("tool, arguments, code", [
    ("dining_detail", {"restaurant_id": "restaurant-missing"}, "restaurant_not_found"),
    ("cinema_seats", {"show_id": "show-missing"}, "show_not_found"),
    ("cinema_book", {"show_id": "show-missing"}, "show_not_found"),
    ("manual_read", {"article_id": "article-missing"}, "article_not_found"),
    ("manual_read", {"section": "不存在的章节"}, "article_not_found"),
])
def test_unknown_ids_return_domain_not_found_codes(runtime, tool, arguments, code):
    outcome = run_tool(runtime, tool, arguments)
    assert outcome.status == "failed"
    assert outcome.code == code


def test_failed_step_does_not_block_independent_step(runtime):
    outcomes, _ = execute(runtime, [
        {"id": "a", "tool": "dining_detail", "arguments": {"restaurant_id": "restaurant-missing"}},
        {"id": "b", "tool": "music_search", "arguments": {}},
        {"id": "c", "tool": "cinema_seats", "arguments": {"show_id": "show-missing"}},
        {"id": "d", "tool": "manual_search", "arguments": {"query": "空调"}},
    ])
    assert [item.status for item in outcomes] == ["failed", "succeeded", "failed", "succeeded"]
    assert outcomes[0].code == "restaurant_not_found"
    assert outcomes[2].code == "show_not_found"


def test_dependent_step_is_skipped_after_failure(runtime):
    outcomes, _ = execute(runtime, [
        {"id": "a", "tool": "dining_detail", "arguments": {"restaurant_id": "restaurant-missing"}},
        {"id": "b", "tool": "manual_read", "arguments": {"article_id": "manual-001"},
         "requires": ["a"]},
    ])
    assert [item.status for item in outcomes] == ["failed", "skipped"]
    assert outcomes[1].code == "dependency_failed"


def test_domain_tools_never_mutate_vehicle_or_playback(runtime):
    outcomes, session = execute(runtime, [
        {"id": "m", "tool": "music_search", "arguments": {}},
        {"id": "d", "tool": "dining_search", "arguments": {"city": "上海"}},
        {"id": "s", "tool": "cinema_seats", "arguments": {"show_id": "show-004"}},
        {"id": "b", "tool": "cinema_book", "arguments": {"show_id": "show-004", "count": 2}},
        {"id": "t", "tool": "trip_plan", "arguments": {"destination": "镜湖景区"}},
        {"id": "r", "tool": "manual_search", "arguments": {"query": "空调"}},
    ])
    assert all(item.status == "succeeded" for item in outcomes)
    assert session.vehicle.revision == 0
    assert not session.operations
    assert session.vehicle.playing is False

    # music_search alone must not start playback either.
    outcome, music_session = execute(runtime, [{"id": "m", "tool": "music_search", "arguments": {}}])
    assert outcome[0].status == "succeeded"
    assert music_session.vehicle.revision == 0 and music_session.vehicle.playing is False
    assert not music_session.operations


@pytest.mark.parametrize("tool, arguments", [
    ("music_search", {"keywords": "不存在的旋律"}),
    ("dining_search", {"max_price": 1}),
    ("cinema_movies", {"city": "三亚"}),
    ("cinema_showtimes", {"movie_id": "movie-missing"}),
    ("manual_search", {"query": "量子发动机"}),
])
def test_empty_search_results_are_valid_empty_business_data(runtime, tool, arguments):
    result = ok(run_tool(runtime, tool, arguments))
    assert isinstance(result.data, BusinessData)
    assert result.data.items == ()
    assert result.text
    assert result.source == "mock"


def test_fixture_catalogues_are_complete_and_consistent():
    cities = set(city_names())

    songs = fixture_items("music")
    assert len(songs) >= 12
    assert len({row["id"] for row in songs}) == len(songs)
    for row in songs:
        assert IDENTIFIER.fullmatch(row["id"])
        assert row["title"] and row["artist"] and row["genre"]
        assert 60 <= row["duration_s"] <= 600

    restaurants = fixture_items("dining")
    assert len(restaurants) >= 12
    assert len({row["id"] for row in restaurants}) == len(restaurants)
    assert len({row["city"] for row in restaurants}) >= 4
    for row in restaurants:
        assert IDENTIFIER.fullmatch(row["id"])
        assert normalize_city(row["city"]) in cities
        assert row["label"] and row["address"] and row["cuisine"]
        assert 1 <= row["price_cny"] <= 10000
        assert 0 <= row["rating"] <= 5
        assert row["distance_m"] >= 0
        assert -180 <= row["longitude"] <= 180 and -90 <= row["latitude"] <= 90
        assert isinstance(row["tags"], list) and row["tags"]
        assert re.fullmatch(r"\d{2}:\d{2}-\d{2}:\d{2}", row["open_hours"]) or row["open_hours"]

    cinema = load("cinema")
    movies = cinema["movies"]
    cinemas = cinema["cinemas"]
    showtimes = cinema["showtimes"]
    assert len(movies) >= 4
    assert len({row["id"] for row in movies}) == len(movies)
    assert len({row["city"] for row in movies}) >= 4
    movie_ids = {row["id"] for row in movies}
    cinema_cities = {}
    for row in cinemas:
        assert IDENTIFIER.fullmatch(row["id"])
        assert normalize_city(row["city"]) in cities
        cinema_cities[row["id"]] = normalize_city(row["city"])
    for movie in movies:
        assert IDENTIFIER.fullmatch(movie["id"])
        assert normalize_city(movie["city"]) in cities
        assert movie["title"] and movie["genre"]
        assert 60 <= movie["duration_min"] <= 240
        assert 0 <= movie["rating"] <= 10
    per_movie = {}
    for show in showtimes:
        assert IDENTIFIER.fullmatch(show["id"])
        assert show["movie_id"] in movie_ids
        assert show["cinema_id"] in cinema_cities
        assert cinema_cities[show["cinema_id"]] in cities
        assert re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", show["start"])
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", show["date"])
        assert show["price_cny"] >= 1 and show["hall"]
        assert show["columns"] >= 1 and isinstance(show["rows"], list) and show["rows"]
        assert len(set(show["rows"])) == len(show["rows"])
        valid_seats = {f"{row}{number}" for row in show["rows"] for number in range(1, show["columns"] + 1)}
        assert set(show["unavailable"]) <= valid_seats
        per_movie[show["movie_id"]] = per_movie.get(show["movie_id"], 0) + 1
    assert per_movie and all(count >= 2 for count in per_movie.values())

    templates = fixture_items("trip")
    assert len(templates) >= 4
    assert len({row["id"] for row in templates}) == len(templates)
    for template in templates:
        assert IDENTIFIER.fullmatch(template["id"])
        assert normalize_city(template["city"]) in cities
        assert template["destination"]
        stop_names = [stop["name"] for stop in template["stops"]]
        assert 1 <= len(stop_names) <= 5
        assert len(set(stop_names)) == len(stop_names)
        for stop in template["stops"]:
            assert stop["name"] and stop["category"]
            assert stop["stay_min"] >= 1 and stop["distance_m"] >= 0

    articles = fixture_items("manual")
    assert len(articles) >= 10
    assert len({row["id"] for row in articles}) == len(articles)
    for row in articles:
        assert IDENTIFIER.fullmatch(row["id"])
        assert row["title"] and row["section"] and row["body"]
        assert row["page"] >= 1
        assert isinstance(row["keywords"], list) and row["keywords"]


def test_parameter_models_reject_invalid_values():
    with pytest.raises(ValidationError):
        MusicQuery(limit=0)
    with pytest.raises(ValidationError):
        MusicQuery(limit=11)
    with pytest.raises(ValidationError):
        MusicQuery(limit=True)  # strict integers only
    with pytest.raises(ValidationError):
        MusicQuery(keywords="")
    with pytest.raises(ValidationError):
        MusicQuery(keywords="歌曲", unexpected=True)  # extra="forbid"
    with pytest.raises(ValidationError):
        DiningQuery(max_price=0)
    with pytest.raises(ValidationError):
        DiningQuery(min_rating=5.5)
    with pytest.raises(ValidationError):
        DiningQuery(sort_by="popular")
    with pytest.raises(ValidationError):
        DiningDetail(restaurant_id="")
    with pytest.raises(ValidationError):
        CinemaSeats(count=7)
    with pytest.raises(ValidationError):
        CinemaBook(show_id="show-001", count=0)
    with pytest.raises(ValidationError):
        CinemaShowtimes(prefer_time="24:00")
    with pytest.raises(ValidationError):
        CinemaMovies(limit=11)
    with pytest.raises(ValidationError):
        TripPlan(days=4)
    with pytest.raises(ValidationError):
        TripPlan(stops=tuple("abcdef"))
    with pytest.raises(ValidationError):
        ManualSearch(query="")
    with pytest.raises(ValidationError):
        ManualRead(section="")


def test_executor_reports_invalid_arguments_safely(runtime):
    outcome = run_tool(runtime, "music_search", {"limit": 99})
    assert outcome.status == "failed"
    assert outcome.code == "invalid_arguments"
    assert outcome.invoked is False
    outcome = run_tool(runtime, "dining_search", {"sort_by": "popular"})
    assert outcome.status == "failed" and outcome.code == "invalid_arguments"
