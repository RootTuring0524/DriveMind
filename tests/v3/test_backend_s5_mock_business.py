"""S5 D-013..D-015 mock business supplement tests (offline, no paid calls).

Covers the general landmark/city resolver, contest mock current-position usage,
extended self-authored mock coverage, explicit mock labelling and the guarantee
that the live weather path keeps provider arguments unchanged.
"""

import asyncio
import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from drivemind.config import Settings
from drivemind.contracts import Mode
from drivemind.core.registry import ToolFailure
from drivemind.services import fixtures
from drivemind.services.dining import DiningQuery, _mock_search as dining_mock_search
from drivemind.services.energy import FuelQuery, _mock_fuel
from drivemind.services.fixtures import (
    CURRENT_CITY,
    CityResolution,
    resolve_query_city,
)
from drivemind.services.weather import Weather, fixture as weather_fixture, result as weather_result

DATASETS = Path(__file__).resolve().parents[2] / "drivemind" / "services" / "data"
GENERIC_LANDMARKS = {
    "人民广场": "上海",
    "西湖": "杭州",
    "春熙路": "成都",
    "鼓浪屿": "厦门",
    "夫子庙": "南京",
    "黄鹤楼": "武汉",
}


def test_landmark_resolver_is_general_not_question_specific():
    for landmark, city in GENERIC_LANDMARKS.items():
        resolution = resolve_query_city(None, f"{landmark}附近")
        assert resolution.city == city
        assert resolution.origin == "landmark"
        assert resolution.landmark == landmark
        assert resolution.landmark in resolution.note
        assert "模拟" in resolution.note


def test_explicit_city_conflicting_with_landmark_is_clarified_not_silently_widened():
    resolution = resolve_query_city("北京", "人民广场附近")
    assert resolution.city == "北京"
    assert resolution.origin == "conflict"
    assert resolution.conflict is True
    assert "冲突" in (resolution.note or "")


def test_city_name_in_hint_is_used_without_landmark():
    resolution = resolve_query_city(None, "上海人民广场附近")
    assert resolution.city == "上海" and resolution.origin == "argument"


def test_current_location_placeholders_and_nearby_markers():
    for hint in ("current", "当前位置", "我这里附近", "附近的餐厅"):
        resolution = resolve_query_city(None, hint)
        assert resolution.city == CURRENT_CITY
        assert resolution.origin == "current_location"
        assert "模拟当前位置" in resolution.note


def test_unknown_landmark_or_hint_does_not_invent_a_city():
    assert resolve_query_city(None, "qqqq-unknown-place") == CityResolution(None, "none")
    assert resolve_query_city() == CityResolution(None, "none")


def test_mock_fuel_landmark_near_query_returns_structured_items_with_mock_note():
    result = _mock_fuel(FuelQuery(near="人民广场附近", sort_by="distance", limit=5), None)
    assert result.source == "mock"
    items = result.data.items if result.data is not None else []
    assert items, "mock landmark fuel search must return structured fuel stations"
    assert all(item.source == "mock" for item in items)
    assert all(item.attributes.get("city") == "上海" for item in items)
    distances = [item.attributes["distance_m"] for item in items]
    assert distances == sorted(distances)
    assert "模拟地标" in result.text and "人民广场" in result.text


def test_mock_fuel_general_landmark_and_current_location():
    hangzhou = _mock_fuel(FuelQuery(near="西湖附近", limit=5), None)
    assert hangzhou.data is not None and hangzhou.data.items
    assert all(item.attributes.get("city") == "杭州" for item in hangzhou.data.items)

    nearby = _mock_fuel(FuelQuery(near="附近的加油站", limit=5), None)
    assert nearby.data is not None and nearby.data.items
    assert all(item.attributes.get("city") == CURRENT_CITY for item in nearby.data.items)
    assert "模拟当前位置" in nearby.text


def test_mock_fuel_unknown_explicit_city_stays_empty_without_silent_fallback():
    result = _mock_fuel(FuelQuery(city="未知城市", limit=5), None)
    assert result.source == "mock"
    assert result.data is None or not result.data.items


def test_mock_dining_landmark_near_query_returns_mock_items():
    for landmark, city in GENERIC_LANDMARKS.items():
        result = dining_mock_search(DiningQuery(keywords=f"{landmark}附近", limit=3), None)
        assert result.source == "mock"
        assert result.data is not None and result.data.items
        assert all(item.attributes.get("city") == city for item in result.data.items)
        assert "模拟地标" in result.text


