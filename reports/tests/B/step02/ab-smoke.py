"""Run from a temporary merge tree containing the unmodified A and B implementations."""
from contextlib import asynccontextmanager
from functools import partial
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.agent.runtime_v2 import Principal, RuntimePorts
from backend.agent.scheduling_v2 import ExecutionBindings
from backend.api.v2_ports import V2Ports
from backend.bootstrap_v2 import RuntimeConfigV2
from backend.main import create_app
from backend.providers.config import ModelConfig
from backend.providers.v2 import GatewaySettings
from backend.security.secure_executor_v2 import DriveGuardV2
from backend.services.maps import TravelServices
from backend.services.music import MusicService
from backend.services.music_catalog import SyntheticMusicProvider
from backend.tools.registry_v2 import Step2Registry
from contracts.v2.core import ExecutionProfile
from contracts.v2.schemas import ChatRequest
from contracts.v2.tools import ExecutionPlan


@asynccontextmanager
async def smoke_ports(legacy, profile):
    music = MusicService(SyntheticMusicProvider())
    registry = Step2Registry(travel=TravelServices(), fixture_music=music)
    simulator = legacy.simulator

    def bind(session_id, location):
        return ExecutionBindings(
            executor=DriveGuardV2(simulator, registry, profile=profile, session_id=session_id, location=location),
            vehicle=simulator,
        )

    yield V2Ports(runtime=RuntimePorts(registry, bind), vehicle=simulator, vehicle_updates=simulator.subscribe_v2)


profile = ExecutionProfile(
    mode="dev", domain_profile="step2_extension", model_backend="mock", business_backend="fixture", map_tiles="synthetic",
)
app = create_app(
    ModelConfig(), v2=RuntimeConfigV2(profile, GatewaySettings("mock", "drivemind-v2-mock")), v2_ports=smoke_ports,
)
with TestClient(app, base_url="http://127.0.0.1") as client:
    session = uuid4()
    initial = client.get("/api/v2/vehicle/state")
    initial.raise_for_status()
    stream = initial.json()["stream_id"]
    assert initial.json()["version"] == 0
    absolute = client.post("/api/v2/chat", json={
        "request_id": str(uuid4()), "session_id": str(session), "input_source": "text", "query": "将主驾驶空调调到25度",
    })
    absolute.raise_for_status()
    assert absolute.json()["execution"]["outcomes"][0]["result"]["state"]["driver_temperature_c"] == 25
    relative = client.post("/api/v2/chat", json={
        "request_id": str(uuid4()), "session_id": str(session), "input_source": "text", "query": "再低两度",
    })
    relative.raise_for_status()
    rv = relative.json()["execution"]["outcomes"][0]
    assert rv["status"] == "succeeded" and rv["result"]["state"]["driver_temperature_c"] == 23
    assert rv["result"]["state"]["version"] == 2 and rv["result"]["state"]["stream_id"] == stream
    assert client.get("/api/v1/vehicle/state").json()["driver_temperature_c"] == 23
    print("PASS A HTTP/Runtime + B Guard/Simulator: 25 C -> 23 C, v1/v2 share authority.")

    plan = ExecutionPlan.model_validate({"steps": [{"call": {
        "call_id": uuid4(), "name": name, "arguments": arguments,
    }} for name, arguments in (
        ("get_weather", {"location": {"kind": "address", "text": "测试起点"}}),
        ("set_defog", {"enabled": True}),
        ("plan_route", {
            "origin": {"kind": "address", "text": "测试起点"},
            "destination": {"kind": "address", "text": "测试终点"},
        }),
    )]})
    request = ChatRequest(request_id=uuid4(), session_id=session, query="受控业务计划", input_source="text")
    result = client.portal.call(partial(app.state.v2.runtime.run, request, Principal(), submitted_plan=plan)).response
    weather, defog, route = result.execution.outcomes
    assert weather.result.provenance.source == "fixture"
    assert defog.result.state.defog_on and defog.result.state.version == 3
    assert route.result.routes[0].provenance.source == "fixture"
    assert route.result.routes[0].geometry
    history = client.get("/api/v2/vehicle/history", params={"stream_id": stream, "after_version": 0})
    history.raise_for_status()
    assert [item["tool_id"] for item in history.json()["operations"]] == [
        "set_driver_temperature", "set_driver_temperature", "set_defog",
    ]
    print("PASS A submitted plan + B: fixture weather and route, defog, consecutive real vehicle history.")
