"""F2/F3 integration on the unified runtime with offline planners and transport."""
import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from drivemind.api import create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Domain, Mode, Plan, Step, ToolResult, TurnRequest, Wire
from drivemind.contracts_v4 import ActionPolicy, ScenarioEvent
from drivemind.core.registry import Tool, WriteAccess
from drivemind.core.scenarios import ScenarioError
from drivemind.services.common import business, place_item
from drivemind.services.model import MAX_PLAN_RESPONSE, Attempt, ModelGateway, run_planner
from drivemind.contracts_v4 import ProviderConfig
import httpx

NOW = datetime(2026, 12, 13, 6, tzinfo=UTC)


class Planner:
    provider = "fixture"
    model = "fixture"

    def __init__(self, *steps):
        self.steps = steps
        self.calls = 0

    async def plan(self, messages, attempt):
        self.calls += 1
        return Plan(steps=self.steps)


def settings(tmp_path, **values):
    return Settings(ledger_path=tmp_path / "turns.jsonl", catalog="all10", **values)


def test_frozen_music_case_ignores_model_search_and_keeps_preference(tmp_path):
    # Load the frozen input without copying or changing its expected record.
    lines = Path("evaluation_adapter/datasets/m6_a1_30.jsonl").read_text(encoding="utf-8").splitlines()
    case = next(json.loads(line) for line in lines if '"m6-29"' in line)
    planner = Planner(Step(id="search", tool="music_search", arguments={}),
                      Step(id="play", tool="music_playback", arguments={"action": "play"}, requires=("search",)))
    runtime = create_runtime(settings(tmp_path, mode=Mode.CONTEST), planner=planner)
    result = asyncio.run(runtime.turn(TurnRequest(query=case["query"], speaker=case["speaker"])))
    assert [item.tool for item in result.actual_calls] == case["expect"]["tools"]
    assert result.status in case["expect"]["status"]
    assert result.vehicle.playing and not result.usage.llm_calls
    evidence = json.loads(runtime.settings.ledger_path.read_text(encoding="utf-8"))
    assert evidence["planner_proposal"]["steps"][0]["tool"] == "music_search"
    assert evidence["query"] == case["query"]


def test_explicit_music_search_is_preserved(tmp_path):
    runtime = create_runtime(settings(tmp_path), planner=Planner(Step(id="find", tool="music_search", arguments={})))
    result = asyncio.run(runtime.turn(TurnRequest(query="我喜欢听爵士乐，然后请找几首歌曲")))
    assert [item.tool for item in result.actual_calls] == ["music_search"]


def test_deadline_caps_catalog_expansion_and_independent_tools(tmp_path):
    class Wait(Planner):
        async def plan(self, messages, attempt):
            if self.calls:
                await asyncio.sleep(1)
            return await super().plan(messages, attempt)

    planner = Wait(Step(id="unexpected", tool="dining_search", arguments={"city": "上海"}))
    runtime = create_runtime(settings(tmp_path, timeout_s=.5, turn_timeout_s=.04), planner=planner)
    result = asyncio.run(runtime.turn(TurnRequest(query="上海的天气如何")))
    assert result.error in {"model_timeout", "turn_timeout"}
    assert not result.operations and result.usage.model_attempts == 2


def test_turn_budget_covers_session_queue(tmp_path):
    runtime = create_runtime(settings(tmp_path, turn_timeout_s=.02))
    async def queued():
        sid = runtime.scenarios.open().snapshot.session_id
        session = runtime.sessions[sid]
        async with session.lock:
            with pytest.raises(ScenarioError, match="turn_timeout"):
                await runtime.turn(TurnRequest(query="把温度调到24度", session_id=sid))
        assert session.vehicle.revision == 0 and not session.receipts
    asyncio.run(queued())


@pytest.mark.parametrize("multiple,degraded,requires", [(False, False, True), (True, False, True),
                                                       (False, True, True), (False, False, False)])
def test_result_reference_requires_one_healthy_required_place(tmp_path, multiple, degraded, requires):
    steps = (
        Step(id="lookup", tool="test_places", arguments={}),
        Step(id="route", tool="navigation_route", requires=("lookup",) if requires else (),
             arguments={"item_id": {"$result": {"step_id": "lookup", "field": "item_id"}}}),
    )
    runtime = create_runtime(settings(tmp_path), planner=Planner(*steps))

    async def places(context, params):
        items = [place_item(item_id=f"station-{i}", label=f"测试地点{i}", source="mock", provider="fixture",
                            domain="navigation", longitude=121.4, latitude=31.1)
                 for i in range(1 + multiple)]
        return ToolResult(source="mock", title="地点", text="测试", data=business(*items), degraded=degraded)

    runtime.registry.register(Tool("test_places", Domain.NAVIGATION, "fixture", Wire, places))
    result = asyncio.run(runtime.turn(TurnRequest(query="导航去查到的地点")))
    if multiple or degraded or not requires:
        assert result.outcomes[-1].code == "result_reference_unavailable"
    else:
        assert result.outcomes[-1].arguments["item_id"] == "station-0"
        assert result.outcomes[-1].invoked
    assert result.vehicle.revision == 0


