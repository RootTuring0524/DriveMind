"""Recovery via fresh OS processes; all business data is local and simulated."""
import hmac
import json
import subprocess
import sys

import pytest

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.core.scenarios import ScenarioError

DRIVER = """
def make(path):
    runtime = create_runtime(Settings(ledger_path=Path(path), catalog="all10"))
    return runtime, TestClient(create_app(runtime), base_url="http://127.0.0.1")
"""
BOOTSTRAP = """
import json, sys, os
from pathlib import Path
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from fastapi.testclient import TestClient
from drivemind.api import create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
""" + DRIVER

CHILD = BOOTSTRAP + """
path, stage = sys.argv[1:]
r, c = make(path)
inp = json.load(sys.stdin)
if stage == "create":
    access = c.post("/api/v4/cockpit/sessions").json()
    sid = access["snapshot"]["session_id"]
    headers = {"X-Scenario-Token": access["token"]}
    capability = c.post("/api/v4/profiles/enroll", headers=headers,
                        json={"session_id": sid, "speaker": "driver"}).json()["recovery_key"]
    assert c.post("/api/v4/preferences", headers=headers, json={
        "session_id": sid, "speaker": "driver", "operation": "save",
        "values": {"music_genre": "jazz"}}).status_code == 200
    turn = c.post("/api/v3/turn", headers=headers, json={"session_id": sid, "query": "音量调到40"})
    assert turn.json()["vehicle"]["volume"] == 40
    t = datetime.now(UTC)
    rule = {"rule_id": str(uuid4()), "session_id": sid, "owner": "driver",
            "all_of": [{"kind": "motion", "equals": "parked"}],
            "action": {"kind": "set_temperature", "value_c": 26},
            "expires_at": (t + timedelta(hours=1)).isoformat()}
    assert c.post("/api/v4/rules", headers=headers, json=rule).status_code == 200
    snapshot = c.post("/api/v4/events", headers=headers, json={
        "session_id": sid, "vehicle_revision": 1, "sequence": 1,
        "event_id": str(uuid4()), "kind": "telemetry",
        "telemetry": {"source": "simulator", "motion": "parked", "speed_kmh": 0,
                      "observed_at": t.isoformat()},
    }).json()
    task = snapshot["tasks"][0]
    assert task["state"] == "pending"
    print(json.dumps({"key": capability, "sid": sid, "token": access["token"],
                      "task": task, "observed_at": snapshot["latest"]["telemetry"]["observed_at"]}))
    sys.exit()
access = c.post("/api/v4/profiles/restore", json={"recovery_key": inp["key"]}).json()
sid = access["snapshot"]["session_id"]
headers = {"X-Scenario-Token": access["token"]}
if stage in ("before", "after", "no_write"):
    real = os.replace
    def replace(source, dest):
        if stage == "before":
            os._exit(31)
        if stage == "no_write":
            raise PermissionError("injected")
        real(source, dest)
        os._exit(32)
    os.replace = replace
    response = c.post("/api/v4/preferences", headers=headers, json={
        "session_id": sid, "speaker": "driver", "operation": "save",
        "values": {"music_genre": "blues"}})
    assert response.status_code == 503
    current = c.get("/api/v4/preferences", headers=headers,
                    params={"session_id": sid, "speaker": "driver"}).json()
    assert current["music_genre"] == "jazz"
    sys.exit()
task = access["snapshot"]["tasks"][0]
assert task["state"] == "paused" and task["confirmation"] is None
assert task["task_id"] == inp["task"]["task_id"]
assert task["recovery"]["previous_state"] == "pending"
assert task["recovery"]["source_session"] == inp["sid"]
assert access["snapshot"]["vehicle"]["volume"] == 30
assert access["snapshot"]["telemetry"] is None
assert c.get(f"/api/v4/profiles/{sid}/history", headers={"X-Scenario-Token": inp["token"]}).status_code == 403
assert c.get(f"/api/v4/profiles/{inp['sid']}/history", headers=headers).status_code == 403
assert c.get("/api/v4/preferences", headers=headers, params={"session_id": sid, "speaker": "passenger"}).status_code == 403
assert c.post("/api/v4/profiles/restore", json={"recovery_key": "X" * 43}).status_code == 403
assert c.post("/api/v4/profiles/restore", json={"recovery_key": "short-invalid-input"}).json() == {
    "detail": "invalid_recovery_request"}
cmd = {"session_id": sid, "request_id": str(uuid4()), "task_id": task["task_id"],
       "version": task["version"]}
assert c.post("/api/v4/commands", headers=headers, json=cmd | {
    "decision": "confirm", "confirmation_id": inp["task"]["confirmation"]["confirmation_id"]}).status_code == 409
assert c.post("/api/v4/commands", headers=headers, json=cmd | {"decision": "resume"}).json()["detail"] == "fresh_facts_required"
history = c.get(f"/api/v4/profiles/{sid}/history", headers=headers).json()
assert history["current_observations"] is False
assert history["archive"]["observations"][0]["telemetry"]["observed_at"] == inp["observed_at"]
assert len(history["archive"]["summaries"]) == 1
assert inp["task"]["confirmation"]["confirmation_id"] not in json.dumps(history)
def observation(sequence):
    return {"session_id": sid, "vehicle_revision": 0, "sequence": sequence,
            "event_id": str(uuid4()), "kind": "telemetry",
            "telemetry": {"source": "simulator", "motion": "parked", "speed_kmh": 0,
                          "observed_at": datetime.now(UTC).isoformat()}}
assert c.post("/api/v4/events", headers=headers, json=observation(1)).status_code == 200
resume = c.post("/api/v4/commands", headers=headers, json=cmd | {
    "request_id": str(uuid4()), "decision": "resume"}).json()
assert resume["tasks"][0]["state"] == "active"
fresh = c.post("/api/v4/events", headers=headers, json=observation(2)).json()["tasks"][0]
assert fresh["state"] == "pending"
assert fresh["confirmation"]["confirmation_id"] != inp["task"]["confirmation"]["confirmation_id"]
confirmed = cmd | {"request_id": str(uuid4()), "decision": "confirm", "version": fresh["version"],
                   "confirmation_id": fresh["confirmation"]["confirmation_id"]}
for _ in range(2):
    snapshot = c.post("/api/v4/commands", headers=headers, json=confirmed).json()
    assert snapshot["vehicle"]["revision"] == 1 and snapshot["vehicle"]["temperature_c"] == 26
    assert snapshot["tasks"][0]["state"] == "completed"
print(c.get("/api/v4/preferences", headers=headers, params={"session_id": sid, "speaker": "driver"}).json()["music_genre"])
"""


