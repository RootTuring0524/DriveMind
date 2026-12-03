"""Vendor fixtures and real HTTP/WebSocket boundaries for C's speech review."""

import asyncio
import io
import json
import os
import shutil
import subprocess
import wave
from datetime import timedelta
from uuid import uuid4

import httpx
import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.api.v2_ports import PortError
from backend.speech.asr import SpeechAdapter, verify_recording
from backend.speech.config import speech_providers
from backend.speech.dashscope import ENDPOINT, CosyVoiceSynthesizer, ParaformerTranscriber, pcm_audio
from backend.speech.provider import AudioClip, OpenAITranscriber, Transcription
from contracts.schemas import utc_now
from contracts.v2.core import DomainProfile
from contracts.v2.events import AudioUpload, CancelRecording, PlaybackControl, PlaybackReceipt, SpokenReply
from evaluation_adapter.adapter import workbench
from evaluation_adapter.entrypoint import configuration


class SpeechSocket:
    def __init__(self, responses):
        self.responses = responses
        self.sent = []
        self.events = asyncio.Queue()
        self.closed = False
        self.connected = asyncio.Event()

    def connect(self, endpoint, **options):
        assert endpoint == ENDPOINT
        assert options["additional_headers"]["Authorization"] == "Bearer fixture-server-key"
        assert options["proxy"] is None
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        self.closed = True

    async def send(self, message):
        if isinstance(message, bytes):
            self.sent.append(message)
            return
        command = json.loads(message)
        self.sent.append(command)
        header = command["header"]
        assert header["streaming"] == "duplex"
        if header["action"] == "run-task":
            self.connected.set()
        for response in self.responses.get(header["action"], []):
            if isinstance(response, bytes):
                self.events.put_nowait(response)
            else:
                event, payload = response
                self.events.put_nowait(json.dumps({
                    "header": {"event": event, "task_id": header["task_id"]}, "payload": payload,
                }))

    async def recv(self):
        return await self.events.get()