def test_mock_dining_near_without_city_uses_mock_current_location():
    result = dining_mock_search(DiningQuery(keywords="附近的餐厅", limit=3), None)
    assert result.data is not None and result.data.items
    assert all(item.attributes.get("city") == CURRENT_CITY for item in result.data.items)
    assert "模拟当前位置" in result.text


def test_mock_weather_current_landmark_and_extended_cities():
    settings = Settings(mode=Mode.DEV)
    current = asyncio.run(Weather(settings)("current"))
    assert current.source == "mock" and current.title == f"{CURRENT_CITY}天气"
    assert "模拟当前位置" in current.text

    landmark = asyncio.run(Weather(settings)("人民广场"))
    assert landmark.title == f"{CURRENT_CITY}天气" and "模拟地标" in landmark.text

    for city in fixtures.city_names():
        result = asyncio.run(Weather(settings)(city))
        assert result.source == "mock" and result.title == f"{city}天气"

    with pytest.raises(ToolFailure):
        weather_fixture("不在模拟数据中的城市")


def test_live_weather_keeps_provider_arguments_unchanged():
    captured: list[str] = []

    class CapturingWeather(Weather):
        async def lookup(self, city):
            captured.append(city)
            return weather_result(city, "晴", 20, "clear", "real")

    settings = Settings(mode=Mode.LIVE, amap_web_key=SecretStr("fake-amap-key"))
    result = asyncio.run(CapturingWeather(settings)("current"))
    assert captured == ["current"]  # live path never maps placeholders to mock location
    assert result.source == "real"
    assert "模拟当前位置" not in result.text


def test_extended_mock_data_covers_all_fixture_cities():
    cities = set(fixtures.city_names())
    assert len(cities) == 14
    for name in ("dining", "fuel"):
        rows = fixtures.fixture_items(name)
        assert {str(row["city"]) for row in rows} == cities, name
        assert len({row["id"] for row in rows}) == len(rows)
    weather = json.loads((DATASETS / "weather.json").read_text(encoding="utf-8"))
    assert set(weather) == cities
    landmarks = fixtures.landmark_table()
    assert len(landmarks) >= 20
    assert set(landmarks.values()) == cities
    for name in ("dining", "fuel"):
        assert all(fixtures.normalize_city(row["city"]) in cities
                   for row in fixtures.fixture_items(name))


def test_mock_fuel_landmark_reaches_runtime_end_to_end():
    """Execute the observed a2-13 plan offline; the fixed mock business returns items."""
    from uuid import uuid4

    from drivemind.assembly import create_runtime
    from drivemind.contracts import Plan, TurnRequest

    class FixedPlanner:
        provider = "mock"
        model = "fixed-plan"

        async def plan(self, messages, attempt):
            return Plan.model_validate({"steps": [{
                "id": "step1", "tool": "energy_fuel_search",
                "arguments": {"near": "人民广场", "sort_by": "distance", "limit": 5},
                "requires": [],
            }]})

    runtime = create_runtime(Settings(mode=Mode.CONTEST, catalog="all10"), planner=FixedPlanner())
    result = asyncio.run(runtime.turn(TurnRequest(
        query="帮我找一下人民广场附近按距离排序的加油站", session_id=uuid4())))
    assert result.status == "success"
    assert [call.tool for call in result.actual_calls] == ["energy_fuel_search"]
    outcome = next(item for item in result.outcomes if item.tool == "energy_fuel_search")
    assert outcome.result is not None and outcome.result.source == "mock"
    assert outcome.result.data is not None and outcome.result.data.items
    assert "模拟地标" in outcome.result.text


def test_mock_fix_has_no_evaluation_sentence_hardcoding():
    service_dir = Path(__file__).resolve().parents[2] / "drivemind" / "services"
    text = "\n".join((service_dir / name).read_text(encoding="utf-8")
                     for name in ("fixtures.py", "dining.py", "energy.py", "weather.py"))
    forbidden = ("a2-13", "人民广场附近按距离排序", "帮我找一下人民广场", "山西路", "a2-21")
    for phrase in forbidden:
        assert phrase not in text


def test_cinema_tool_descriptions_are_explicit_about_movies_vs_showtimes():
    from drivemind.assembly import create_runtime

    runtime = create_runtime(Settings(mode=Mode.DEV, catalog="all10"))
    movies = runtime.registry.get("cinema_movies")
    showtimes = runtime.registry.get("cinema_showtimes")
    assert movies is not None and showtimes is not None
    movie_text = movies.description.casefold()
    show_text = showtimes.description.casefold()
    assert "movie" in movie_text and ("not for cinema showtimes" in movie_text or "not showtimes" in movie_text)
    assert "showtime" in show_text or "排片" in show_text
    assert len(movies.description) <= 240 and len(showtimes.description) <= 240
