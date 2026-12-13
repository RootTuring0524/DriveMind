"""Zero-cost integration of interactive grants, provenance and cockpit state."""
import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from drivemind.api import create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import CabinControls, Mode, Plan, Provenance, ToolResult, TurnRequest, Vehicle
from drivemind.contracts_v4 import EnergyEstimate, ScenarioEvent, TaskCheckpoint, TurnDecision
from drivemind.core.scenarios import ScenarioError
from drivemind.core.state import Session, ToolContext

TEMP = {"id": "temperature", "tool": "temperature_set", "arguments": {"value": 24}}
WEATHER = {"id": "weather", "tool": "weather_lookup", "arguments": {"city": "杭州"}}
READ = {"id": "read", "tool": "vehicle_status", "arguments": {}}
NOVEL = "先查杭州天气，另请让车厢保持在24摄氏度"


class Planner:
    provider, model = "test", "offline"

    def __init__(self, steps):
        self.response = Plan.model_validate({"steps": steps})

    async def plan(self, messages, attempt):
        return self.response


def setup(tmp_path, steps=(WEATHER, TEMP), *, mode=Mode.DEV, weather=None, speech=None):
    settings = Settings(mode=mode, ledger_path=tmp_path / "turns.jsonl")
    runtime = create_runtime(settings, planner=Planner(steps), weather=weather)
    client = TestClient(create_app(runtime, speech=speech), base_url="http://127.0.0.1")
    opened = client.post("/api/v4/cockpit/sessions").json()
    client.headers["X-Scenario-Token"] = opened["token"]
    sid = opened["snapshot"]["session_id"]
    return client, runtime, sid


def turn(client, sid, query=NOVEL):
    return client.post("/api/v3/turn", json={"session_id": sid, "query": query}).json()


def decision(proposal, choice="confirm"):
    return {
        "session_id": proposal["session_id"], "confirmation_id": proposal["confirmation_id"],
        "request_id": str(uuid4()), "decision": choice,
    }


def test_direct_and_interactive_write_preserve_queries_and_memory(tmp_path):
    client, runtime, sid = setup(tmp_path, (WEATHER, TEMP, READ))
    direct = turn(client, sid, "先查杭州天气，然后把温度调到24度")
    assert direct["vehicle"]["temperature_c"] == 24 and direct.get("confirmation") is None
    fast = turn(client, sid, "把温度调到22度")
    assert fast["path"] == "fast" and fast["usage"]["model_attempts"] == 0

    result = turn(client, sid)
    assert result["vehicle"]["temperature_c"] == 22
    assert [item["tool"] for item in result["actual_calls"]] == ["weather_lookup", "vehicle_status"]
    assert result["outcomes"][1]["code"] == "confirmation_required"
    item = result["confirmation"]
    assert (item["tool"], item["target"], item["final_value"]) == ("temperature_set", "driver_temperature", 24)
    cmd = decision(item)
    receipt = client.post("/api/v4/confirmations/decision", json=cmd).json()
    assert receipt["status"] == "completed" and receipt["vehicle"]["temperature_c"] == 24
    assert len(receipt["operations"]) == len(receipt["outcomes"]) == 1
    assert receipt == client.post("/api/v4/confirmations/decision", json=cmd).json()
    assert client.post("/api/v4/confirmations/decision", json=cmd | {"decision": "cancel"}).status_code == 409
    assert client.post("/api/v4/confirmations/decision", json=decision(item)).status_code == 404
    assert runtime.sessions[UUID(sid)].recent[-1].evidence
    assert turn(client, sid, "再调高两度")["vehicle"]["temperature_c"] == 26


@pytest.mark.parametrize("query", [
    "他说让车厢保持在24摄氏度", "别让车厢保持在24摄氏度",
    "刚才有人说要调到24度", "先查杭州天气", "请让副驾空调保持24度",
    "如果抵达之后才让车厢保持在24摄氏度", "请把温度调到25度，别改成24度",
])
def test_history_negation_unsupported_guards_and_seat_never_grant(tmp_path, query):
    client, _, sid = setup(tmp_path)
    result = turn(client, sid, query)
    assert result.get("confirmation") is None
    # An explicit deterministic request may execute its own value, never the proposed 24°C.
    assert result["vehicle"]["temperature_c"] != 24


