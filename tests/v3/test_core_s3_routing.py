import asyncio
import json
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Domain, Fault, Mode, Plan, ToolResult, TurnRequest, ViewReference, Wire
from drivemind.core.registry import Tool
from drivemind.services import extension_domains
from drivemind.services.model import MockPlanner


@pytest.fixture
def settings(tmp_path):
    return Settings(ledger_path=tmp_path / "s3-ledger.jsonl", catalog="all10")


@pytest.fixture
def extension_tools(monkeypatch):
    """Supply only the extension tools required by the test during assembly."""
    tools = []

    def register(registry, settings):
        for tool in tools:
            registry.register(tool)

    monkeypatch.setattr(extension_domains, "register_tools", register)
    return tools


async def fixture_result(context, params):
    return ToolResult(source="mock", title="测试", text="测试数据")


def test_dynamic_catalog_schema_is_lazy_and_keeps_cross_domain_order(settings, monkeypatch, extension_tools):
    extension_tools.extend((
        Tool("manual_search", Domain.MANUAL, "Manual search", Wire, fixture_result),
        Tool("cinema_search", Domain.CINEMA, "Cinema", Wire, fixture_result),
    ))
    runtime = create_runtime(settings)
    generated = []
    original = Tool.schema

    def schema(tool):
        generated.append(tool.domain)
        return original(tool)

    monkeypatch.setattr(Tool, "schema", schema)
    result = asyncio.run(runtime.turn(TurnRequest(query="广州今天会下雨吗，然后给我放一首歌")))
    assert [call.tool for call in result.actual_calls] == ["weather_lookup", "music_playback"]
    assert set(generated) == {Domain.WEATHER, Domain.MUSIC}
    generated.clear()
    asyncio.run(runtime.turn(TurnRequest(query="查杭州天气，然后看看接下来怎么办")))
    assert set(generated) == {Domain.VEHICLE, Domain.WEATHER, Domain.MUSIC, Domain.CINEMA, Domain.MANUAL}


def test_cross_domain_dependencies_negation_and_independent_steps(settings):
    async def scenario():
        runtime = create_runtime(settings)
        request = TurnRequest(query="先查杭州天气，查询成功后再播放音乐，然后把音量定在36")
        injected = Fault(kind="tool_failure", tool="weather_lookup")
        blocked = await runtime.turn(request, fault=injected)
        assert [outcome.code for outcome in blocked.outcomes] == ["tool_failure", "dependency_failed", None]
        assert [outcome.tool for outcome in blocked.actual_calls] == ["volume_set"]
        assert blocked.status == "partial" and blocked.vehicle.volume == 36
        negative = await runtime.turn(TurnRequest(query="广州今天会下雨吗，若下雨就别播放音乐，否则播放音乐"))
        assert [outcome.tool for outcome in negative.actual_calls] == ["weather_lookup"]
        assert negative.outcomes[1].code == "condition_false"
        assert not negative.vehicle.playing

    asyncio.run(scenario())


@pytest.mark.parametrize("thinking", ["disabled", "enabled"])
def test_catalog_expansion_records_each_actual_transport_attempt_and_executes_once(
    settings, monkeypatch, extension_tools, thinking,
):
    requests = []
    invoked = []

    async def run_manual(context, params):
        invoked.append(context.turn_id)
        return ToolResult(source="mock", title="手册", text="定位到说明页")

    def transport(request):
        sent = json.loads(request.content)
        assert sent["thinking"] == {"type": thinking}
        assert request.extensions["timeout"]["read"] == 1.25
        requests.append(sent["messages"])
        tools = {tool["name"] for tool in json.loads(sent["messages"][-1]["content"])["tools"]}
        assert "weather_lookup" in tools
        assert ("manual_search" in tools) == (len(requests) == 2)
        return httpx.Response(200, json={
            "choices": [{"message": {"content": '{"steps":[{"id":"m","tool":"manual_search","arguments":{}}]}'}}],
            "usage": {"prompt_tokens": 100 * len(requests), "completion_tokens": 20, "prompt_cache_hit_tokens": 30},
        })

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(transport), **kw))
    extension_tools.append(Tool("manual_search", Domain.MANUAL, "Manual search", Wire, run_manual))
    runtime = create_runtime(replace(settings, mode=Mode.CONTEST, deepseek_model="fixture",
                                      timeout_s=1.25, deepseek_thinking=thinking == "enabled",
                                      deepseek_key=SecretStr("local-transport-placeholder")))
    result = asyncio.run(runtime.turn(TurnRequest(query="下雨时该怎么处理玻璃起雾")))
    assert invoked == [result.turn_id]
    assert result.usage.model_dump() == {"input_tokens": 300, "output_tokens": 40, "llm_calls": 2, "model_attempts": 2}
    evidence = json.loads(settings.ledger_path.read_text(encoding="utf-8"))["model_attempts"]
    assert [entry["status"] for entry in evidence] == ["catalog_expansion", "succeeded"]
    assert [entry["messages"] for entry in evidence] == requests
    assert [entry["thinking"] for entry in evidence] == [{"type": thinking}] * 2
    assert [entry["usage"]["prompt_cache_hit_tokens"] for entry in evidence] == [30, 30]