def test_registered_write_policy_requires_grant_speaker_scope_and_park(tmp_path):
    runtime = create_runtime(settings(tmp_path))
    async def change(context, params):
        context.update_vehicle(**context.vehicle.control_patch({"cabin.passenger_temperature_c": 23}))
        return ToolResult(title="模拟车控", text="23°C", source="simulator")

    name = "test_passenger_temperature"
    policy = ActionPolicy(tool=name, risk="simulated_write", permission="explicit_request",
                          fields=("cabin.passenger_temperature_c",))
    runtime.registry.register(Tool(name, Domain.VEHICLE, "fixture", Wire, change,
                                   WriteAccess(policy, frozenset({"passenger"}))))
    plan = Plan(steps=(Step(id="write", tool=name, arguments={}),))

    async def run():
        token = access.token
        async def dispatch(actor, grant):
            async with session.lock:
                working = session.draft()
                result, = await runtime.executor.execute(plan, working, uuid4(), actor, None, grant=grant)
                if result.status == "succeeded":
                    session.commit(working)
                return result

        assert (await dispatch("passenger", plan)).code == "parked_state_required"
        event = ScenarioEvent.model_validate(dict(event_id=uuid4(), session_id=sid, kind="telemetry", sequence=1,
            vehicle_revision=0, telemetry={"observed_at": datetime.now(UTC), "source":"simulator",
                                           "motion":"parked", "speed_kmh":0}))
        await runtime.scenarios.dispatch(sid, token, event)
        assert (await dispatch("driver", plan)).code == "permission_denied"
        assert (await dispatch("passenger", Plan())).code == "permission_denied"
        assert (await dispatch("passenger", plan)).status == "succeeded"
        assert session.vehicle.cabin.passenger_temperature_c == 23 and session.vehicle.temperature_c == 22

    # Open the managed session whose token is used above.
    access = runtime.scenarios.open()
    sid = access.snapshot.session_id
    session = runtime.sessions[sid]
    asyncio.run(run())


def test_rule_preview_edit_and_delete_revokes_old_confirmation(tmp_path):
    runtime = create_runtime(settings(tmp_path))
    runtime.scenarios.clock = lambda: NOW
    client = TestClient(create_app(runtime), base_url="http://127.0.0.1")
    initial = client.post("/api/v4/cockpit/sessions").json()
    sid = initial["snapshot"]["session_id"]
    client.headers["X-Scenario-Token"] = initial["token"]
    body = {"session_id": sid, "query": "当驻车且电量低于30%时，把主驾温度调到24度"}
    preview = client.post("/api/v4/rules/preview", json=body)
    assert preview.status_code == 200, preview.text
    assert not runtime.scenarios.books[UUID(sid)].tasks
    assert client.post("/api/v4/rules/preview", json=body | {"speaker": "passenger"}).status_code == 422
    rule = preview.json()
    assert client.post("/api/v4/rules", json=rule).status_code == 200
    event = dict(kind="telemetry", event_id=str(uuid4()), session_id=sid, sequence=1, vehicle_revision=0,
                 telemetry=dict(observed_at=NOW.isoformat(), source="simulator", motion="parked", speed_kmh=0, soc_pct=25))
    task, = client.post("/api/v4/events", json=event).json()["tasks"]
    assert task["state"] == "pending"
    change = dict(session_id=sid, task_id=task["task_id"], request_id=str(uuid4()), version=task["version"],
                  action="replace", replacement=rule | {"action": {"kind": "set_temperature", "value_c": 25}})
    updated = client.post("/api/v4/rules/change", json=change)
    assert updated.status_code == 200 and updated.json()["tasks"][0]["confirmation"] is None
    assert client.post("/api/v4/rules/change", json=change).json() == updated.json()
    delete = dict(session_id=sid, task_id=task["task_id"], request_id=str(uuid4()),
                  version=updated.json()["tasks"][0]["version"], action="delete")
    old = dict(session_id=sid, task_id=task["task_id"], request_id=str(uuid4()), version=task["version"],
               decision="confirm", confirmation_id=task["confirmation"]["confirmation_id"])
    assert client.post("/api/v4/commands", json=old).status_code == 409
    assert client.post("/api/v4/rules/change", json=delete).json()["tasks"] == []
    assert client.post("/api/v4/commands", json=old).status_code == 404
    assert runtime.sessions[UUID(sid)].vehicle.revision == 0


