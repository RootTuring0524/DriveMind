import asyncio
import io
import json
import wave
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.api.v2_ports import SandboxInstance, SpeechIngress, V2Ports
from backend.bootstrap_v2 import RuntimeConfigV2
from backend.main import create_app
from backend.providers.config import ModelConfig
from backend.providers.v2 import GatewaySettings, MockCompletion
from contracts.v2.core import DomainProfile
from contracts.v2.events import SpeechEvent, VehicleEvent
from contracts.v2.music import MusicDispatch, MusicPlayerState
from tests.v2_support import ScriptedCompletion, VehicleDouble, assistant, chat, dev, fixture, make_runtime, now


def client(ports=None):
    config = RuntimeConfigV2(dev(DomainProfile.BASE3), GatewaySettings("mock", "fixture", retries=0))
    return TestClient(create_app(ModelConfig(), v2=config, v2_ports=ports), base_url="http://127.0.0.1")


def test_v2_is_opt_in_and_unconnected_ports_advertise_unavailability():
    routes = create_app().openapi()["paths"]
    assert "/api/v2/chat" not in routes
    with client() as web:
        response = web.post("/api/v2/chat", json=chat().model_dump(mode="json"))
        assert response.status_code == 200 and response.json()["status"] == "success"
        assert web.get("/api/v2/vehicle/state").json()["code"] == "tool_unavailable"
        assert web.get("/api/v2/vehicle/state").status_code == 503
        assert web.get("/api/v1/health").json()["version"] == "0.2.0"
        assert web.post("/api/v2/chat", json={}).json()["code"] == "invalid_arguments"
        assert web.post("/api/v2/chat", json=chat().model_dump(mode="json"),
                        headers={"Origin": "https://foreign.invalid"}).status_code == 403


def test_v2_vehicle_ws_reconnect_live_updates_and_history_adapter_are_consistent():
    vehicle = VehicleDouble()
    events = set()

    @asynccontextmanager
    async def updates():
        queue = asyncio.Queue()
        events.add(queue)
        try:
            yield queue
        finally:
            events.remove(queue)

    ports = V2Ports(vehicle=vehicle, vehicle_updates=updates)
    with client(ports) as web:
        snapshot = web.get("/api/v2/vehicle/state").json()
        cursor = {"stream_id": snapshot["stream_id"], "version": snapshot["version"]}
        assert web.get("/api/v2/vehicle/history", params={"stream_id": str(uuid4()), "after_version": 0}).status_code == 409
        with web.websocket_connect("ws://127.0.0.1/ws/v2/events") as socket:
            initial = socket.receive_json()
            assert initial["reason"] == "initial" and initial["state"] == snapshot
            socket.send_json({"type": "vehicle_subscribe", "after": cursor})
            assert socket.receive_json()["reason"] == "reconnect"

            async def publish():
                stale = VehicleEvent(type="vehicle_state", reason="update", timestamp=now(), state=vehicle.current.model_copy(
                    update={"stream_id": uuid4(), "version": 2},
                ))
                vehicle.current = vehicle.current.model_copy(update={"version": 1, "timestamp": now()})
                latest = VehicleEvent(type="vehicle_state", reason="update", timestamp=now(), state=vehicle.current)
                for queue in events:
                    queue.put_nowait(stale)
                    queue.put_nowait(latest)

            web.portal.call(publish)
            assert socket.receive_json()["state"]["version"] == 1
        assert not events


def test_v2_ui_events_are_scoped_and_outcomes_describe_same_result():
    vehicle = VehicleDouble()
    response = assistant(("get_weather", {"location": {"kind": "current_location"}}))
    provider = ScriptedCompletion(response, assistant())
    ports = V2Ports(runtime=make_runtime(provider, vehicle, ("get_weather",)).ports)
    request = chat()
    with client(ports) as web:
        web.app.state.v2.runtime.model.provider = provider
        with web.websocket_connect(f"ws://127.0.0.1/ws/v2/events?session_id={request.session_id}") as socket:
            result = web.post("/api/v2/chat", json=request.model_dump(mode="json")).json()
            assert result["execution"]["outcomes"][0]["status"] == "succeeded"
            event = socket.receive_json()
            assert event["result_set"]["session_id"] == str(request.session_id)
            assert event["result_set"]["visible"][0]["entity_id"] == result["execution"]["outcomes"][0]["result"]["entity_id"]
        with web.websocket_connect(f"ws://127.0.0.1/ws/v2/events?session_id={uuid4()}") as foreign:
            foreign.send_json({"type": "music_subscribe", "session_id": str(request.session_id), "player_id": str(uuid4())})
            with pytest.raises(WebSocketDisconnect) as closed:
                foreign.receive_json()
            assert closed.value.code == 1008


