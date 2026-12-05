import asyncio
import json
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from drivemind.api import create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Domain, Fault, Mode, Plan, ToolResult, TurnRequest, Wire
from drivemind.core.registry import Tool, ToolFailure


@pytest.fixture
def settings(tmp_path):
    return Settings(ledger_path=tmp_path / "ledger.jsonl")


def rows(settings):
    return [json.loads(line) for line in settings.ledger_path.read_text(encoding="utf-8").splitlines()]


def test_http_turns_update_shared_state_and_log_steps(settings):
    with TestClient(create_app(create_runtime(settings))) as client:
        first = client.post("/api/v3/turn", json={"query": "将主驾温度调到24度"}).json()
        assert first["path"] == "fast"
        assert first["usage"] == {"input_tokens": 0, "output_tokens": 0, "llm_calls": 0, "model_attempts": 0}
        session = first["session_id"]
        second = client.post("/api/v3/turn", json={"session_id": session, "query": "再高两度"}).json()
        assert second["vehicle"]["temperature_c"] == 26
        assert second["operations"][0]["before"]["temperature_c"] == 24
        third = client.post("/api/v3/turn", json={
            "session_id": session, "query": "查杭州天气，然后播放音乐", "speaker": "passenger",
        }).json()
        assert third["path"] == "slow"
        assert [item["tool"] for item in third["actual_calls"]] == ["weather_lookup", "music_playback"]
        assert third["vehicle"]["playing"]
        assert third["operations"][0]["speaker"] == "passenger"
        assert third["usage"]["llm_calls"] == 0
        assert third["usage"]["input_tokens"] is None
    first_log, second_log, third_log = rows(settings)
    assert first_log["model_attempts"] == []
    assert second_log["turn_id"] == second["turn_id"]
    assert "再高两度" in third_log["model_attempts"][0]["messages"][-1]["content"]
    assert third_log["actual_calls"] == third["actual_calls"]


@pytest.mark.parametrize(
    "city, climate, playing, outcomes",
    [("上海", "dry", False, ["succeeded", "succeeded", "skipped"]),
     ("北京", "comfort", True, ["succeeded", "skipped", "succeeded"])],
)
def test_weather_branches(settings, city, climate, playing, outcomes):
    request = TurnRequest(query=f"查{city}天气，如果下雨就开启除湿，否则播放音乐")
    result = asyncio.run(create_runtime(settings).turn(request))
    assert [item.status for item in result.outcomes] == outcomes
    assert result.vehicle.climate == climate
    assert result.vehicle.playing == playing
    assert result.status == "success"


def test_weather_failure_skips_dependents_and_keeps_independent_step(settings):
    request = TurnRequest(query="查上海天气，如果下雨就开启除湿，无论如何把音量调到40")
    result = asyncio.run(create_runtime(settings).turn(request, fault=Fault(kind="tool_failure", tool="weather_lookup")))
    assert result.status == "partial"
    assert result.outcomes[0].injected
    assert not result.outcomes[0].invoked
    assert result.outcomes[1].code == "condition_unknown"
    assert [item.tool for item in result.actual_calls] == ["volume_set"]
    assert result.vehicle.volume == 40
    assert result.vehicle.climate == "comfort"
    assert rows(settings)[0]["fault"]["kind"] == "tool_failure"


@pytest.mark.parametrize("fault", ["model_timeout", "model_error"])
def test_injected_model_fault_is_recorded_without_external_calls(settings, fault):
    request = TurnRequest(query="查上海天气，然后播放音乐")
    result = asyncio.run(create_runtime(settings).turn(request, fault=Fault(kind=fault)))
    assert result.error == fault
    assert result.status == "failed"
    assert result.usage.llm_calls == 0
    assert result.usage.input_tokens is None
    attempt = rows(settings)[0]["model_attempts"][0]
    assert attempt["injected"] is True and attempt["outbound"] is False
    assert attempt["status"] == fault


@pytest.mark.parametrize("query", [
    "别把空调调到26度", "他说把空调调到26度", "晚上八点把空调调到26度",
    "查上海天气，如果下雨就播放音乐，开启除湿",
])
def test_local_paths_clarify_unsafe_or_ambiguous_commands(settings, query):
    result = asyncio.run(create_runtime(settings).turn(TurnRequest(query=query)))
    assert not result.actual_calls
    assert result.vehicle.revision == 0


