import asyncio
import io
import json
import sys

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from drivemind.api import create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import BusinessData, Domain, Plan, ToolResult, Wire
from drivemind.core.registry import Tool
from drivemind.evaluate import run
from drivemind.services import extension_domains

COORDINATE = {"longitude": 121.47, "latitude": 31.23}
LIST = {"items": [
    {"kind": "dining", "id": "a", "label": "甲餐厅", "source": "mock", "provider": "fixture",
     "location": {**COORDINATE, "crs": "gcj02"}, "attributes": {"price_cny": 59, "rating": 4.7}},
    {"kind": "dining", "id": "b", "label": "乙餐厅", "source": "mock", "provider": "fixture",
     "location": {**COORDINATE, "crs": "gcj02"}, "attributes": {"price_cny": 39, "rating": 4.3}},
]}
COMMON = {"id": "stable-id", "label": "示例", "source": "mock", "provider": "fixture"}


class FixturePlanner:
    provider = "mock"
    model = "interface-fixture"

    async def plan(self, messages, attempt):
        payload = json.loads(messages[-1]["content"])
        ui = payload["ui"]
        if ui is None:
            tool = "fixture_list"
        else:
            assert ui["target"]["item"]["id"] == "b"
            tool = "fixture_details"
        return Plan.model_validate({"steps": [{"id": "s1", "tool": tool, "arguments": {}}]})


@pytest.fixture
def runtime_factory(monkeypatch, tmp_path):
    async def list_items(context, parameters):
        return ToolResult(source="mock", title="餐厅", text="两条结果", data=LIST)

    async def details(context, parameters):
        assert context.ui_target.item.id == "b"
        return ToolResult(source="mock", title=context.ui_target.label, text="已查看详情")

    def register(registry, settings):
        registry.register(Tool("fixture_list", Domain.DINING, "Fixture list", Wire, list_items))
        registry.register(Tool("fixture_details", Domain.DINING, "Fixture details", Wire, details))

    monkeypatch.setattr(extension_domains, "register_tools", register)

    def factory(catalog="all10"):
        return create_runtime(Settings(catalog=catalog, ledger_path=tmp_path / "ledger.jsonl"),
                              planner=FixturePlanner())
    return factory


@pytest.mark.parametrize("item", [
    {**COMMON, "kind": "poi", "location": {**COORDINATE, "crs": "wgs84"}},
    {**COMMON, "kind": "route", "geometry": {"crs": "gcj02", "points": [
        COORDINATE, {"longitude": 121.5, "latitude": 31.24},
    ]}, "distance_m": 2000, "duration_s": 500},
    {**COMMON, "kind": "seat", "row": "E", "number": 3, "available": True},
    {**COMMON, "kind": "item", "attributes": {"rating": 4.5, "bookable": False}},
])
def test_validate_typed_business_payload(item):
    data = BusinessData.model_validate({"items": [item]})
    assert data.items[0].id == item["id"]
    assert data.items[0].source == "mock"


@pytest.mark.parametrize("items", [
    [LIST["items"][0], LIST["items"][0]],
    [{**COMMON, "kind": "poi", "location": {"longitude": 181, "latitude": 31, "crs": "wgs84"}}],
    [{**COMMON, "kind": "seat", "row": "E", "number": "3", "available": True}],
    [{**COMMON, "kind": "item", "attributes": {"rating": float("nan")}}],
    [{**COMMON, "kind": "route", "geometry": {"crs": "wgs84", "points": [COORDINATE]},
      "distance_m": 2000, "duration_s": 500}],
])
def test_reject_invalid_business_payload(items):
    with pytest.raises(ValidationError):
        BusinessData.model_validate({"items": items})


def test_assembly_hook_serves_product_and_resolves_ui_locally(runtime_factory):
    assert runtime_factory("base3").registry.get("fixture_list") is None
    runtime = runtime_factory()
    with TestClient(create_app(runtime)) as client:
        listed = client.post("/api/v3/turn", json={"query": "查询餐厅"}).json()
        assert listed["actual_calls"][0]["result"]["data"] == LIST | {"items": [
            item | {"address": None} for item in LIST["items"]
        ]}
        session_id = listed["session_id"]
        ui = {"view_id": listed["view"]["view_id"], "revision": listed["view"]["revision"],
              "visible_ids": ["s1.b", "s1.a"], "selected_id": "s1.a"}

        def turn(query, snapshot=ui):
            return client.post("/api/v3/turn", json={"session_id": session_id, "query": query, "ui": snapshot}).json()

        for query, target in [("第一个", "b"), ("最便宜的", "b"), ("这个", "a"), ("评分最高", "a")]:
            result = turn(query)
            assert result["path"] == "ui" and result["usage"]["model_attempts"] == 0
            assert result["ui_target"]["item"]["id"] == target
            assert result["view"]["view_id"] == ui["view_id"]

        wrong = turn("这个", ui | {"selected_id": "s1.unknown"})
        assert wrong["error"] == "ui_context_invalid"
        missing = turn("第三个")
        assert missing["error"] == "ui_reference_ambiguous"

        action = turn("查看第一个详情")
        assert action["path"] == "slow"
        assert action["actual_calls"][0]["tool"] == "fixture_details"
        assert action["ui_target"]["item"]["id"] == "b"

        assert turn("这个")["error"] == "ui_context_invalid"
        fast = turn("把空调温度调到24度")
        assert fast["path"] == "fast" and fast["usage"]["model_attempts"] == 0
        assert fast["vehicle"]["temperature_c"] == 24


def test_eval_cli_replays_order_attribute_and_selection(runtime_factory, monkeypatch, capsys):
    latest = {"view": "latest", "visible_ids": ["s1.b", "s1.a"], "selected_id": "s1.a"}
    lines = [{"query": "查询餐厅"},
             {"query": "第二个", "ui": latest},
             {"query": "价格最低", "ui": latest},
             {"query": "这个", "ui": latest, "input_source": "transcript"}]
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n".join(map(json.dumps, lines))))
    assert asyncio.run(run(runtime_factory())) == 0
    rows = [json.loads(row) for row in capsys.readouterr().out.splitlines()]
    assert [row["ui_target"]["item"]["id"] for row in rows[1:]] == ["a", "b", "a"]
    assert all(row["usage"]["llm_calls"] == 0 for row in rows[1:])
