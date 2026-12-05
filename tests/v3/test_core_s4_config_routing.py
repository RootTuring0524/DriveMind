import asyncio
import json
from dataclasses import replace

import certifi
import pytest
from fastapi.testclient import TestClient

import drivemind.config as config
from drivemind.api import create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import BASE_DOMAINS, Domain, Fault, Mode, Plan, ToolResult, TurnRequest, ViewReference, Wire
from drivemind.core.registry import Tool
from drivemind.services.model import MockPlanner


@pytest.fixture
def local_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    for name in ("DRIVEMIND_MODE", "DRIVEMIND_CATALOG", "DEEPSEEK_MODEL", "DEEPSEEK_API_KEY",
                 "DRIVEMIND_LIVE_TIMEOUT_S", "DRIVEMIND_DEV_TIMEOUT_S", "DRIVEMIND_CONTEST_TIMEOUT_S",
                 "SSL_CERT_FILE", "DEEPSEEK_THINKING",
                 "AMAP_JS_KEY", "AMAP_JS_SECURITY_CODE", "AMAP_WEB_KEY",
                 "DASHSCOPE_API_KEY", "DASHSCOPE_ASR_MODEL", "DASHSCOPE_TTS_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DRIVEMIND_LEDGER", str(tmp_path / "ledger.jsonl"))
    return tmp_path


def test_timeouts_are_independent_for_each_mode(local_config, monkeypatch):
    defaults = {Mode.LIVE: 60.0, Mode.DEV: 8.0, Mode.CONTEST: 8.0}
    for mode, timeout in defaults.items():
        assert Settings(mode=mode).timeout_s == Settings.from_env(mode).timeout_s == timeout
    monkeypatch.setenv("DRIVEMIND_CONTEST_TIMEOUT_S", "21.5")
    assert Settings.from_env(Mode.CONTEST).timeout_s == 21.5
    assert Settings.from_env(Mode.DEV).timeout_s == 8.0
    assert Settings.from_env().timeout_s == 60.0
    monkeypatch.setenv("DRIVEMIND_LIVE_TIMEOUT_S", "NaN")
    with pytest.raises(ValueError, match="finite positive"):
        Settings.from_env()


def test_trusted_ca_bundle_and_thinking_config(local_config, monkeypatch):
    assert Settings.from_env().deepseek_thinking is False
    monkeypatch.setenv("DEEPSEEK_THINKING", "enabled")
    monkeypatch.setenv("SSL_CERT_FILE", certifi.where())
    assert Settings.from_env().deepseek_thinking is True
    monkeypatch.setenv("SSL_CERT_FILE", str(local_config / "missing.pem"))
    with pytest.raises(ValueError, match="SSL_CERT_FILE"):
        Settings.from_env()


def test_product_factory_defaults_to_live_all10_and_fast_path_is_offline(local_config):
    with TestClient(create_app()) as client:
        health = client.get("/api/v3/health").json()
        assert health["mode"] == "live" and health["catalog"] == "all10"
        assert set(health["domains"]) == {domain.value for domain in Domain}
        assert {"vehicle_recovery", "dining_search", "energy_charging"} <= set(health["built_in_tools"])
        result = client.post("/api/v3/turn", json={"query": "把温度调到24度"}).json()
        assert result["path"] == "fast" and result["vehicle"]["temperature_c"] == 24
        assert result["usage"]["llm_calls"] == 0


def test_explicit_config_and_eval_mode_override_defaults(local_config, monkeypatch):
    (local_config / ".env").write_text("DRIVEMIND_MODE=live\nDRIVEMIND_CATALOG=base3\n", encoding="utf-8")
    monkeypatch.setenv("DRIVEMIND_MODE", "dev")
    settings = Settings.from_env()
    assert settings.mode is Mode.DEV and settings.catalog == "base3"
    assert Settings.from_env(Mode.CONTEST).mode is Mode.CONTEST
    assert create_runtime(settings).registry.domains == BASE_DOMAINS

    monkeypatch.setenv("DRIVEMIND_CATALOG", "all10")
    assert Settings.from_env().catalog == "all10"
    monkeypatch.setenv("DRIVEMIND_CATALOG", "invalid")
    with pytest.raises(ValueError, match="DRIVEMIND_CATALOG"):
        Settings.from_env()


def test_dining_and_fuel_share_domain_routing_and_isolate_failures(tmp_path):
    calls = []

    class Planner(MockPlanner):
        async def plan(self, messages, attempt):
            payload = json.loads(messages[-1]["content"])
            tools = {tool["name"]: tool["domain"] for tool in payload["tools"]}
            if payload["ui"] is not None:
                assert set(tools.values()) == {"dining"}
                assert payload["ui"]["target"]["item"]["kind"] == "dining"
                steps = [{"id": "detail", "tool": "dining_detail", "arguments": {}}]
            elif "fixture_fuel" in tools:
                assert set(tools.values()) == {"dining", "energy"}
                assert tools["fixture_fuel"] == "energy"
                steps = [
                    {"id": "fuel", "tool": "fixture_fuel", "arguments": {}},
                    {"id": "food", "tool": "dining_search", "arguments": {"city": "上海"}},
                ]
            else:
                assert set(tools.values()) == {domain.value for domain in BASE_DOMAINS}
                return Plan(message="当前目录未启用餐饮及补能。")
            return Plan.model_validate({"steps": steps})

    async def fuel(context, params):
        calls.append(context.turn_id)
        return ToolResult(source="cache", title="油站", text="缓存的油站条目", degraded=True)

    settings = Settings(mode=Mode.DEV, catalog="all10", ledger_path=tmp_path / "ledger.jsonl")
    request = TurnRequest(query="上海看看附近的油站，然后找家面馆")
    runtime = create_runtime(settings, planner=Planner())
    runtime.registry.register(Tool("fixture_fuel", Domain.ENERGY, "Fuel routing fixture", Wire, fuel))

    async def scenario():
        result = await runtime.turn(request)
        assert calls == [result.turn_id]
        assert [step.tool for step in result.actual_calls] == ["fixture_fuel", "dining_search"]
        assert "缓存数据" in result.reply and result.usage.llm_calls == 0

        first_dining = next(entry for entry in result.view.entries().values() if entry.id.startswith("food."))
        followup = await runtime.turn(TurnRequest(
            query="打开这个的详情", session_id=result.session_id,
            ui=ViewReference(view_id=result.view.view_id, revision=result.view.revision,
                             visible_ids=(first_dining.id,), selected_id=first_dining.id),
        ))
        assert followup.actual_calls[0].tool == "dining_detail"
        assert followup.ui_target.id == first_dining.id

        failed = await runtime.turn(request, fault=Fault(kind="tool_failure", tool="fixture_fuel"))
        assert calls == [result.turn_id] and failed.status == "partial"
        assert failed.outcomes[0].injected and not failed.outcomes[0].invoked
        assert [step.tool for step in failed.actual_calls] == ["dining_search"]

        base3 = create_runtime(replace(settings, catalog="base3"), planner=Planner())
        isolated = await base3.turn(request)
        assert not isolated.actual_calls and base3.registry.get("dining_search") is None
        assert base3.registry.get("energy_charging") is None

        records = [json.loads(line) for line in settings.ledger_path.read_text(encoding="utf-8").splitlines()]
        assert all(row["usage"]["llm_calls"] == 0 and row["usage"]["input_tokens"] is None for row in records)
        assert records[2]["fault"] == {"kind": "tool_failure", "tool": "fixture_fuel"}

    asyncio.run(scenario())
