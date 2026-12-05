"""Deterministic fixture catalog for contest and development business data.

The official contest mock data is not published yet; every record here is
self-authored for development and must be labelled as mock data, never as a
substitute for the organiser's official fixture or a real provider response.
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any

from drivemind.contracts import Location

from .common import location

DATA_PACKAGE = "drivemind.services.data"
DEFAULT_CITY = "上海"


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


def fixture_items(name: str) -> tuple[dict[str, Any], ...]:
    data = load(name)
    rows = data.get("items", data)
    if not isinstance(rows, list):
        raise ValueError(f"Fixture {name} has no item list.")
    return tuple(rows)