def test_reported_usage_survives_provider_error_and_invalid_numeric_plan(settings, monkeypatch):
    attempted = 0

    def transport(request):
        nonlocal attempted
        attempted += 1
        if attempted == 1:
            return httpx.Response(500, json={"usage": {"prompt_tokens": 11}})
        return httpx.Response(200, json={
            "choices": [{"message": {"content": '{"steps":[{"id":"x","tool":"volume_set","arguments":{"value":1e999}}]}'}}],
            "usage": {"prompt_tokens": 22, "completion_tokens": 6},
        })

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(transport), **kw))
    runtime = create_runtime(replace(settings, mode=Mode.CONTEST, deepseek_model="fixture",
                                      deepseek_key=SecretStr("local-transport-placeholder")))

    async def scenario():
        one = await runtime.turn(TurnRequest(query="想看看天气"))
        two = await runtime.turn(TurnRequest(query="请问音量能调整吗"))
        assert one.error == "model_error" and one.usage.input_tokens == 11
        assert one.usage.output_tokens is None
        assert two.error == "invalid_model_plan" and two.usage.input_tokens == 22
        assert not two.actual_calls and two.vehicle.revision == 0

    asyncio.run(scenario())


def test_verified_view_target_filters_schema_and_is_passed_to_business_tool(settings, extension_tools):
    context_targets = []

    class Planner(MockPlanner):
        async def plan(self, messages, attempt):
            payload = json.loads(messages[-1]["content"])
            if payload["ui"] is None:
                tool = "parking_search"
            else:
                assert {tool["domain"] for tool in payload["tools"]} == {"parking"}
                assert payload["ui"]["target"]["item"]["id"] == "other"
                tool = "parking_details"
            return Plan.model_validate({"steps": [{"id": "p", "tool": tool, "arguments": {}}]})

    async def search(context, params):
        return ToolResult(source="mock", title="停车", text="查询结果", data={"items": [
            {"kind": "item", "id": "nearest", "label": "甲", "source": "mock", "provider": "fixture",
             "attributes": {"distance_m": 20}},
            {"kind": "item", "id": "other", "label": "乙", "source": "mock", "provider": "fixture",
             "attributes": {"distance_m": 40}},
        ]})

    async def detail(context, params):
        context_targets.append(context.ui_target.id)
        return ToolResult(source="cache", title="停车", text="打开了地点详情", degraded=True)

    extension_tools.extend((
        Tool("parking_search", Domain.PARKING, "Parking", Wire, search),
        Tool("parking_details", Domain.PARKING, "Details", Wire, detail),
    ))
    runtime = create_runtime(settings, planner=Planner())

    async def scenario():
        listed = await runtime.turn(TurnRequest(query="附近的停车位"))
        view = ViewReference(view_id=listed.view.view_id, revision=listed.view.revision,
                             visible_ids=("p.other", "p.nearest"), selected_id="p.nearest")
        item = await runtime.turn(TurnRequest(query="最近的那家", session_id=listed.session_id, ui=view))
        assert item.ui_target.id == "p.nearest" and item.path == "ui"
        selected = await runtime.turn(TurnRequest(query="就这个", session_id=listed.session_id, ui=view))
        assert selected.ui_target.id == "p.nearest" and selected.path == "ui" and not selected.actual_calls
        second = await runtime.turn(TurnRequest(query="打开第一个的详细信息", session_id=listed.session_id, ui=view))
        assert context_targets == ["p.other"]
        assert "缓存数据" in second.reply and "缓存结果" in second.speech
        wrong = await runtime.turn(TurnRequest(query="就它", session_id=uuid4(), ui=view))
        assert wrong.error == "ui_context_invalid" and wrong.usage.model_attempts == 0

    asyncio.run(scenario())