@pytest.mark.parametrize("fault", ["tool_failure", "model_timeout", "model_error"])
def test_v2_evaluation_sandbox_uses_same_runtime_and_isolates_faults_and_reset(fault):
    main_vehicle = VehicleDouble()
    session = uuid4()
    allocated = []

    async def allocate(_scope, initial):
        vehicle = VehicleDouble(initial)
        allocated.append(vehicle)
        provider = ScriptedCompletion(
            assistant(("get_weather", {"location": {"kind": "current_location"}})), assistant(),
        )
        runtime = make_runtime(provider, vehicle, ("get_weather",), profile=dev(DomainProfile.BASE3))
        return SandboxInstance(runtime, vehicle)

    with client(V2Ports(vehicle=main_vehicle, sandbox_factory=allocate)) as web:
        provision = web.app.state.v2.evaluation.provision
        scope = web.portal.call(provision, session)
        body = {
            **chat(session_id=session).model_dump(mode="json"), "action": "query", "profile": "dev", "domain_profile": "base3",
            "sandbox": scope.model_dump(mode="json"), "fault": {"kind": fault},
        }
        if fault == "tool_failure":
            body["fault"]["tool_id"] = "get_weather"
        output = web.post("/api/v2/evaluation", json=body)
        assert output.status_code == 200
        result = output.json()
        assert result["error"]["code"] == fault
        assert len(result["actual_calls"]) == int(fault == "tool_failure")
        assert result["llm_calls"] == (2 if fault == "tool_failure" else 0)
        assert not main_vehicle.calls and not allocated[0].calls
        fake = {**body, "session_id": str(uuid4())}
        assert web.post("/api/v2/evaluation", json=fake).status_code == 400
        reset = {
            "action": "reset", "profile": "dev", "domain_profile": "base3", "sandbox": scope.model_dump(mode="json"),
            "request_id": str(uuid4()), "initial_state": fixture("vehicle_review")["initial_state"],
        }
        reinitialized = web.post("/api/v2/evaluation", json=reset)
        assert reinitialized.status_code == 200 and reinitialized.json()["state"]["version"] == 0
        assert reinitialized.json()["state"]["stream_id"] != str(allocated[0].current.stream_id)
        assert main_vehicle.current.version == 0


def test_sandbox_factory_must_not_reuse_live_vehicle_state():
    sim = VehicleDouble()

    async def allocate(_scope, _initial):
        return SandboxInstance(make_runtime(MockCompletion(), profile=dev(DomainProfile.BASE3)), sim)

    with client(V2Ports(vehicle=sim, sandbox_factory=allocate)) as web:
        from backend.api.v2_ports import PortError
        with pytest.raises(PortError, match="tool_unavailable"):
            web.portal.call(web.app.state.v2.evaluation.provision, uuid4())


class SpeechDouble:
    def __init__(self):
        self.verified = []
        self.transcribed = []
        self.receipts = []

    async def verify(self, metadata, audio):
        with wave.open(io.BytesIO(audio), "rb") as recording:
            actual_ms = recording.getnframes() * 1000 // recording.getframerate()
        assert metadata.duration_ms == actual_ms
        self.verified.append((metadata.session_id, metadata.recording_id))

    async def transcribe(self, request, audio):
        identity = (request.session_id, request.recording_id)
        assert identity in self.verified
        self.transcribed.append(identity)
        return SpeechEvent(type="speech_transcript", session_id=request.session_id,
                           recording_id=request.recording_id, sequence=1, timestamp=now(),
                           status="final", text="合成测试录音", confidence=1.0)

    async def cancel(self, request):
        return SpeechEvent(type="speech_transcript", session_id=request.session_id,
                           recording_id=request.recording_id, sequence=2, timestamp=now(), status="cancelled")

    async def control_playback(self, request):
        self.receipts.append(request)

    async def record_playback(self, receipt):
        self.receipts.append(receipt)


