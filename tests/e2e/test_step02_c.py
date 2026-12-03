"""C boundary regressions using the assembled A HTTP paths and real B services."""
import asyncio
import io
import json
from pathlib import Path
import subprocess
import sys
import wave
from uuid import uuid4

import httpx
import pytest
from starlette.testclient import TestClient

from backend.api.v2_ports import PortError
from backend.speech.asr import SpeechAdapter, verify_recording
from backend.speech.provider import OpenAITranscriber, Transcription
from contracts.v2.core import DomainProfile
from contracts.v2.events import AudioUpload, CancelRecording
from evaluation_adapter.adapter import workbench
from evaluation_adapter.entrypoint import JsonlSession, configuration


def local_client(*, speech=None):
    config = configuration("dev", DomainProfile.BASE3)
    return TestClient(workbench(config, speech=speech), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)), config


def test_reset_and_query_are_isolated_and_preserve_usage():
    host, config = local_client()
    with host as client:
        adapter = JsonlSession(client, config.profile)
        session = str(uuid4())
        first = adapter.submit({"action": "reset", "session": session})
        turn = adapter.submit({"query": "将主驾驶空调调到25度", "session": session})
        assert turn.actual_calls[0].outcome.result.state.driver_temperature_c == 25
        assert turn.actual_calls[0].outcome.result.state.stream_id == first.state.stream_id
        assert turn.llm_calls > 0 and turn.input_tokens is None and not turn.usage_complete
        relative = adapter.submit({"query": "再低两度", "session": session})
        assert relative.actual_calls[0].outcome.result.state.driver_temperature_c == 23
        assert relative.llm_calls == relative.input_tokens == relative.output_tokens == 0
        assert client.get("/api/v2/vehicle/state").json()["version"] == 0
        reset = adapter.submit({"action": "reset", "session": session})
        assert reset.state.version == 0 and reset.state.stream_id != first.state.stream_id
        assert adapter.submit({"query": "再低两度", "session": session}).status == "clarify"
        with pytest.raises(ValueError, match="server-provisioned"):
            adapter.submit({"query": "你好", "session": str(uuid4()), "sandbox": reset.sandbox.model_dump(mode="json")})


@pytest.mark.parametrize("kind, code", [
    ("tool_failure", "tool_failure"), ("model_timeout", "model_timeout"), ("model_error", "model_error"),
])
def test_faults_record_attempts_and_preserve_global_vehicle(kind, code):
    host, config = local_client()
    with host as client:
        adapter = JsonlSession(client, config.profile)
        fault = {"kind": kind}
        if kind == "tool_failure":
            fault["tool_id"] = "set_driver_temperature"
        result = adapter.submit({"query": "将主驾驶空调调到25度，并播放媒体", "fault": fault})
        assert result.status == "failed" and result.error.code == code
        if kind == "tool_failure":
            assert [call.call.name for call in result.actual_calls] == ["set_driver_temperature"]
            assert [outcome.status for outcome in result.execution.outcomes] == ["failed", "dependency_failed"]
        else:
            assert not result.actual_calls and result.llm_calls == 0
        assert client.get("/api/v2/vehicle/state").json()["version"] == 0


def test_cli_preserves_jsonl_after_an_invalid_line():
    command = [sys.executable, "-m", "evaluation_adapter.entrypoint", "--profile", "dev"]
    result = subprocess.run(command, capture_output=True, text=True, check=False,
                            input='{"action":"reset"}\n{"action":"reset","action":"query"}\n{"query":"你好"}\n')
    assert result.returncode == 1
    reset, failed, answer = map(json.loads, result.stdout.splitlines())
    assert reset["action"] == "reset"
    assert failed["line"] == 2 and answer["status"] == "success"


def pcm(seconds=1):
    result = io.BytesIO()
    with wave.open(result, "wb") as file:
        file.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        file.writeframes(bytes(seconds * 16000 * 2))
    return result.getvalue()


def metadata(audio, duration=1000):
    return AudioUpload(session_id=uuid4(), recording_id=uuid4(), mime_type="audio/wav",
                       size_bytes=len(audio), duration_ms=duration)


def test_measures_audio_before_using_provider():
    audio = pcm()
    asyncio.run(verify_recording(metadata(audio), audio))
    with pytest.raises(PortError) as error:
        audio = pcm(31)
        asyncio.run(verify_recording(metadata(audio), audio))
    assert error.value.status == 413
    with pytest.raises(PortError) as invalid:
        asyncio.run(verify_recording(metadata(b"invalid"), b"invalid"))
    assert invalid.value.status == 400