def wav_upload():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setparams((2, 2, 8000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\x01\x00\x02\x00" * 8000)
    content = buffer.getvalue()
    return AudioUpload(session_id=uuid4(), recording_id=uuid4(), mime_type="audio/wav",
                       size_bytes=len(content), duration_ms=1000), content


def test_paraformer_uses_only_vendor_final_sentences(monkeypatch):
    async def converted(metadata, audio):
        assert metadata.mime_type == "audio/wav" and audio.startswith(b"RIFF")
        return b"\x00" * 32000

    monkeypatch.setattr("backend.speech.dashscope.pcm_audio", converted)
    def speech(text, begin, end):
        return "result-generated", {"output": {"sentence": {"text": text, "begin_time": begin, "end_time": end}}}

    async def check():
        socket = SpeechSocket({
            "run-task": [("task-started", {})],
            "finish-task": [speech("丢弃", 0, None), speech("主驾", 0, 500),
                            speech("二十四度", 500, 1000), ("task-finished", {})],
        })
        provider = ParaformerTranscriber("fixture-server-key", connector=socket.connect)
        meta, wav = wav_upload()
        await verify_recording(meta, wav)
        result = await provider.transcribe(meta, wav)
        assert result == Transcription("主驾二十四度")
        start, *chunks, finish = socket.sent
        assert start["payload"] == {
            "task_group": "audio", "task": "asr", "function": "recognition", "model": "paraformer-realtime-v2",
            "parameters": {"format": "pcm", "sample_rate": 16000}, "input": {},
        }
        assert [len(chunk) for chunk in chunks] == [12800, 12800, 6400]
        assert finish["header"]["action"] == "finish-task"
        assert socket.closed

    asyncio.run(check())


@pytest.mark.skipif(
    not (shutil.which(os.getenv("SPEECH_FFMPEG", "ffmpeg")) and shutil.which(os.getenv("SPEECH_FFPROBE", "ffprobe"))),
    reason="Real codec smoke requires operator-installed FFmpeg and FFprobe; protocol tests use an explicit PCM fixture.",
)
@pytest.mark.parametrize("container", ["wav", "webm", "ogg"])
def test_real_codec_validation_and_pcm_conversion(container):
    async def check():
        meta, wav = wav_upload()
        content = wav
        if container != "wav":
            content = subprocess.run(
                [os.getenv("SPEECH_FFMPEG", "ffmpeg"), "-v", "error", "-f", "wav", "-i", "pipe:0",
                 "-c:a", "libopus", "-f", container, "pipe:1"],
                input=wav, capture_output=True, check=True, timeout=8,
            ).stdout
        upload = meta.model_copy(update={"mime_type": f"audio/{container}", "size_bytes": len(content)})
        await verify_recording(upload, content)
        decoded = await pcm_audio(upload, content)
        assert 31_000 <= len(decoded) <= 32_000 and len(decoded) % 2 == 0

    asyncio.run(check())


def test_cosyvoice_wire_contract_and_resource_release():
    async def check():
        socket = SpeechSocket({
            "run-task": [("task-started", {})],
            "continue-task": [b"ID3fixture"],
            "finish-task": [b"audio", ("task-finished", {})],
        })
        speech = CosyVoiceSynthesizer("fixture-server-key", "cosyvoice-v1", "longxiaochun", socket.connect)
        assert await speech.synthesize("受信播报") == AudioClip(b"ID3fixtureaudio", "audio/mpeg")
        start, continuation, finish = socket.sent
        assert start["payload"] == {
            "task_group": "audio", "task": "tts", "function": "SpeechSynthesizer", "model": "cosyvoice-v1",
            "parameters": {"voice": "longxiaochun", "format": "mp3", "text_type": "PlainText", "sample_rate": 22050},
            "input": {},
        }
        assert continuation["payload"] == {"input": {"text": "受信播报"}}
        assert finish["header"]["action"] == "finish-task"
        assert socket.closed

    asyncio.run(check())


@pytest.mark.parametrize("frames", [
    [("task-failed", {"message": "provider fixture details"})],
    [b"not-mp3", ("task-finished", {})],
    [b"ID3" + b"x" * (2 * 1024 * 1024)],
])
def test_cosyvoice_rejects_vendor_failure_invalid_format_and_oversize(frames, caplog):
    async def check():
        socket = SpeechSocket({"run-task": [("task-started", {})], "finish-task": frames})
        with pytest.raises(ValueError) as raised:
            await CosyVoiceSynthesizer("fixture-server-key", connector=socket.connect).synthesize("测试")
        assert "provider fixture details" not in str(raised.value)
        assert "fixture-server-key" not in str(raised.value)
        assert "tts_result" in caplog.text
        assert "provider fixture details" not in caplog.text and "fixture-server-key" not in caplog.text
        assert socket.closed

    asyncio.run(check())


def test_independent_speech_configuration_and_no_key_fallback(monkeypatch):
    monkeypatch.setenv("SPEECH_OPENAI_API_KEY", "legacy-fixture")
    monkeypatch.setenv("SPEECH_ASR_PROVIDER", "openai")
    monkeypatch.setenv("SPEECH_ASR_API_KEY", "distinct-openai-fixture")
    monkeypatch.setenv("SPEECH_ASR_MODEL", "whisper-1")
    monkeypatch.setenv("SPEECH_TTS_PROVIDER", "dashscope")
    monkeypatch.setenv("SPEECH_TTS_API_KEY", "distinct-tts-fixture")
    monkeypatch.setenv("SPEECH_TTS_MODEL", "cosyvoice-v1")
    monkeypatch.setenv("SPEECH_TTS_VOICE", "longxiaochun")

    async def check():
        async with httpx.AsyncClient() as client:
            asr, tts = speech_providers(client)
            assert isinstance(asr, OpenAITranscriber) and asr.model == "whisper-1"
            assert isinstance(tts, CosyVoiceSynthesizer) and tts.voice == "longxiaochun"
            monkeypatch.setenv("SPEECH_TTS_API_KEY", "")
            with pytest.raises(ValueError, match="server-side DashScope key"):
                speech_providers(client)
            monkeypatch.setenv("SPEECH_ASR_PROVIDER", "disabled")
            monkeypatch.setenv("SPEECH_TTS_PROVIDER", "local")
            assert speech_providers(client) == (None, None)

    asyncio.run(check())


def test_recording_cancel_wins_even_if_provider_returns_after_task_cancel():
    class RacingASR:
        def __init__(self):
            self.started = asyncio.Event()
            self.calls = 0

        async def transcribe(self, metadata, audio):
            self.calls += 1
            self.started.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                return Transcription("late provider text")

    async def check():
        provider = RacingASR()
        ledger = SpeechAdapter(provider)
        meta, wav = wav_upload()
        submitting = asyncio.create_task(ledger.transcribe(meta, wav))
        await provider.started.wait()
        cancel = CancelRecording(session_id=meta.session_id, recording_id=meta.recording_id)
        cancelled = await ledger.cancel(cancel)
        assert cancelled.status == "cancelled" and cancelled.sequence == 0
        assert await submitting == cancelled
        assert await ledger.transcribe(meta, wav) == cancelled and provider.calls == 1
        assert not ledger.active
        await ledger.close()

    asyncio.run(check())


def test_cloud_audio_requires_registered_owner_delivery_and_valid_receipt_order():
    class TrustedSynth:
        async def synthesize(self, text):
            assert text == "来自 Runtime"
            return AudioClip(b"ID3fixture", "audio/mpeg")

    async def check():
        speech = SpeechAdapter(None, TrustedSynth())
        session, other = uuid4(), uuid4()
        reply = SpokenReply(playback_id=uuid4(), spoken_text="来自 Runtime")
        first = PlaybackReceipt(type="playback_receipt", session_id=session, playback_id=reply.playback_id,
                                sequence=0, timestamp=utc_now(), status="started")
        with pytest.raises(PortError) as forged:
            await speech.record_playback(first)
        assert forged.value.status == 403
        speech.issue_playback(session, reply)
        for operation, status in [
            (speech.synthesize_playback(other, reply.playback_id), 403),
            (speech.record_playback(first.model_copy(update={"session_id": other})), 403),
            (speech.record_playback(first), 409),
        ]:
            with pytest.raises(PortError) as error:
                await operation
            assert error.value.status == status
        assert (await speech.synthesize_playback(session, reply.playback_id)).audio == b"ID3fixture"
        with pytest.raises(PortError):
            await speech.synthesize_playback(session, reply.playback_id)
        with pytest.raises(PortError):
            await speech.record_playback(first.model_copy(update={"timestamp": utc_now() - timedelta(minutes=3)}))
        with pytest.raises(PortError):
            await speech.record_playback(first.model_copy(update={"status": "completed"}))
        await speech.record_playback(first)
        with pytest.raises(PortError):
            await speech.record_playback(first)
        completed = first.model_copy(update={"status": "completed", "sequence": 1, "timestamp": utc_now()})
        await speech.record_playback(completed)
        with pytest.raises(PortError):
            await speech.record_playback(completed.model_copy(update={"sequence": 2}))
        await speech.close()

    asyncio.run(check())


def test_interrupt_cancels_vendor_and_disallows_late_started_receipt():
    async def check():
        socket = SpeechSocket({"run-task": [("task-started", {})]})
        speech = SpeechAdapter(None, CosyVoiceSynthesizer("fixture-server-key", connector=socket.connect))
        session, playback = uuid4(), uuid4()
        speech.issue_playback(session, SpokenReply(playback_id=playback, spoken_text="测试"))
        delivery = asyncio.create_task(speech.synthesize_playback(session, playback))
        await socket.connected.wait()
        with pytest.raises(PortError) as cross_session:
            await speech.control_playback(PlaybackControl(session_id=uuid4(), playback_id=playback, action="stop"))
        assert cross_session.value.status == 403
        await speech.control_playback(PlaybackControl(session_id=session, playback_id=playback, action="interrupt"))
        with pytest.raises(PortError) as interrupted:
            await delivery
        assert interrupted.value.status == 409 and socket.closed
        receipt = PlaybackReceipt(type="playback_receipt", session_id=session, playback_id=playback,
                                  sequence=0, timestamp=utc_now(), status="started")
        with pytest.raises(PortError):
            await speech.record_playback(receipt)
        await speech.record_playback(receipt.model_copy(update={"status": "interrupted"}))
        await speech.close()

    asyncio.run(check())


def test_provider_timeouts_are_sanitized_and_never_deliver_audio():
    class SlowProvider:
        async def transcribe(self, metadata, audio):
            raise TimeoutError("private ASR timeout detail")

        async def synthesize(self, text):
            raise TimeoutError("private TTS timeout detail")

    async def check():
        provider = SlowProvider()
        speech = SpeechAdapter(provider, provider)
        meta, audio = wav_upload()
        event = await speech.transcribe(meta, audio)
        assert event.status == "error" and event.error.code.value == "audio_timeout"
        assert "private" not in event.model_dump_json() and not speech.active
        reply = SpokenReply(playback_id=uuid4(), spoken_text="测试")
        speech.issue_playback(meta.session_id, reply)
        with pytest.raises(PortError) as timeout:
            await speech.synthesize_playback(meta.session_id, reply.playback_id)
        assert timeout.value.status == 504 and "private" not in str(timeout.value)
        receipt = PlaybackReceipt(type="playback_receipt", session_id=meta.session_id, playback_id=reply.playback_id,
                                  sequence=0, timestamp=utc_now(), status="started")
        with pytest.raises(PortError) as undelivered:
            await speech.record_playback(receipt)
        assert undelivered.value.status == 409
        await speech.close()

    asyncio.run(check())


def test_real_http_and_ws_use_registered_playback_and_deny_replays():
    speech = SpeechAdapter(None)
    session, other, playback = uuid4(), uuid4(), uuid4()
    # This is the trusted A4 registration point, invoked directly by the test host.
    speech.issue_playback(session, SpokenReply(playback_id=playback, spoken_text="可信播报"))
    config = configuration("dev", DomainProfile.BASE3)
    first = PlaybackReceipt(type="playback_receipt", session_id=session, playback_id=playback,
                            timestamp=utc_now(), sequence=0, status="started")
    headers = {"Origin": "http://127.0.0.1"}
    def sync(events):
        initial = events.receive_json()["state"]
        events.send_json({"type": "vehicle_subscribe", "after": {
            "stream_id": initial["stream_id"], "version": initial["version"],
        }})
        # The API and the simulator feed can each emit an initial snapshot.
        for _ in range(3):
            if events.receive_json()["reason"] == "reconnect":
                return
        pytest.fail("Missing authoritative subscription snapshot.")

    with TestClient(workbench(config, speech=speech.ingress()), base_url="http://127.0.0.1",
                    client=("127.0.0.1", 50000)) as web:
        control = {"session_id": str(other), "playback_id": str(playback), "action": "stop"}
        assert web.post("/api/v2/speech/playback/control", json=control).status_code == 403
        with web.websocket_connect(f"ws://127.0.0.1/ws/v2/events?session_id={session}", headers=headers) as events:
            sync(events)
            events.send_json(first.model_dump(mode="json"))
            events.send_json({"type": "vehicle_subscribe", "after": None})
            assert events.receive_json()["reason"] == "initial"
            events.send_json(first.model_dump(mode="json"))
            with pytest.raises(WebSocketDisconnect) as reused:
                events.receive_json()
            assert reused.value.code == 1008
        with web.websocket_connect(f"ws://127.0.0.1/ws/v2/events?session_id={other}", headers=headers) as events:
            sync(events)
            events.send_json(first.model_copy(update={"session_id": other}).model_dump(mode="json"))
            with pytest.raises(WebSocketDisconnect) as wrong:
                events.receive_json()
            assert wrong.value.code == 1008
        control["session_id"] = str(session)
        assert web.post("/api/v2/speech/playback/control", json=control).status_code == 204


def test_dashscope_opt_in_uses_configured_proxy_without_disabling_tls(monkeypatch):
    import ssl

    monkeypatch.setenv("DRIVEMIND_UPSTREAM_HTTPS_PROXY", "http://relay.example:8080")

    def connect(endpoint, **options):
        assert endpoint == ENDPOINT
        assert options["proxy"] == "http://relay.example:8080"
        assert options["ssl"].verify_mode == ssl.CERT_REQUIRED
        assert options["ssl"].check_hostname
        return object()

    assert ParaformerTranscriber("fixture-server-key", connector=connect).connection() is not None
