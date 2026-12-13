"""S6 final-correction B-group regressions.

Covers the general city+landmark resolver (including a2-13 and conflict
clarification), real AMap itinerary planning with code-computed estimates, and
the live navigation origin boundary. All provider traffic is replaced by
``httpx.MockTransport``; these tests never call a paid/real service.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Domain, Mode, Plan
from drivemind.core.state import Session
from drivemind.services.dining import DiningQuery
from drivemind.services.energy import EnergyQuery, FuelQuery
from drivemind.services.fixtures import resolve_query_city
from drivemind.services.trip import TripPlan

ROOT = Path(__file__).resolve().parents[2]
FAKE_KEY = "fake-amap-web-key-not-real-final-correction-0001"
REAL_ASYNC_CLIENT = httpx.AsyncClient


@pytest.fixture
def settings(tmp_path):
    return Settings(catalog="all10", ledger_path=tmp_path / "ledger.jsonl")


def live_keyed(settings):
    return replace(settings, mode=Mode.LIVE, amap_web_key=SecretStr(FAKE_KEY))


class Transport:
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


def run_tool(settings, name, arguments):
    runtime = create_runtime(settings)
    plan = Plan.model_validate({"steps": [{"id": "s", "tool": name, "arguments": arguments}]})
    session = Session()

    async def go():
        outcomes = await runtime.executor.execute(plan, session, uuid4(), "driver", None)
        return outcomes[0], session

    return asyncio.run(go())


def ok(outcome):
    assert outcome.status == "succeeded", outcome.code
    assert outcome.result is not None
    return outcome.result


def items(outcome):
    result = ok(outcome)
    assert result.data is not None
    return list(result.data.items)


# ------------------------------------------------------------------ a2-13 resolver

def test_explicit_city_plus_known_landmark_resolves_city_level_without_near_substring():
    same = resolve_query_city("上海", "人民广场")
    assert (same.city, same.origin, same.landmark) == ("上海", "landmark", "人民广场")
    assert same.skip_near_filter and not same.conflict

    generic = resolve_query_city("上海", "附近")
    assert generic.city == "上海" and generic.skip_near_filter and not generic.conflict


def test_explicit_city_plus_conflicting_landmark_is_clarified_not_widened():
    resolution = resolve_query_city("北京", "人民广场")
    assert resolution.conflict is True
    assert resolution.city == "北京"
    assert "冲突" in (resolution.note or "")


def test_a2_13_fuel_query_returns_sorted_shanghai_items_offline(settings):
    outcome, _ = run_tool(settings, "energy_fuel_search", {
        "city": "上海", "near": "人民广场", "sort_by": "distance", "limit": 5,
    })
    result = ok(outcome)
    found = items(outcome)
    assert result.source == "mock"
    assert [item.id for item in found] == ["fuel-sh-01", "fuel-sh-02", "fuel-sh-03"]
    distances = [item.attributes["distance_m"] for item in found]
    assert distances == sorted(distances)
    assert "模拟地标" in result.text


def test_city_landmark_conflict_returns_no_irrelevant_fuel_rows(settings):
    outcome, _ = run_tool(settings, "energy_fuel_search", {
        "city": "北京", "near": "人民广场", "limit": 5,
    })
    result = ok(outcome)
    assert result.source == "mock"
    assert result.data is not None and not result.data.items
    assert "冲突" in result.text
    assert "未返回可能不相关的地点" in result.text


def test_charging_and_dining_use_same_general_city_landmark_resolution(settings):
    charge_outcome, _ = run_tool(settings, "energy_charging", {
        "city": "上海", "near": "人民广场", "sort_by": "distance", "limit": 5,
    })
    charge_items = items(charge_outcome)
    assert charge_items and all(item.source == "mock" for item in charge_items)
    assert {item.attributes["domain"] for item in charge_items} == {Domain.ENERGY.value}

    dining_outcome, _ = run_tool(settings, "dining_search", {
        "city": "上海", "keywords": "人民广场", "limit": 3,
    })
    dining_items = items(dining_outcome)
    assert dining_items and all(item.source == "mock" for item in dining_items)
    assert all(item.kind == "dining" for item in dining_items)


# ------------------------------------------------------------------ live trip planning

def amap_poi(poi_id, name, location, typecode="110000"):
    return {
        "id": poi_id, "name": name, "address": f"{name}地址", "location": location,
        "typecode": typecode, "distance": "100", "biz_ext": {"rating": "4.6", "cost": "50"},
    }


def trip_handler(request):
    path = request.url.path
    if path == "/v3/place/text":
        keyword = request.url.params["keywords"]
        if keyword in {"上海站", "人民广场"}:
            return httpx.Response(200, json={"status": "1", "pois": [
                amap_poi("B0TRIP001", "上海站", "121.455000,31.249000", "150200")]})
        if keyword == "外滩":
            return httpx.Response(200, json={"status": "1", "pois": [
                amap_poi("B0TRIP002", "外滩", "121.490000,31.240000", "110000")]})
        return httpx.Response(200, json={"status": "1", "pois": []})
    if path == "/v3/direction/driving":
        origin = request.url.params["origin"]
        destination = request.url.params["destination"]
        distance, duration = (2600, 720) if origin.endswith("31.249000") else (1800, 480)
        return httpx.Response(200, json={"status": "1", "route": {"paths": [{
            "distance": str(distance), "duration": str(duration),
            "steps": [{"polyline": f"{origin};121.470000,31.245000;{destination}"}],
        }]}})
    raise AssertionError(path)


def trip_handler_with_stop(request):
    if request.url.path == "/v3/place/text":
        keyword = request.url.params["keywords"]
        table = {
            "上海站": ("B0TRIP001", "上海站", "121.455000,31.249000", "150200"),
            "南京路": ("B0TRIP003", "南京路步行街", "121.475000,31.238000", "110000"),
            "外滩": ("B0TRIP002", "外滩", "121.490000,31.240000", "110000"),
        }
        if keyword in table:
            poi_id, name, location, typecode = table[keyword]
            return httpx.Response(200, json={"status": "1", "pois": [
                amap_poi(poi_id, name, location, typecode)]})
        return httpx.Response(200, json={"status": "1", "pois": []})
    if request.url.path == "/v3/direction/driving":
        origin = request.url.params["origin"]
        destination = request.url.params["destination"]
        distance, duration = (1000, 300) if origin.startswith("121.455") else (1200, 360)
        return httpx.Response(200, json={"status": "1", "route": {"paths": [{
            "distance": str(distance), "duration": str(duration),
            "steps": [{"polyline": f"{origin};121.470000,31.245000;{destination}"}],
        }]}})
    raise AssertionError(request.url.path)


def test_live_trip_plans_real_places_and_routes_with_computed_estimates(settings, monkeypatch):
    transport = install_transport(monkeypatch, trip_handler)
    outcome, session = run_tool(live_keyed(settings), "trip_plan", {
        "origin": "上海站", "destination": "外滩", "city": "上海",
    })
    result = ok(outcome)
    assert result.source == "real" and result.degraded is False
    assert "高德地图真实地点" in result.text
    assert "代码估算" in result.text
    assert transport.requests and all("key=" in str(req.url) for req in transport.requests)
    found = items(outcome)
    places = [item for item in found if item.kind in {"poi", "dining"}]
    routes = [item for item in found if item.kind == "route"]
    assert len(places) == 1 and len(routes) == 1
    assert places[0].source == "real" and places[0].label == "外滩"
    assert places[0].attributes["arrive_time_estimate"] == "00:12"  # relative clock; no fixed 09:00
    assert places[0].attributes["stay_min_estimate"] == 90
    assert routes[0].source == "real" and routes[0].distance_m == 2600
    assert routes[0].duration_s == 720
    assert not session.operations


def test_live_trip_requires_explicit_origin_and_does_not_invent_position(settings):
    outcome, _ = run_tool(live_keyed(settings), "trip_plan", {
        "destination": "外滩", "city": "上海",
    })
    assert outcome.status == "failed"
    assert outcome.code == "trip_origin_required"
    assert outcome.result is None


def test_live_trip_honours_user_stops_and_marks_missing_stops(settings, monkeypatch):
    install_transport(monkeypatch, trip_handler_with_stop)
    outcome, _ = run_tool(live_keyed(settings), "trip_plan", {
        "origin": "上海站", "destination": "外滩", "city": "上海",
        "stops": ["南京路", "不存在的景点"],
    })
    result = ok(outcome)
    assert result.source == "real"
    assert result.degraded is True
    assert "未找到这些停留点" in result.text
    assert "不存在的景点" in result.text
    found = items(outcome)
    places = [item for item in found if item.kind in {"poi", "dining"}]
    assert {item.label for item in places} == {"南京路步行街", "外滩"}
    assert len([item for item in found if item.kind == "route"]) == 2


def test_live_trip_missing_destination_is_explicit_failure_not_fake_stop(settings, monkeypatch):
    install_transport(monkeypatch, trip_handler)
    outcome, _ = run_tool(live_keyed(settings), "trip_plan", {
        "origin": "上海站", "destination": "不存在的地方", "city": "上海",
    })
    result = ok(outcome)
    assert result.source == "real" and result.degraded is True
    assert result.detail == "amap_destination_not_found"
    assert result.data is None or not result.data.items


def test_live_trip_amap_unavailable_is_explicit(settings, monkeypatch):
    def handler(request):
        return httpx.Response(500)
    install_transport(monkeypatch, handler)
    outcome, _ = run_tool(live_keyed(settings), "trip_plan", {
        "origin": "上海站", "destination": "外滩", "city": "上海",
    })
    result = ok(outcome)
    assert result.source == "real" and result.degraded is True
    assert result.detail == "amap_unavailable"
    assert result.data is None or not result.data.items


# ------------------------------------------------------------------ schema/domain guard

def test_trip_plan_origin_is_optional_schema_for_contest_and_required_only_by_live_runtime():
    fields = TripPlan.model_fields
    assert fields["origin"].is_required() is False
    assert set(fields) == {"destination", "city", "origin", "stops", "days"}


def test_fuel_charging_dining_query_models_remain_strict():
    assert set(FuelQuery.model_fields) == {"city", "near", "sort_by", "limit"}
    assert set(EnergyQuery.model_fields) == {
        "city", "near", "connector", "min_available", "sort_by", "limit"}
    assert set(DiningQuery.model_fields) == {
        "keywords", "cuisine", "city", "max_price", "min_rating", "sort_by", "limit"}
