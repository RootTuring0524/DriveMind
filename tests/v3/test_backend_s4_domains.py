"""S4 backend tests: live dining POI and fuel-station business with safe degradation.

Provider traffic is replaced by an ``httpx.MockTransport`` local substitute, so
these tests never reach the real network. Live results are asserted against the
substitute response; development/contest results are asserted against the
self-authored fixtures. Prices/ratings/distances that the provider did not
return must stay unknown.
"""

import asyncio
import json
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Domain, Fault, Mode, Plan
from drivemind.core.state import Session
from drivemind.services.amap import Amap
from drivemind.services.dining import DiningDetail, DiningQuery
from drivemind.services.energy import FuelDetail, FuelQuery

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "drivemind" / "services" / "data"
FAKE_KEY = "fake-amap-web-key-not-real-s4-0001"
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


def amap_place_response(*pois):
    return httpx.Response(200, json={"status": "1", "pois": list(pois)})


def poi(poi_id="B0FFG0001", name="示例餐厅", location="121.4560,31.2310", address="示例路1号",
        rating=None, cost=None, distance=None, typecode="050100"):
    biz_ext = {}
    if rating is not None:
        biz_ext["rating"] = rating
    if cost is not None:
        biz_ext["cost"] = cost
    return {"id": poi_id, "name": name, "address": address, "location": location,
            "typecode": typecode, "biz_ext": biz_ext, "distance": distance if distance is not None else []}


def run_tool(runtime, name, arguments, fault=None):
    async def go():
        plan = Plan.model_validate({"steps": [{"id": "s1", "tool": name, "arguments": arguments}]})
        session = Session()
        outcomes = await runtime.executor.execute(plan, session, uuid4(), "driver", fault)
        return outcomes[0], session

    return asyncio.run(go())


def plan_tools(settings, steps, *, mode=None, fault=None):
    runtime = create_runtime(replace(settings, mode=mode) if mode is not None else settings)
    plan = Plan.model_validate({"steps": steps})
    session = Session()

    async def go():
        return await runtime.executor.execute(plan, session, uuid4(), "driver", fault)

    return asyncio.run(go()), session


def items_of(outcome):
    assert outcome.status == "succeeded", outcome.code
    assert outcome.result is not None and outcome.result.data is not None
    return list(outcome.result.data.items)


# ------------------------------------------------------------------ registration

def test_fuel_tools_register_in_energy_domain_only_for_all10(settings):
    runtime = create_runtime(settings)
    expected = {"energy_fuel_search": FuelQuery, "energy_fuel_detail": FuelDetail}
    for name, parameters in expected.items():
        tool = runtime.registry.get(name)
        assert tool is not None and tool.domain == Domain.ENERGY
        assert tool.parameters is parameters and callable(tool.run) and tool.description
    base = create_runtime(replace(settings, catalog="base3"))
    for name in expected:
        assert base.registry.get(name) is None
    # A4 base3 control group keeps its original tool set (no dining/energy tools).
    for name in ("dining_search", "dining_detail", "energy_charging", "energy_fuel_search"):
        assert base.registry.get(name) is None


def test_s4_domain_parameter_models_lock_the_router_contract():
    assert set(FuelQuery.model_fields) == {"city", "near", "sort_by", "limit"}
    assert FuelQuery.model_fields["sort_by"].annotation is not None
    assert set(FuelDetail.model_fields) == {"station_id"}
    assert set(DiningQuery.model_fields) == {
        "keywords", "cuisine", "city", "max_price", "min_rating", "sort_by", "limit"}
    assert set(DiningDetail.model_fields) == {"restaurant_id"}


# ------------------------------------------------------------------ dev / contest