def test_malformed_model_parameters_never_get_offer(tmp_path):
    client, _, sid = setup(tmp_path, (WEATHER, TEMP | {"arguments": {"value": 45}}))
    result = turn(client, sid)
    assert result["outcomes"][1]["code"] == "invalid_arguments"
    assert result.get("confirmation") is None


@pytest.mark.parametrize("weather_name", ["rain", "clear", "unknown"])
def test_condition_evidence_and_resume_dependency(tmp_path, weather_name):
    async def weather(city):
        return ToolResult(source="mock", title=city, text="模拟天气", weather=weather_name)

    branch = TEMP | {"condition": {"step_id": "weather", "is_weather": "rain"}}
    client, _, sid = setup(tmp_path, (WEATHER, branch, READ | {"requires": ["temperature"]}), weather=weather)
    result = turn(client, sid, "先查杭州天气，如果下雨就请让车厢保持在24摄氏度")
    if weather_name != "rain":
        assert result.get("confirmation") is None
        assert result["outcomes"][1]["code"] == ("condition_false" if weather_name == "clear" else "condition_unknown")
        return

    item = result["confirmation"]
    assert item["condition"]["observed_weather"] == "rain"
    assert item["condition"]["condition"]["step_id"] == "weather"
    assert result["outcomes"][2]["code"] == "awaiting_confirmation"
    receipt = client.post("/api/v4/confirmations/decision", json=decision(item)).json()
    assert [outcome["tool"] for outcome in receipt["outcomes"]] == ["temperature_set", "vehicle_status"]
    assert receipt["outcomes"][1]["result"]["temperature_c"] == 24


def test_conditional_language_cannot_become_unconditional_at_confirm(tmp_path):
    client, _, sid = setup(tmp_path)
    result = turn(client, sid, "先查杭州天气，如果下雨就请让车厢保持在24摄氏度")
    assert result.get("confirmation") is None
    assert result["outcomes"][1]["code"] == "permission_denied"


@pytest.mark.parametrize("choice", ["cancel", "reject", "stale", "expired"])
def test_confirmation_terminal_without_write(tmp_path, choice):
    client, runtime, sid = setup(tmp_path)
    item = turn(client, sid)["confirmation"]
    if choice == "stale":
        turn(client, sid, "把温度调到23度")
    elif choice == "expired":
        from dataclasses import replace
        review = runtime.sessions[UUID(sid)].pending[UUID(item["confirmation_id"])]
        runtime.sessions[UUID(sid)].pending[review.prompt.confirmation_id] = replace(
            review, prompt=review.prompt.model_copy(update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)}),
        )
    cmd = decision(item, choice if choice in {"cancel", "reject"} else "confirm")
    response = client.post("/api/v4/confirmations/decision", json=cmd)
    assert response.json()["status"] == {"cancel": "cancelled", "reject": "rejected"}.get(choice, choice)
    assert response.json()["operations"] == []


def test_concurrent_confirmation_and_failed_durable_write(tmp_path, monkeypatch):
    client, runtime, sid = setup(tmp_path)
    item = turn(client, sid)["confirmation"]
    cmd = TurnDecision.model_validate(decision(item))

    def fail(*args, **kwargs):
        raise OSError("offline test")

    with monkeypatch.context() as scoped:
        scoped.setattr(runtime.confirmation_ledger, "append", fail)
        with pytest.raises(OSError):
            asyncio.run(runtime.decide(cmd))
    assert runtime.sessions[UUID(sid)].vehicle.revision == 0

    async def race():
        return await asyncio.gather(runtime.decide(cmd), runtime.decide(cmd))

    first, duplicate = asyncio.run(race())
    assert first == duplicate
    assert first.vehicle.revision == 1 and len(first.operations) == 1


