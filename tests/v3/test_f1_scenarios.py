import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from drivemind.api import create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Mode, TurnRequest
from drivemind.contracts_v4 import TaskCommand
from drivemind.core.scenarios import ScenarioError

NOW = datetime(2026, 12, 13, 1, tzinfo=UTC)


class Client:
    def __init__(self, runtime):
        self.runtime = runtime
        self.hub = runtime.scenarios
        self.hub.clock = lambda: NOW
        self.http = TestClient(create_app(runtime), base_url="http://127.0.0.1")
        access = self.http.post("/api/v4/sessions").json()
        self.sid = access["snapshot"]["session_id"]
        self.http.headers["X-Scenario-Token"] = access["token"]
        self.token = access["token"]

    def post(self, path, data, status=200):
        result = self.http.post("/api/v4/" + path, json={"session_id": self.sid, **data})
        assert result.status_code == status, result.text
        return result.json()

    def snapshot(self):
        return self.http.get("/api/v4/sessions/" + self.sid).json()

    def rule(self, **changes):
        return dict({
            "rule_id": str(uuid4()), "owner": "driver",
            "all_of": [{"kind": "soc_below", "threshold_pct": 20}],
            "action": {"kind": "adjust_temperature", "delta_c": -2},
            "expires_at": (NOW + timedelta(hours=1)).isoformat(),
        }, **changes)

    def event(self, seq=1, **changes):
        return {"kind": "telemetry", "event_id": str(uuid4()), "vehicle_revision": 0,
                "sequence": seq, "telemetry": dict({
                    "observed_at": self.hub.clock().isoformat(), "source": "simulator",
                    "motion": "parked", "speed_kmh": 0, "soc_pct": 15,
                }, **changes)}

    def pending(self):
        self.post("rules", self.rule())
        return self.post("events", self.event())["tasks"][0]

    def command(self, task, decision="confirm"):
        cmd = {"task_id": task["task_id"], "version": task["version"],
               "request_id": str(uuid4()), "decision": decision}
        if decision in ("confirm", "reject"):
            cmd["confirmation_id"] = task["confirmation"]["confirmation_id"]
        return cmd


@pytest.fixture
def api(tmp_path):
    return Client(create_runtime(Settings(ledger_path=tmp_path / "ledger.jsonl")))


def test_confirmation_receipt_and_v3_undo(api):
    rule = api.rule()
    first = api.post("rules", rule)
    assert api.post("rules", rule) == first
    event = api.event()
    pending = api.post("events", event)
    assert api.post("events", event) == pending
    assert pending["vehicle"]["revision"] == 0
    task = pending["tasks"][0]
    assert task["confirmation"]["action"]["value_c"] == 20
    assert pending["traces"][-1]["outcomes"][0]["result"]["temperature_c"] == 22
    cmd = api.command(task)
    done = api.post("commands", cmd)
    assert done["tasks"][0]["state"] == "completed"
    assert done["vehicle"]["temperature_c"] == 20 and done["vehicle"]["revision"] == 1
    trace = done["traces"][-1]
    assert trace["usage"]["llm_calls"] == 0
    assert trace["operations"][0]["after"] == done["vehicle"]
    assert trace["outcomes"][0]["invoked"]
    assert api.post("commands", cmd) == done
    assert api.post("commands", dict(cmd, decision="reject"), 409)["detail"] == "id_conflict"
    assert api.post("commands", api.command(task), 409)["detail"] == "version_conflict"
    body = {"query": "撤销温度调整", "session_id": api.sid}
    result = api.http.post("/api/v3/turn", json=body).json()
    assert result["vehicle"]["temperature_c"] == 22 and result["vehicle"]["revision"] == 2
    assert result["path"] == "fast" and result["usage"]["llm_calls"] == 0
    log = api.hub.journal.path.read_text(encoding="utf-8")
    assert api.token not in log
    assert sum(len(json.loads(row)["trace"]["operations"]) for row in log.splitlines()) == 1