def test_asr_http_fixture_and_same_runtime_edited_transcript():
    def provider(request):
        assert request.url.path == "/v1/audio/transcriptions"
        assert b"RIFF" in request.content and "authorization" in request.headers
        return httpx.Response(200, json={"text": "将主驾驶空调调到25度"})

    audio = pcm()
    upload = metadata(audio)
    client = httpx.AsyncClient(transport=httpx.MockTransport(provider))
    speech = SpeechAdapter(OpenAITranscriber(client, "test-only"))
    host, _ = local_client(speech=speech.ingress())
    try:
        with host as web:
            answer = web.post("/api/v2/speech/transcriptions", files={
                "metadata": (None, upload.model_dump_json()), "audio": ("recording.wav", audio, "audio/wav"),
            })
            assert answer.status_code == 200, answer.text
            result = answer.json()
            assert result["status"] == "final" and result["confidence"] is None
            reply = web.post("/api/v2/chat", json={
                "request_id": str(uuid4()), "session_id": str(upload.session_id),
                "query": result["text"].replace("25", "24"), "input_source": "edited_transcript",
                "recording_id": result["recording_id"],
            }).json()
            assert reply["status"] == "success" and reply["speech"]["spoken_text"]
            assert web.get("/api/v2/vehicle/state").json()["driver_temperature_c"] == 24
    finally:
        asyncio.run(client.aclose())


def test_asr_low_confidence_and_cancellation():
    async def scenario():
        class FixtureProvider:
            async def transcribe(self, _request, _audio):
                await asyncio.sleep(0)
                return Transcription("请核对", confidence=0.4)

        speech = SpeechAdapter(FixtureProvider())
        audio = pcm()
        recording = metadata(audio)
        result = await speech.transcribe(recording, audio)
        assert result.status == "low_confidence" and result.text == "请核对"
        recording = metadata(audio)
        task = asyncio.create_task(speech.transcribe(recording, audio))
        await asyncio.sleep(0)
        scope = CancelRecording(session_id=recording.session_id, recording_id=recording.recording_id)
        cancelled = await speech.cancel(scope)
        assert await task == cancelled and cancelled.status == "cancelled"

    asyncio.run(scenario())


@pytest.mark.parametrize(("limit", "fault", "outcomes", "version"), [
    (40, False, ["succeeded", "succeeded"], 1),
    (0, False, ["succeeded", "condition_false"], 0),
    (40, True, ["failed", "dependency_failed"], 0),
])
def test_fixture_model_plan_runs_real_weather_and_guard(monkeypatch, limit, fault, outcomes, version):
    from backend.providers.v2 import Completion, MockCompletion
    from contracts.v2.usage import ModelMessage, ModelToolInvocation

    weather, temperature = str(uuid4()), str(uuid4())
    steps = [
        {"call": {"call_id": weather, "name": "get_weather",
                  "arguments": {"location": {"kind": "address", "text": "测试起点"}}}},
        {"call": {"call_id": temperature, "name": "set_driver_temperature", "arguments": {"temperature_c": 25}},
         "depends_on": [weather],
         "condition": {"kind": "weather_temperature_c", "source_call_id": weather, "operator": "lt", "value": limit}},
    ]

    async def propose(_provider, messages, _tools, _usage):
        if messages[-1].role == "user":
            invocation = ModelToolInvocation(tool_id="submit_execution_plan", tool_call_id="fixture_plan",
                                             arguments=json.dumps({"steps": steps}))
            return Completion(ModelMessage(role="assistant", content=None, tool_calls=(invocation,)))
        return Completion(ModelMessage(role="assistant", content="收到工具结果。"))

    monkeypatch.setattr(MockCompletion, "complete", propose)
    host, config = local_client()
    with host as client:
        adapter = JsonlSession(client, config.profile)
        row = {"query": "查天气后按条件调温"}
        if fault:
            row["fault"] = {"kind": "tool_failure", "tool_id": "get_weather"}
        result = adapter.submit(row)
        assert [item.status for item in result.execution.outcomes] == outcomes
        if not fault:
            assert result.actual_calls[0].outcome.result.provenance.source == "fixture"
            assert client.get("/api/v2/vehicle/state").json()["version"] == version