def process(path, stage, data=None):
    return subprocess.run([sys.executable, "-c", CHILD, str(path), stage], input=json.dumps(data),
                          capture_output=True, text=True, check=False, timeout=20)


@pytest.mark.parametrize("fault,exit_code,preference", [
    ("before", 31, "jazz"), ("after", 32, "blues"), ("no_write", 0, "jazz"),
])
def test_process_restart_and_commit_boundary(tmp_path, fault, exit_code, preference):
    root = tmp_path / "恢复" / "turns.jsonl"
    root.parent.mkdir()
    setup = process(root, "create")
    assert setup.returncode == 0, setup.stderr
    data = json.loads(setup.stdout)
    halted = process(root, fault, data)
    assert halted.returncode == exit_code, halted.stderr
    result = process(root, "verify", data)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == preference


@pytest.mark.parametrize("damage", ["partial", "duplicated", "bad_hmac", "client_signed", "unknown_schema"])
def test_invalid_journal_refuses_recovery(tmp_path, damage):
    root = tmp_path / "turns.jsonl"
    setup = process(root, "create")
    assert setup.returncode == 0, setup.stderr
    data = json.loads(setup.stdout)
    journal, = (tmp_path / "turns.jsonl.profiles").glob("*.jsonl")
    raw = journal.read_bytes()
    if damage == "partial":
        raw = raw.splitlines()[0] + b"\n"
    elif damage == "duplicated":
        raw += raw
    elif damage == "bad_hmac":
        raw = raw.replace(b'"music_genre":"jazz"', b'"music_genre":"blues"')
    else:
        prepared = json.loads(raw.splitlines()[0])
        if damage == "client_signed":
            secret = data["key"].encode()
            prepared["archive"]["speaker"] = "passenger"
        else:
            secret = journal.with_name("signing.key").read_bytes()
            prepared["schema"] = 999
        row = json.dumps(prepared, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
        stamp = hmac.digest(secret, journal.stem.encode() + b"\x00" + row, "sha256").hex()
        raw = row + b"\n" + json.dumps({"kind": "committed", "mac": stamp}).encode() + b"\n"
    journal.write_bytes(raw)
    runtime = create_runtime(Settings(ledger_path=root))
    expected = "archive_incompatible" if damage == "unknown_schema" else "archive_invalid"
    with pytest.raises(ScenarioError, match=expected):
        runtime.scenarios.restore(data["key"])
    assert not runtime.sessions