def test_timer_uses_fresh_observation_once_without_committing(tmp_path):
    runtime = create_runtime(settings(tmp_path))
    now = NOW
    runtime.scenarios.clock = lambda: now
    access = runtime.scenarios.open()
    sid = access.snapshot.session_id
    token = access.token

    async def run():
        nonlocal now
        from drivemind.contracts_v4 import ScenarioRule
        start = NOW + timedelta(seconds=10)
        rule = ScenarioRule.model_validate(dict(rule_id=uuid4(), session_id=sid, owner="driver",
            expires_at=NOW+timedelta(minutes=4), all_of=[dict(kind="time_window", start=start, end=start+timedelta(minutes=1))],
            action={"kind": "set_temperature", "value_c": 25}))
        await runtime.scenarios.dispatch(sid, token, rule)
        observation = ScenarioEvent.model_validate(dict(kind="telemetry", event_id=uuid4(), session_id=sid,
            sequence=1, vehicle_revision=0, telemetry=dict(observed_at=NOW, source="simulator", motion="parked", speed_kmh=0)))
        await runtime.scenarios.dispatch(sid, token, observation)
        now = start
        await runtime.scenarios.tick(sid)
        before = await runtime.scenarios.dispatch(sid, token)
        assert before.tasks[0].state == "pending" and before.vehicle.revision == 0
        await runtime.scenarios.tick(sid)
        assert before == await runtime.scenarios.dispatch(sid, token)

    asyncio.run(run())


def test_gateway_limits_model_response_before_parsing(tmp_path):
    profile = ProviderConfig(provider="deepseek", protocol="deepseek", model_id="deepseek-chat",
                             base_url="https://api.deepseek.com", key_ref="DEEPSEEK_API_KEY", timeout_s=1)
    from pydantic import SecretStr
    config = settings(tmp_path, deepseek_model="deepseek-chat", deepseek_key=SecretStr("fixture-key"))
    gateway = ModelGateway(profile, config, transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=b"x" * (MAX_PLAN_RESPONSE + 1))))
    attempt = Attempt("deepseek", "deepseek-chat", [])
    from drivemind.services.model import ModelFailure
    with pytest.raises(ModelFailure, match="invalid_model_plan"):
        asyncio.run(run_planner(gateway, attempt, None, 1))
    assert attempt.outbound and attempt.http_status == 200 and attempt.usage is None


def test_weather_fact_rechecked_before_proactive_confirmation(tmp_path):
    runtime = create_runtime(settings(tmp_path))
    runtime.scenarios.clock = lambda: NOW
    client = TestClient(create_app(runtime), base_url="http://127.0.0.1")
    opened = client.post("/api/v4/cockpit/sessions").json()
    sid = opened["snapshot"]["session_id"]
    client.headers["X-Scenario-Token"] = opened["token"]
    rule = dict(rule_id=str(uuid4()), session_id=sid, owner="driver",
                all_of=[{"kind":"weather_observed", "city":"杭州", "equals":"rain"}],
                expires_at=(NOW+timedelta(minutes=5)).isoformat(), action={"kind":"set_temperature","value_c":25})
    assert client.post("/api/v4/rules", json=rule).status_code == 200
    event = dict(kind="telemetry", event_id=str(uuid4()), session_id=sid, sequence=1, vehicle_revision=0,
                 telemetry=dict(observed_at=NOW.isoformat(), source="simulator", motion="parked", speed_kmh=0))
    first = client.post("/api/v4/events", json=event).json()
    assert first["tasks"][0]["reason"] == "weather_unknown"
    session = runtime.sessions[UUID(sid)]
    session.weather["杭州"] = NOW, ToolResult(title="天气", text="雨", source="mock", weather="rain")
    asyncio.run(runtime.scenarios.tick(UUID(sid)))
    task = client.get(f"/api/v4/sessions/{sid}").json()["tasks"][0]
    assert task["state"] == "pending"
    session.weather["杭州"] = NOW, ToolResult(title="天气", text="晴", source="mock", weather="clear")
    command = dict(session_id=sid, task_id=task["task_id"], request_id=str(uuid4()), version=task["version"],
                   decision="confirm", confirmation_id=task["confirmation"]["confirmation_id"])
    result = client.post("/api/v4/commands", json=command)
    assert result.status_code == 409 and result.json()["detail"] == "condition_false"
    assert session.vehicle.revision == 0


def test_explicit_preferences_are_isolated_and_do_not_mutate_vehicle(tmp_path):
    runtime = create_runtime(settings(tmp_path))
    client = TestClient(create_app(runtime), base_url="http://127.0.0.1")
    opened = client.post("/api/v4/cockpit/sessions").json()
    sid = opened["snapshot"]["session_id"]
    client.headers["X-Scenario-Token"] = opened["token"]
    body = dict(session_id=sid, speaker="passenger", operation="save", values={"comfort_temperature_c":24})
    assert client.post("/api/v4/preferences", json=body).status_code == 200
    prefs = client.get("/api/v4/preferences", params={"session_id":sid,"speaker":"driver"}).json()
    assert prefs["comfort_temperature_c"] is None
    session = runtime.sessions[UUID(sid)]
    assert session.vehicle.temperature_c == 22 and session.vehicle.revision == 0
    assert client.post("/api/v4/preferences", json=dict(session_id=sid, speaker="passenger", operation="clear")).status_code == 200
    assert not session.preferences


def test_audit_digest_not_mistaken_for_a_phone_number():
    from drivemind.core.ledger import Redactor

    digest = "a" * 24 + "13812345678" + "f" * 29
    redactor = Redactor(("fixture-secret",))
    assert redactor.text(digest) == digest
    assert redactor.text("fixture-secret 13812345678") == "[已脱敏] [已脱敏]"
