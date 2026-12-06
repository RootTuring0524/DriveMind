"""Deterministic fixture catalog for contest and development business data.

The official contest mock data is not published yet; every record here is
self-authored for development and must be labelled as mock data, never as a
substitute for the organiser's official fixture or a real provider response.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Any

from drivemind.contracts import Location

from .common import location

DATA_PACKAGE = "drivemind.services.data"
DEFAULT_CITY = "上海"
#: Single source of truth for the contest/development mock current position.
#: Live mode MUST NOT use this: real location comes from the live provider path.
CURRENT_CITY = DEFAULT_CITY
#: Placeholders a planner may send when it means "the current location".
CURRENT_SYNONYMS = frozenset({
    "current", "current location", "current_city", "current-city",
    "当前位置", "当前城市", "当前", "本地", "这里", "这边", "我这边", "我的位置", "所在地",
})
#: General nearby markers that allow a mock query to use the mock current city.
NEAR_MARKERS = ("附近", "周围", "周边", "这里", "这边", "本地", "当前", "当前位置", "我附近", "离我近", "就近", "外面")


@dataclass(frozen=True)
class CityResolution:
    """City resolved for a mock business query, with explicit provenance."""

    city: str | None
    origin: str  # argument | current_location | landmark | none
    landmark: str | None = None
    note: str | None = None


def normalize_city(city: str | None) -> str:
    """Normalise a Chinese city name used by fixtures and city lookup."""
    value = (city or "").strip()
    for suffix in ("市", "地区", "自治州"):
        value = value.removesuffix(suffix)
    return value or DEFAULT_CITY


@lru_cache(maxsize=None)
def load(name: str) -> dict[str, Any]:
    path = resources.files(DATA_PACKAGE).joinpath(f"{name}.json")
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def city_table() -> dict[str, dict[str, Any]]:
    return load("cities")


def city_names() -> tuple[str, ...]:
    return tuple(city_table())


def city_location(city: str | None) -> Location:
    row = city_table().get(normalize_city(city))
    if row is None:
        row = city_table()[DEFAULT_CITY]
    return location(float(row["longitude"]), float(row["latitude"]))


def mock_current_city() -> str:
    """Contest/development mock current city (never used by live mode)."""
    return CURRENT_CITY


@lru_cache(maxsize=None)
def landmark_table() -> dict[str, str]:
    data = load("landmarks")
    rows = data.get("landmarks", data)
    return {str(name): str(city) for name, city in rows.items()}


def _find_city(text: str) -> str | None:
    folded = text.casefold()
    for city in sorted(city_names(), key=len, reverse=True):
        if city.casefold() in folded:
            return city
    return None


def _find_landmark(text: str) -> str | None:
    for name in sorted(landmark_table(), key=len, reverse=True):
        if name in text:
            return name
    return None


def resolve_query_city(city: str | None = None, *hints: str | None) -> CityResolution:
    """Resolve a mock business city with explicit provenance.

    Rules (mock/contest only; live business calls keep provider arguments as-is):
    1. explicit city argument wins, except current-location placeholders;
    2. a city name appearing in the query/keyword hint is used;
    3. a known landmark maps to its city through ``landmarks.json``;
    4. a nearby/current marker uses the single mock current city;
    5. otherwise no city constraint (the caller must not invent one).
    """
    raw_city = (city or "").strip()
    if raw_city.casefold() in CURRENT_SYNONYMS:
        return CityResolution(mock_current_city(), "current_location",
                              note=f"模拟当前位置：{mock_current_city()}")
    if raw_city:
        return CityResolution(normalize_city(raw_city), "argument")

    text = " ".join(hint.strip() for hint in hints if isinstance(hint, str) and hint.strip())
    if not text:
        return CityResolution(None, "none")
    found_city = _find_city(text)
    if found_city:
        return CityResolution(found_city, "argument")
    found_landmark = _find_landmark(text)
    if found_landmark:
        mapped = landmark_table()[found_landmark]
        return CityResolution(mapped, "landmark", found_landmark,
                              note=f"模拟地标：{found_landmark}（{mapped}）")
    folded = text.casefold()
    if folded in CURRENT_SYNONYMS or any(marker in folded for marker in NEAR_MARKERS):
        return CityResolution(mock_current_city(), "current_location",
                              note=f"模拟当前位置：{mock_current_city()}")
    return CityResolution(None, "none")


def fixture_items(name: str) -> tuple[dict[str, Any], ...]:
    data = load(name)
    rows = data.get("items", data)
    if not isinstance(rows, list):
        raise ValueError(f"Fixture {name} has no item list.")
    return tuple(rows)