def test_live_fallback_labels_weather_and_does_not_evaluate_mock_condition(settings):
    class UnavailableModel:
        provider = "deepseek"
        model = "configured-model"

        async def plan(self, messages, attempt):
            return Plan.model_validate({"steps": [
                {"id": "w", "tool": "weather_lookup", "arguments": {"city": "上海"}},
                {"id": "t", "tool": "climate_mode", "arguments": {"mode": "dry"},
                 "condition": {"step_id": "w", "is_weather": "rain"}},
            ]})

    result = asyncio.run(create_runtime(replace(settings, mode=Mode.LIVE), planner=UnavailableModel()).turn(
        TurnRequest(query="查看上海天气，雨天除湿")
    ))
    assert result.outcomes[0].result.source == "mock"
    assert result.outcomes[0].result.detail == "amap_not_configured"
    assert result.outcomes[1].code == "condition_unknown"
    assert result.vehicle.climate == "comfort"


def test_live_missing_model_degrades_single_command(settings):
    result = asyncio.run(create_runtime(replace(settings, mode=Mode.LIVE)).turn(TurnRequest(query="查上海天气")))
    assert result.path == "fallback"
    assert result.status == "partial"
    assert result.error == "model_not_configured"
    assert result.outcomes[0].result.degraded
    assert result.usage.llm_calls == 0


def test_deepseek_wire_and_usage_with_local_transport(settings, monkeypatch):
    secret = "sk-local-testing-key-123"
    sent = []

    def transport(request):
        assert request.url.host == "api.deepseek.com"
        assert request.headers["Authorization"] == f"Bearer {secret}"
        message = json.loads(request.content)
        assert secret not in json.dumps(message)
        assert message["model"] == "configured-model"
        sent.append(message)
        body = {"steps": [{"id": "w", "tool": "weather_lookup", "arguments": {"city": "上海"}}]}
        return httpx.Response(200, json={
            "choices": [{"message": {"content": json.dumps(body)}}],
            "usage": {"prompt_tokens": 140, "completion_tokens": 35, "prompt_cache_hit_tokens": 30},
        })

    async_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **params: async_client(transport=httpx.MockTransport(transport), **params))
    runtime = create_runtime(replace(settings, mode=Mode.CONTEST, deepseek_key=SecretStr(secret),
                              deepseek_model="configured-model", amap_web_key=SecretStr("unused-amap-key")))
    result = asyncio.run(runtime.turn(TurnRequest(query=f"查上海天气 {secret} redacted@example.org")))
    assert result.actual_calls[0].result.source == "mock"
    assert result.usage.input_tokens == 140 and result.usage.output_tokens == 35 and result.usage.llm_calls == 1
    evidence = rows(settings)[0]["model_attempts"][0]
    assert evidence["messages"] == sent[0]["messages"]
    assert evidence["usage"]["prompt_cache_hit_tokens"] == 30
    ledger = settings.ledger_path.read_text(encoding="utf-8")
    assert secret not in ledger and "redacted@example.org" not in ledger


@pytest.mark.parametrize("response_usage", [None, {"prompt_tokens": True, "completion_tokens": 20}])
def test_missing_or_malformed_input_usage_stays_unknown(settings, monkeypatch, response_usage):
    def transport(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"steps":[]}'}}], "usage": response_usage})

    async_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **params: async_client(transport=httpx.MockTransport(transport), **params))
    runtime = create_runtime(replace(settings, mode=Mode.CONTEST, deepseek_key=SecretStr("fake-deepseek-key"),
                              deepseek_model="configured-model"))
    result = asyncio.run(runtime.turn(TurnRequest(query="查上海天气")))
    assert result.usage.llm_calls == 1 and result.usage.input_tokens is None