@pytest.mark.parametrize("change,reason", [
    ({"soc_pct": None}, "energy_unknown"), ({"soc_pct": 20}, "condition_false"),
    ({"motion": "driving"}, "not_parked"), ({"speed_kmh": None}, "motion_unknown"),
])
def test_fail_closed(api, change, reason):
    api.post("rules", api.rule())
    snapshot = api.post("events", api.event(**change))
    assert snapshot["tasks"][0]["reason"] == reason
    assert not snapshot["traces"][-1]["outcomes"]
    assert not snapshot["tasks"][0]["confirmation"] and snapshot["vehicle"]["revision"] == 0


@pytest.mark.parametrize("change", [
    {"action": {"kind": "script", "code": "write"}},
    {"action": {"kind": "set_temperature", "value_c": "25"}},
    {"action": {"kind": "adjust_temperature", "delta_c": True}},
    {"action": {"kind": "set_temperature", "value_c": 31}},
    {"all_of": []}, {"all_of": [{"kind": "soc_below", "threshold_pct": -1}]},
    {"all_of": [{"kind": "time_window", "start": NOW.isoformat(), "end": NOW.isoformat()}]},
    {"authorization": "automatic"}, {"expires_at": "2026-12-13"},
])
def test_bounded_dsl(api, change):
    api.post("rules", api.rule(**change), 422)
    assert not api.snapshot()["tasks"]


def test_dev_only_scope_and_version(api):
    api.post("rules", api.rule(owner="passenger"), 403)
    api.post("events", api.event(source="real"), 403)
    api.post("events", api.event(speed_kmh=5), 422)
    api.post("events", api.event(observed_at=(NOW - timedelta(minutes=1)).isoformat()), 409)
    api.post("events", api.event(observed_at=(NOW + timedelta(seconds=1)).isoformat()), 409)
    task = api.pending()
    api.post("events", api.event(), 409)
    cmd = api.command(task)
    api.post("commands", dict(cmd, confirmation_id=str(uuid4())), 409)
    api.post("commands", dict(cmd, action={"value_c": 26}), 422)
    api.post("commands", dict(cmd, session_id=str(uuid4())), 403)
    api.post("commands", dict(cmd, version=99), 409)
    assert api.http.post("/api/v4/sessions", headers={"origin": "https://example.org"}).status_code == 403
    api.http.headers["X-Scenario-Token"] = "other"
    api.post("commands", cmd, 403)
    assert api.http.post("/api/v3/turn", json={"query": "温度调到24度", "session_id": api.sid}).status_code == 403
    for mode in (Mode.LIVE, Mode.CONTEST):
        client = TestClient(create_app(create_runtime(Settings(mode=mode))), base_url="http://localhost")
        assert client.post("/api/v4/sessions").status_code == 403


@pytest.mark.parametrize("cause", ["deadline", "turn", "sequence", "cancel"])
def test_invalidates_pending(api, cause):
    task = api.pending()
    if cause == "deadline":
        api.hub.clock = lambda: NOW + timedelta(seconds=30)
    elif cause == "turn":
        api.http.post("/api/v3/turn", json={"session_id": api.sid, "query": "音量调到50"})
    elif cause == "sequence":
        api.post("events", api.event(2, motion="driving"))
    else:
        api.post("commands", api.command(task, "cancel"))
    api.post("commands", api.command(task), 409)
    state = api.snapshot()
    assert state["vehicle"]["temperature_c"] == 22
    assert state["tasks"][0]["state"] == ("cancelled" if cause == "cancel" else "expired")


def test_pause_resume_and_rejection_cooldown(api):
    task = api.pending()
    paused = api.post("commands", api.command(task, "pause"))["tasks"][0]
    assert paused["state"] == "paused" and paused["confirmation"] is None
    assert api.post("events", api.event(2))["tasks"][0]["state"] == "paused"
    api.post("commands", api.command(paused, "resume"))
    again = api.post("events", api.event(3))["tasks"][0]
    assert task["confirmation"] != again["confirmation"]
    api.post("commands", api.command(again, "reject"))
    assert api.post("events", api.event(4))["tasks"][0]["reason"] == "cooldown"
    api.hub.clock = lambda: NOW + timedelta(seconds=61)
    assert api.post("events", api.event(5))["tasks"][0]["state"] == "pending"