def test_snapshot_cursor_isolation_observation_and_checkpoint(tmp_path):
    client, runtime, sid = setup(tmp_path, mode=Mode.LIVE)
    path = f"/api/v4/cockpit/sessions/{sid}/updates"
    assert client.get(path).json()["snapshot"]["vehicle"]["temperature_c"] == 22
    assert client.get(path, headers={"X-Scenario-Token": "other"}).status_code == 403
    assert client.get(path + "?after=0").json()["snapshot"] is None

    now = datetime.now(UTC)
    rule = {
        "rule_id": str(uuid4()), "session_id": sid, "owner": "driver",
        "all_of": [{"kind": "soc_below", "threshold_pct": 35}],
        "action": {"kind": "set_temperature", "value_c": 21},
        "expires_at": (now + timedelta(hours=1)).isoformat(),
    }
    assert client.post("/api/v4/rules", json=rule).status_code == 200
    telemetry = {
        "observed_at": now.isoformat(), "source": "real", "soc_pct": 20, "motion": "parked", "speed_kmh": 0,
    }
    event = {"kind": "telemetry", "session_id": sid, "event_id": str(uuid4()), "vehicle_revision": 0,
             "sequence": 1, "telemetry": telemetry}
    assert client.post("/api/v4/events", json=event).status_code == 403
    result = asyncio.run(runtime.scenarios.observe(ScenarioEvent.model_validate(event)))
    assert result.vehicle.revision == 0 and result.tasks[0].state == "pending"
    assert result.traces[-1].source == "provider"
    updates = client.get(path + "?after=0").json()
    assert [event["kind"] for event in updates["changes"]] == ["scenario", "scenario"]
    assert updates["snapshot"]["telemetry"]["sequence"] == 1
    assert client.get(path + "?after=999").json()["reset"]
    records = [json.loads(line) for line in runtime.scenarios.journal.path.read_text(encoding="utf-8").splitlines()]
    checkpoint = TaskCheckpoint.model_validate({k: v for k, v in records[-1].items() if k != "timestamp"})
    assert checkpoint.latest.sequence == 1 and checkpoint.digest_sha256
    assert client.headers["X-Scenario-Token"] not in runtime.scenarios.journal.path.read_text(encoding="utf-8")
    restarted = create_runtime(runtime.settings)
    with pytest.raises(ScenarioError, match="access_denied"):
        asyncio.run(restarted.scenarios.updates(UUID(sid), client.headers["X-Scenario-Token"], after=0))


def test_service_health_uses_snapshot_stream(tmp_path):
    class Speech:
        healthy = False

        async def synthesize(self, text):
            if not self.healthy:
                raise TimeoutError
            return b"test wave", "audio/wav"

    speech = Speech()
    client, _, sid = setup(tmp_path, mode=Mode.LIVE, speech=speech)
    path = f"/api/v4/cockpit/sessions/{sid}/updates"
    assert client.get(path).json()["snapshot"]["services"]["speech_output"]["state"] == "unverified"
    assert client.post("/api/v3/speech/synthesize", json={"text": "你好"}).status_code == 504
    degraded = client.get(path + "?after=0").json()
    assert degraded["changes"][0]["kind"] == "services"
    assert degraded["snapshot"]["services"]["speech_output"]["state"] == "degraded"
    speech.healthy = True
    assert client.post("/api/v3/speech/synthesize", json={"text": "你好"}).status_code == 200
    assert client.get(path + "?after=1").json()["snapshot"]["services"]["speech_output"]["state"] == "ready"


def test_vehicle_compatibility_and_energy_provenance():
    assert Vehicle().model_dump() == {
        "revision": 0, "temperature_c": 22, "volume": 30, "climate": "comfort", "playing": False,
    }
    vehicle = Vehicle(cabin=CabinControls(passenger_temperature_c=19, fan_pct=30))
    assert vehicle.temperature_c == 22 and vehicle.cabin.passenger_temperature_c == 19
    with pytest.raises(ValidationError):
        CabinControls(passenger_temperature_c=55)
    session = Session(vehicle=vehicle)
    context = ToolContext(session.draft(), uuid4(), "control", "cabin", "driver")
    context.update_vehicle(**vehicle.control_patch({"cabin.passenger_temperature_c": 21}))
    with pytest.raises(ValueError, match="Out-of-scope"):
        context.commit_to(session, ("temperature_c",))
    context.commit_to(session, ("cabin.passenger_temperature_c",))
    assert session.vehicle.revision == 1 and session.vehicle.cabin.passenger_temperature_c == 21

    estimate = EnergyEstimate(vehicle_revision=1, telemetry_sequence=2, initial_soc_pct=50,
                              capacity_kwh=60, reserve_pct=20, consumption_kwh_per_100km=20,
                              usable_range_km=90, provenance=Provenance(kind="estimated"),
                              assumptions=("constant_consumption",))
    assert estimate.usable_range_km == 90
    with pytest.raises(ValidationError):
        EnergyEstimate.model_validate(estimate.model_dump() | {"capacity_kwh": None})
    with pytest.raises(ValidationError):
        EnergyEstimate.model_validate(estimate.model_dump() | {"usable_range_km": 300})
    with pytest.raises(ValidationError):
        ToolResult(source="real", title="天气", text="未知", weather="rain",
                   provenance=Provenance(kind="real", unknowns=("weather",)))