def test_preserves_voice_verification_cancellation_and_same_runtime():
    service = SpeechDouble()
    stream = io.BytesIO()
    with wave.open(stream, "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\0" * 1600)
    blob = stream.getvalue()
    session, record = str(uuid4()), str(uuid4())
    metadata = {"recording_id": record, "session_id": session, "mime_type": "audio/wav",
                "size_bytes": len(blob), "duration_ms": 100}
    with client(V2Ports(speech=SpeechIngress(service, service.verify))) as web:
        def post(data):
            return web.post("/api/v2/speech/transcriptions", files={
                "metadata": (None, json.dumps(data), "application/json"), "audio": ("fixture.wav", blob, "audio/wav"),
            })

        too_short = post(dict(metadata, size_bytes=len(blob) - 1))
        assert too_short.status_code == 400 and not service.transcribed
        result = post(metadata)
        assert result.status_code == 200 and result.json()["status"] == "final"
        edited = {**chat().model_dump(mode="json"), "session_id": session, "recording_id": record,
                  "input_source": "edited_transcript", "query": result.json()["text"]}
        response = web.post("/api/v2/chat", json=edited).json()
        assert response["speech"]["spoken_text"] == response["reply"]
        stopped = web.post("/api/v2/speech/playback/control", json={
            "session_id": session, "playback_id": response["speech"]["playback_id"], "action": "stop",
        })
        assert stopped.status_code == 204
        cancel = web.post("/api/v2/speech/transcriptions/cancel", json={"session_id": session, "recording_id": record})
        assert cancel.status_code == 200 and cancel.json()["status"] == "cancelled"


def test_music_http_is_pending_and_ws_publishes_real_adapter_acknowledgement():
    fixtures = fixture("music_review")
    dispatch = MusicDispatch.model_validate(fixtures["dispatch"])
    state = MusicPlayerState.model_validate(fixtures["playing_state"])
    sim = VehicleDouble()
    sim.results["control_music"] = dispatch
    ports = make_runtime(ScriptedCompletion(), sim, ("control_music",)).ports
    subscriptions = []

    class MusicDouble:
        async def record_receipt(self, receipt):
            receipt.validate_dispatch(dispatch)
            return state

        async def state(self, session_id):
            return state

    async def subscribe(session, player):
        subscriptions.append((session, player))

    async def asset(session, asset_id):
        return ("audio/wav", b"synthetic") if session == dispatch.session_id and asset_id == "synthetic_tone" else None

    with client(V2Ports(runtime=ports, music=MusicDouble(), bind_player=subscribe, music_asset=asset)) as web:
        session = str(dispatch.session_id)
        control = {"request_id": str(uuid4()), "session_id": session, "command": {"action": "play"}}
        result = web.post("/api/v2/music/control", json=control)
        assert result.status_code == 202 and result.json()["status"] == "pending"
        assert len(sim.calls) == 1 and sim.calls[0].proposal.name == "control_music"
        with web.websocket_connect(f"ws://127.0.0.1/ws/v2/events?session_id={session}") as socket:
            socket.send_json({"type": "music_subscribe", "session_id": session, "player_id": str(dispatch.target.player_id)})
            socket.send_json(fixtures["started"])
            observed = socket.receive_json()
            assert observed["status"] == "playing" and observed["last_receipt"]["target"]["track_id"] == "song_demo"
        assert subscriptions == [(dispatch.session_id, dispatch.target.player_id)]
        assert web.get("/api/v2/music/assets/synthetic_tone", params={"session_id": session}).status_code == 200
        assert web.get("/api/v2/music/assets/synthetic_tone", params={"session_id": str(uuid4())}).status_code == 404


def test_application_extension_uses_same_lifespan_and_releases_ports():
    calls = []

    @asynccontextmanager
    async def provider(legacy, profile):
        calls.append((legacy, profile))
        try:
            yield V2Ports()
        finally:
            calls.append("closed")

    with client(provider) as web:
        assert calls == [(web.app.state.services, web.app.state.v2.runtime.profile)]
        request = {**chat().model_dump(mode="json"), "action": "query", "profile": "live", "domain_profile": "base3"}
        assert web.post("/api/v2/evaluation", json=request).status_code == 403
    assert calls[-1] == "closed"