def test_concurrent_confirmations_and_restart(api):
    task = api.pending()
    sid = UUID(api.sid)
    cmd = TaskCommand(session_id=sid, **api.command(task))

    async def race():
        return await asyncio.gather(*(api.hub.dispatch(sid, api.token, cmd) for _ in range(20)))

    results = asyncio.run(race())
    assert all(r.vehicle.revision == 1 for r in results)
    assert len(api.runtime.sessions[sid].operations) == 1
    restarted = create_runtime(api.runtime.settings)
    with pytest.raises(ScenarioError, match="access_denied"):
        asyncio.run(restarted.scenarios.dispatch(sid, api.token, cmd))
    assert not restarted.sessions


def test_journal_failure_rolls_back(api, monkeypatch):
    task = api.pending()
    cmd = TaskCommand(session_id=api.sid, **api.command(task))

    def broken(*args, **kwargs):
        raise OSError("full")

    monkeypatch.setattr(api.hub.journal, "append", broken)
    with pytest.raises(OSError):
        asyncio.run(api.hub.dispatch(UUID(api.sid), api.token, cmd))
    assert api.snapshot()["vehicle"]["revision"] == 0
    assert api.snapshot()["tasks"][0]["state"] == "pending"


def test_confirm_and_fast_path_serialized(api):
    task = api.pending()
    sid = UUID(api.sid)
    cmd = TaskCommand(session_id=sid, **api.command(task))

    async def race():
        return await asyncio.gather(api.runtime.turn(TurnRequest(session_id=sid, query="温度调到25度")),
                                    api.hub.dispatch(sid, api.token, cmd), return_exceptions=True)

    result, denied = asyncio.run(race())
    assert result.vehicle.temperature_c == 25 and isinstance(denied, ScenarioError)
    assert api.snapshot()["vehicle"]["revision"] == 1


def test_retry_turn_across_sources(api):
    headers = {"X-Request-ID": str(uuid4())}
    body = {"session_id": api.sid, "query": "再高两度", "input_source": "transcript"}
    first = api.http.post("/api/v3/turn", json=body, headers=headers).json()
    assert first["vehicle"]["temperature_c"] == 24 and first["vehicle"]["revision"] == 1
    assert api.http.post("/api/v3/turn", json=body, headers=headers).json() == first
    assert api.http.post("/api/v3/turn", json=dict(body, query="再低两度"), headers=headers).status_code == 409
    assert api.snapshot()["vehicle"]["revision"] == 1
    assert len(api.runtime.ledger.path.read_text(encoding="utf-8").splitlines()) == 1


def test_cancelled_handler_has_no_commit(api, monkeypatch):
    task = api.pending()
    cmd = TaskCommand(session_id=api.sid, **api.command(task))
    execute = api.runtime.executor.execute

    async def interrupted(*args, **kwargs):
        await execute(*args, **kwargs)
        raise asyncio.CancelledError

    monkeypatch.setattr(api.runtime.executor, "execute", interrupted)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(api.hub.dispatch(UUID(api.sid), api.token, cmd))
    assert api.snapshot()["vehicle"]["revision"] == 0
    assert api.post("commands", api.command(task, "cancel"))["tasks"][0]["state"] == "cancelled"


def test_expiration_during_handler(api, monkeypatch):
    task = api.pending()
    execute = api.runtime.executor.execute

    async def delayed(*args, **kwargs):
        outcomes = await execute(*args, **kwargs)
        api.hub.clock = lambda: NOW + timedelta(seconds=31)
        return outcomes

    monkeypatch.setattr(api.runtime.executor, "execute", delayed)
    result = api.post("commands", api.command(task))
    assert result["tasks"][0]["state"] == "failed"
    assert result["vehicle"]["revision"] == 0 and not result["traces"][-1]["operations"]
    assert result["traces"][-1]["outcomes"][0]["code"] == "deadline"


def test_multi_rule_single_read_and_exclusive_commit(api):
    for _ in range(2):
        api.post("rules", api.rule())
    snapshot = api.post("events", api.event())
    assert len(snapshot["traces"][-1]["outcomes"]) == 1
    one, two = snapshot["tasks"]
    result = api.post("commands", api.command(one))
    assert [t["state"] for t in result["tasks"]] == ["completed", "expired"]
    assert api.post("commands", api.command(two), 409)["detail"] == "stale_state"
