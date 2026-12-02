"""Run with the combined A+B tree as cwd: .venv/bin/python - < merged-smoke.py."""
from dataclasses import replace
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.agent.runtime import AgentRuntime
from backend.context.manager import RequestContext
from backend.main import create_app
from backend.providers.config import ModelConfig
from backend.security.secure_executor import DriveGuard

app = create_app(ModelConfig())
with TestClient(app, base_url="http://127.0.0.1") as client:
    session = str(uuid4())

    def chat(message, session_id=None):
        response = client.post("/api/v1/chat", json={"session_id": session_id or session, "message": message})
        response.raise_for_status()
        return response.json()

    def state():
        response = client.get("/api/v1/vehicle/state")
        response.raise_for_status()
        return response.json()

    tools = client.get("/api/v1/tools")
    tools.raise_for_status()
    assert {spec["name"] for spec in tools.json()} == {
        "get_vehicle_state", "set_driver_temperature", "set_media_playback", "set_passenger_temperature",
        "set_fan_level", "set_driver_seat_heating", "set_ambient_light", "set_media_volume",
    }
    print("Real API exposes the eight frozen tools.")

    before = state()
    outcome = chat("将主驾驶空调调到26度，并将副驾驶空调调到100度，并播放媒体")
    assert outcome["status"] == "partial" and not outcome["success"]
    assert [step["status"] for step in outcome["outcomes"]] == ["succeeded", "failed", "skipped"]
    assert outcome["error"]["code"] == "invalid_arguments"
    assert outcome["outcomes"][2]["error"]["code"] == "prior_step_failed"
    assert state()["version"] == before["version"] + 1
    assert state()["driver_temperature_c"] == 26
    assert state()["passenger_temperature_c"] == before["passenger_temperature_c"]
    assert state()["media_playing"] == before["media_playing"]
    print("Real cross-domain partial plan commits step 1, rejects step 2, skips step 3.")

    before = state()
    outcome = chat("将副驾驶空调调到24度，将风量调到4档，将主驾驶座椅加热调到2档，打开氛围灯，将媒体音量调到55")
    assert outcome["status"] == "success"
    assert [step["result"]["state"]["version"] for step in outcome["outcomes"]] == list(
        range(before["version"] + 1, before["version"] + 6),
    )
    current = state()
    assert (
        current["passenger_temperature_c"], current["fan_level"], current["driver_seat_heating_level"],
        current["ambient_light_on"], current["media_volume"],
    ) == (24, 4, 2, True, 55)
    print("Real Mock plan executes the five new handlers with separate versions.")

    blocked = chat("再低两度")
    assert blocked["error"]["code"] == "relative_execution_unavailable"
    assert state() == current
    print("Default A bootstrap still blocks relative writes, leaving the state unchanged.")

    services = app.state.services
    runtime = AgentRuntime(
        RequestContext(), services.gateway, services.registry,
        DriveGuard(services.registry, services.simulator._transaction), services.traces,
        vehicle=services.simulator, relative_execution_enabled=True,
    )
    app.state.services = replace(services, runtime=runtime)
    assert chat("将主驾驶空调调到25度")["success"]
    before = state()
    fixed = chat("再低两度")
    assert fixed["success"] and fixed["tool_result"]["state"]["driver_temperature_c"] == 23
    assert state()["version"] == before["version"] + 1
    before = state()
    unrelated = chat("再低两度", session_id=str(uuid4()))
    assert unrelated["status"] == "clarify" and state() == before
    print("Opt-in harness with real Runtime and DriveGuard passes 25 -> 23 and isolates session memory.")