def test_reconnect_reset_and_turn_journal_torn_tail(tmp_path):
    client, runtime, sid = setup(tmp_path)
    path = f"/api/v4/cockpit/sessions/{sid}/updates"
    session = runtime.sessions[UUID(sid)]
    for _ in range(65):
        session.changed("turn")
    page = client.get(path + "?after=0").json()
    assert page["reset"] and page["changes"] == [] and page["snapshot"]["cursor"] == 65
    runtime.confirmation_ledger.path.write_text('{"incomplete":', encoding="utf-8")
    item = turn(client, sid)["confirmation"]
    assert client.post("/api/v4/confirmations/decision", json=decision(item)).json()["status"] == "completed"
    torn, completed = runtime.confirmation_ledger.path.read_text(encoding="utf-8").splitlines()
    assert torn == '{"incomplete":'
    assert json.loads(completed)["receipt"]["vehicle"]["revision"] == 1


def test_independent_cockpit_journey_survives_chat_cards(tmp_path):
    from drivemind.contracts_v4 import JourneyPlan

    client, runtime, sid = setup(tmp_path)
    now = datetime.now(UTC)
    event = {
        "event_id": str(uuid4()), "session_id": sid, "kind": "telemetry", "vehicle_revision": 0,
        "sequence": 1, "telemetry": {"observed_at": now.isoformat(), "source": "simulator"},
    }
    assert client.post("/api/v4/events", json=event).status_code == 200
    plan = JourneyPlan(plan_id=uuid4(), session_id=sid, vehicle_revision=0, telemetry_sequence=1,
                       depart_at=now, arrive_by=now + timedelta(hours=1), reserve_pct=15,
                       required_stops=(), candidates=())
    asyncio.run(runtime.scenarios.set_journey(plan))
    path = f"/api/v4/cockpit/sessions/{sid}/updates"
    before = client.get(path).json()["snapshot"]
    assert before["journey"]["plan_id"] == str(plan.plan_id) and not before["journey_stale"]
    turn(client, sid, "把温度调到24度")
    after = client.get(path).json()["snapshot"]
    assert after["view"] is not None and after["journey"] == before["journey"] and after["journey_stale"]


def test_confirmation_expiry_in_condition_evidence(tmp_path):
    async def weather(city):
        now = datetime.now(UTC)
        return ToolResult(source="mock", title=city, text="历史模拟天气", weather="rain",
                          provenance=Provenance(kind="simulated", observed_at=now - timedelta(minutes=2),
                                                valid_until=now - timedelta(minutes=1)))

    branch = TEMP | {"condition": {"step_id": "weather", "is_weather": "rain"}}
    client, _, sid = setup(tmp_path, (WEATHER, branch), weather=weather)
    result = turn(client, sid, "先查杭州天气，如果下雨就请让车厢保持在24摄氏度")
    assert result["outcomes"][1]["code"] == "condition_unknown"
    assert result.get("confirmation") is None


def test_trusted_weather_dependency_has_to_match_user_read(tmp_path):
    command = "先查杭州天气，查询成功后请让车厢保持在24摄氏度"
    client, _, sid = setup(tmp_path, (WEATHER, TEMP | {"requires": ["weather"]}))
    assert turn(client, sid, command)["confirmation"]["requires"] == ["weather"]
    other, _, other_id = setup(tmp_path, (WEATHER | {"arguments": {"city": "上海"}}, TEMP | {"requires": ["weather"]}))
    assert turn(other, other_id, command).get("confirmation") is None


def test_live_poi_tariff_is_unknown_even_with_generic_cost():
    from drivemind.services.amap import Poi
    from drivemind.services.common import gcj_location
    from drivemind.services.energy import _amap_attributes as energy
    from drivemind.services.parking import _amap_attributes as parking

    poi = Poi(id="offline", name="模拟地点", location=gcj_location(120, 30),
              address="测试", typecode="011100", distance_m=300, rating=4.3, cost=18.0)
    for attributes in (energy(poi), parking(poi)):
        assert attributes["price_cny"] is None
        assert attributes["distance_m"] == 300