def test_dev_and_contest_dining_and_fuel_use_mock_data_without_network(settings, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("development/contest business must not open HTTP clients")

    monkeypatch.setattr(httpx, "AsyncClient", no_network)
    for mode in (Mode.DEV, Mode.CONTEST):
        outcomes, _ = plan_tools(settings, [
            {"id": "d", "tool": "dining_search", "arguments": {"city": "上海", "limit": 2}},
            {"id": "f", "tool": "energy_fuel_search", "arguments": {"city": "上海", "limit": 2}},
        ], mode=mode)
        assert [outcome.status for outcome in outcomes] == ["succeeded", "succeeded"]
        assert outcomes[0].result.source == "mock" and outcomes[1].result.source == "mock"
        dining_items = items_of(outcomes[0])
        fuel_items = items_of(outcomes[1])
        assert all(item.provider == "fixture-dining" for item in dining_items)
        assert all(item.provider == "fixture-fuel" for item in fuel_items)
        assert all(item.attributes.get("category") == "fuel" for item in fuel_items)


def test_mock_fuel_search_filters_sorts_and_limits(settings):
    outcome, _ = run_tool(create_runtime(settings), "energy_fuel_search",
                          {"city": "上海", "sort_by": "price", "limit": 3})
    items = items_of(outcome)
    assert [item.label for item in items][0] == "滨江大道加油站"  # cheapest in fixture
    prices = [item.attributes["price_cny"] for item in items]
    assert prices == sorted(prices)
    assert all(item.attributes["category"] == "fuel" for item in items)
    assert all(type(item.attributes["price_cny"]) in (int, float) for item in items)
    near, _ = run_tool(create_runtime(settings), "energy_fuel_search", {"near": "云杉", "limit": 5})
    assert [item.label for item in items_of(near)] == ["云杉路综合能源站"]


def test_mock_dining_search_still_matches_fixture_contract(settings):
    outcome, _ = run_tool(create_runtime(settings), "dining_search", {"city": "上海", "limit": 4})
    items = items_of(outcome)
    assert outcome.result.source == "mock"
    assert len(items) == 4
    assert all(item.kind == "dining" and item.provider == "fixture-dining" for item in items)
    ids = [item.id for item in items]
    assert len(ids) == len(set(ids))


def test_mock_fuel_detail_and_dining_detail_resolve_local_ids(settings):
    runtime = create_runtime(settings)
    fuel, _ = run_tool(runtime, "energy_fuel_detail", {"station_id": "fuel-sh-01"})
    assert fuel.status == "succeeded" and fuel.result.source == "mock"
    assert "云杉路综合能源站" in fuel.result.text and "92号" in fuel.result.text
    dining, _ = run_tool(runtime, "dining_detail", {"restaurant_id": "dining-sh-001"})
    assert dining.status == "succeeded" and "自造模拟数据" in dining.result.text
    missing, _ = run_tool(runtime, "energy_fuel_detail", {"station_id": "fuel-missing"})
    assert missing.status == "failed" and missing.code == "station_not_found"


# ------------------------------------------------------------------ live dining

LIVE_POIS = (
    poi("B0FFG0001", "示例本帮菜馆", rating="4.7", cost="88", distance="620"),
    poi("B0FFG0002", "示例面馆", rating="4.3", cost="32", distance="1200"),
    poi("B0FFG0003", "未返回评分的餐厅", location="121.4700,31.2400"),
)


def test_live_dining_uses_real_amap_fields_and_keeps_unknowns_unknown(settings, monkeypatch):
    transport = install_transport(monkeypatch, lambda request: amap_place_response(*LIVE_POIS))
    outcome, _ = run_tool(create_runtime(live_keyed(settings)), "dining_search",
                          {"city": "上海", "keywords": "本帮", "limit": 5})
    items = items_of(outcome)
    assert outcome.result.source == "real" and outcome.result.degraded is False
    assert [item.id for item in items] == ["amap-b0ffg0001", "amap-b0ffg0002", "amap-b0ffg0003"]
    assert all(item.provider == "amap" and item.source == "real" for item in items)
    first = items[0].attributes
    assert first["rating"] == 4.7 and first["price_cny"] == 88.0 and first["distance_m"] == 620
    third = items[2].attributes
    assert "rating" not in third and "price_cny" not in third and "distance_m" not in third
    assert "未由高德返回的字段按未知处理" in outcome.result.text
    request = transport.requests[0]
    assert request.url.path == "/v3/place/text"
    assert "餐厅 本帮" in request.url.params["keywords"]
    assert request.url.params["city"] == "上海"
    assert request.url.params["key"] == FAKE_KEY


def test_live_dining_applies_filters_only_when_values_are_known(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: amap_place_response(*LIVE_POIS))
    runtime = create_runtime(live_keyed(settings))
    cheap, _ = run_tool(runtime, "dining_search", {"city": "上海", "max_price": 50})
    items = items_of(cheap)
    assert [item.id for item in items] == ["amap-b0ffg0002", "amap-b0ffg0003"]
    assert "未返回部分餐厅的人均消费" in cheap.result.text
    rated, _ = run_tool(runtime, "dining_search", {"city": "上海", "min_rating": 4.5})
    assert [item.id for item in items_of(rated)] == ["amap-b0ffg0001", "amap-b0ffg0003"]
    assert "未返回部分餐厅的评分" in rated.result.text


def test_live_dining_sorting_missing_numeric_values_last(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: amap_place_response(*LIVE_POIS))
    runtime = create_runtime(live_keyed(settings))
    outcome, _ = run_tool(runtime, "dining_search", {"city": "上海", "sort_by": "distance"})
    distances = [item.attributes.get("distance_m") for item in items_of(outcome)]
    known = [value for value in distances if isinstance(value, (int, float))]
    assert known == sorted(known)
    assert distances[-1] is None


def test_live_dining_empty_result_is_real_not_mock(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: amap_place_response())
    outcome, _ = run_tool(create_runtime(live_keyed(settings)), "dining_search",
                          {"city": "上海"})
    assert outcome.status == "succeeded"
    assert outcome.result.source == "real" and outcome.result.degraded is False
    assert outcome.result.data is not None and outcome.result.data.items == ()


def test_live_dining_provider_failure_degrades_to_labelled_mock(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: httpx.Response(500, json={"status": "0"}))
    outcome, _ = run_tool(create_runtime(live_keyed(settings)), "dining_search", {"city": "上海"})
    assert outcome.status == "succeeded"
    assert outcome.result.source == "mock" and outcome.result.degraded is True
    assert outcome.result.detail == "amap_unavailable"
    assert all(item.source == "mock" for item in items_of(outcome))


def test_live_dining_without_key_degrades_with_explicit_reason(settings):
    outcome, _ = run_tool(create_runtime(replace(settings, mode=Mode.LIVE)), "dining_search",
                          {"city": "上海"})
    assert outcome.result.source == "mock" and outcome.result.degraded is True
    assert outcome.result.detail == "amap_not_configured"


def test_live_dining_detail_requires_verified_interface_target(settings):
    outcome, _ = run_tool(create_runtime(live_keyed(settings)), "dining_detail",
                          {"restaurant_id": "dining-sh-001"})
    assert outcome.status == "failed" and outcome.code == "ui_target_missing"


# ------------------------------------------------------------------ live fuel

FUEL_POIS = (
    poi("B0FFG1001", "示例能源站", location="121.4710,31.2390", rating="4.4", cost="300", distance="900",
        typecode="010100"),
    poi("B0FFG1002", "示例加油广场", location="121.4800,31.2300", typecode="010100"),
)


def test_live_fuel_uses_real_amap_fields_and_never_invents_fuel_prices(settings, monkeypatch):
    transport = install_transport(monkeypatch, lambda request: amap_place_response(*FUEL_POIS))
    outcome, _ = run_tool(create_runtime(live_keyed(settings)), "energy_fuel_search",
                          {"city": "上海", "limit": 5})
    items = items_of(outcome)
    assert outcome.result.source == "real" and outcome.result.degraded is False
    assert len(items) == 2 and all(item.provider == "amap" and item.source == "real" for item in items)
    for item in items:
        assert item.attributes["category"] == "fuel"
        assert "price_cny" not in item.attributes
        assert "fast_chargers" not in item.attributes and "available_chargers" not in item.attributes
    assert items[0].attributes["distance_m"] == 900
    assert items[0].attributes["rating"] == 4.4
    assert "高德未返回实时油价与枪位状态" in outcome.result.text
    request = transport.requests[0]
    assert "加油站" in request.url.params["keywords"]
    assert request.url.params["city"] == "上海"


def test_live_fuel_failure_and_no_key_degrade_explicitly(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: httpx.Response(503))
    failed, _ = run_tool(create_runtime(live_keyed(settings)), "energy_fuel_search", {"city": "上海"})
    assert failed.result.source == "mock" and failed.result.detail == "amap_unavailable"
    unconfigured, _ = run_tool(create_runtime(replace(settings, mode=Mode.LIVE)),
                               "energy_fuel_search", {"city": "上海"})
    assert unconfigured.result.source == "mock" and unconfigured.result.detail == "amap_not_configured"


def test_live_fuel_empty_result_is_real(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: amap_place_response())
    outcome, _ = run_tool(create_runtime(live_keyed(settings)), "energy_fuel_search", {"city": "上海"})
    assert outcome.result.source == "real" and outcome.result.data.items == ()


def test_live_fuel_detail_requires_fuel_target(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: amap_place_response(*FUEL_POIS))
    outcome, _ = run_tool(create_runtime(live_keyed(settings)), "energy_fuel_detail", {})
    assert outcome.status == "failed" and outcome.code == "ui_target_missing"


def test_ui_target_validation_fuel_detail_rejects_charging_target(settings):
    from drivemind.contracts import PlaceItem, Plan as PlanModel, ViewEntry

    charging = PlaceItem(
        kind="poi", id="energy-sh-01", label="充电站", source="mock", provider="fixture-energy",
        location={"longitude": 121.4, "latitude": 31.2, "crs": "gcj02"},
        attributes={"domain": "energy", "price_cny": 1.6},
    )
    entry = ViewEntry(id="s1.energy-sh-01", label="充电站", source="mock", item=charging)
    runtime = create_runtime(settings)
    plan = PlanModel.model_validate({"steps": [
        {"id": "s1", "tool": "energy_fuel_detail", "arguments": {}}]})

    async def go():
        return await runtime.executor.execute(plan, Session(), uuid4(), "driver", None, ui_target=entry)

    outcomes = asyncio.run(go())
    assert outcomes[0].status == "failed" and outcomes[0].code == "ui_target_invalid"


# ------------------------------------------------------------------ contracts

def test_s4_tools_never_mutate_vehicle_and_repeat_deterministically(settings):
    steps = [
        {"id": "d", "tool": "dining_search", "arguments": {"city": "上海", "limit": 3}},
        {"id": "f", "tool": "energy_fuel_search", "arguments": {"city": "北京", "limit": 3}},
    ]
    first, session = plan_tools(settings, steps)
    second, _ = plan_tools(settings, steps)
    assert session.vehicle.revision == 0 and not session.operations
    assert [item.result.model_dump(mode="json") for item in first] == [
        item.result.model_dump(mode="json") for item in second]


def test_failure_isolation_between_dining_and_fuel(settings):
    outcomes, _ = plan_tools(settings, [
        {"id": "d", "tool": "dining_search", "arguments": {"city": "上海"}},
        {"id": "f", "tool": "energy_fuel_search", "arguments": {"city": "上海"}},
    ], fault=Fault(kind="tool_failure", tool="dining_search"))
    assert [outcome.status for outcome in outcomes] == ["failed", "succeeded"]
    assert outcomes[0].injected is True


def test_fuel_fixture_integrity_and_city_coverage():
    rows = json.loads((DATA / "fuel.json").read_text(encoding="utf-8"))["items"]
    assert len(rows) >= 12
    assert len({row["id"] for row in rows}) == len(rows)
    cities = json.loads((DATA / "cities.json").read_text(encoding="utf-8"))
    seen = set()
    for row in rows:
        assert row["label"] and row["address"]
        assert -180 <= row["longitude"] <= 180 and -90 <= row["latitude"] <= 90
        assert type(row["distance_m"]) is int and row["distance_m"] >= 0
        assert type(row["price_cny"]) in (int, float) and row["price_cny"] > 0
        assert isinstance(row["fuel_types"], list) and row["fuel_types"]
        assert all(fuel in {"92号汽油", "95号汽油", "98号汽油", "0号柴油"} for fuel in row["fuel_types"])
        assert row["city"] in cities
        seen.add(row["city"])
    assert len(seen) >= 4


def test_dining_live_never_claims_unreturned_availability(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: amap_place_response(*LIVE_POIS))
    outcome, _ = run_tool(create_runtime(live_keyed(settings)), "dining_search", {"city": "上海"})
    assert "营业" not in outcome.result.text  # provider did not return opening hours
    for item in items_of(outcome):
        assert "open_hours" not in item.attributes
        assert "available" not in json.dumps(item.attributes)