def test_amap_protocol_and_fallback_are_distinguished(settings, monkeypatch):
    requests = []

    def transport(request):
        requests.append(request.url.path)
        if request.url.path == "/v3/geocode/geo":
            return httpx.Response(200, json={"status": "1", "geocodes": [
                {"city": "上海市", "level": "市", "adcode": "310000"},
            ]})
        assert request.url.params["city"] == "310000"
        return httpx.Response(200, json={"status": "1", "lives": [
            {"city": "上海市", "weather": "小雨", "temperature": "16"},
        ]})

    async_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **params: async_client(transport=httpx.MockTransport(transport), **params))
    runtime = create_runtime(replace(settings, mode=Mode.LIVE, amap_web_key=SecretStr("fake-amap-key")))
    result = asyncio.run(runtime.turn(TurnRequest(query="查上海天气")))
    assert result.outcomes[0].result.source == "real"
    assert result.outcomes[0].result.text == "小雨，16°C"
    assert requests == ["/v3/geocode/geo", "/v3/weather/weatherInfo"]


def test_extension_registry_and_transactional_failure(settings):
    async def fail(context, parameters):
        context.update_vehicle(volume=90)
        raise ToolFailure("tool_failure")

    async def manual(context, parameters):
        return ToolResult(source="mock", title="手册", text="模拟手册条目")

    runtime = create_runtime(replace(settings, catalog="all10"))
    # S3 DSH extension domains register the real ``manual_search`` through the
    # public hook, so this baseline probe uses a distinct fixture tool name to
    # keep validating registration and failure isolation without a duplicate.
    runtime.registry.register(Tool("fixture_manual_search", Domain.MANUAL, "Search manual", Wire, manual))
    runtime.registry.register(Tool("faulty_write", Domain.VEHICLE, "Faulty test write", Wire, fail))
    assert len(runtime.registry.domains) == 10
    assert runtime.registry.get("fixture_manual_search")
    assert create_runtime(settings).registry.get("fixture_manual_search") is None

    from drivemind.core.state import Session

    plan = Plan.model_validate({"steps": [
        {"id": "a", "tool": "faulty_write", "arguments": {}},
        {"id": "b", "tool": "fixture_manual_search", "arguments": {}, "requires": ["a"]},
        {"id": "c", "tool": "fixture_manual_search", "arguments": {}},
    ]})
    session = Session()
    outcomes = asyncio.run(runtime.executor.execute(plan, session, uuid4(), "driver", None))
    assert [item.status for item in outcomes] == ["failed", "skipped", "succeeded"]
    assert session.vehicle.volume == 30
    assert not session.operations


def test_contract_rejects_future_dependencies():
    with pytest.raises(ValidationError):
        Plan.model_validate({"steps": [{"id": "a", "tool": "weather_lookup", "requires": ["b"], "arguments": {}}]})


def test_concurrent_relative_turns_use_committed_vehicle_state(settings):
    async def run():
        runtime = create_runtime(settings)
        session = uuid4()
        initial = await runtime.turn(TurnRequest(session_id=session, query="把温度调到24度"))
        assert initial.vehicle.temperature_c == 24
        results = await asyncio.gather(*(
            runtime.turn(TurnRequest(session_id=session, query="再高一度")) for _ in range(2)
        ))
        assert [item.vehicle.temperature_c for item in sorted(results, key=lambda r: r.vehicle.revision)] == [25, 26]

    asyncio.run(run())


def test_ledger_failure_does_not_publish_vehicle_mutation(settings, monkeypatch):
    runtime = create_runtime(settings)

    def unavailable(record):
        raise OSError("ledger unavailable")

    monkeypatch.setattr(runtime.ledger, "append", unavailable)
    session = uuid4()
    with pytest.raises(OSError):
        asyncio.run(runtime.turn(TurnRequest(session_id=session, query="把温度调到24度")))
    assert runtime.sessions[session].vehicle.revision == 0
    assert runtime.sessions[session].vehicle.temperature_c == 22
    assert not runtime.sessions[session].recent


def test_stale_result_view_is_rejected_before_any_model_attempt(settings):
    async def run():
        runtime = create_runtime(settings)
        result = await runtime.turn(TurnRequest(query="查北京天气"))
        await runtime.turn(TurnRequest(session_id=result.session_id, query="把温度调到24度"))
        request = TurnRequest.model_validate({
            "session_id": result.session_id, "query": "这个",
            "ui": {"view_id": result.view.view_id, "revision": result.view.revision, "visible_ids": ["s1"]},
        })
        stale = await runtime.turn(request)
        assert stale.error == "ui_context_invalid"
        assert stale.vehicle.temperature_c == 24 and stale.usage.model_attempts == 0

    asyncio.run(run())
