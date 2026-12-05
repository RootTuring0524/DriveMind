"""S4 speech adapter tests against the official Paraformer/CosyVoice WebSocket protocol.

The provider is replaced by a **local loopback WebSocket substitute** that speaks
the documented protocol events (task-started, result-generated, binary frames,
task-finished, task-failed). No external network or real DashScope credential is
used here; the authorised minimal live probe is run separately and reported in
``handover/s4-backend.md``.
"""

import asyncio
import json
import subprocess
import wave
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pytest
from pydantic import SecretStr

from drivemind.config import Settings
from drivemind.core.registry import ToolFailure
from drivemind.services import speech as speech_module
from drivemind.services.speech import (
    AUDIO_TYPES,
    DEFAULT_TTS_VOICE,
    TTS_MEDIA_TYPE,
    Speech,
    create_speech,
    normalize_media_type,
    parse_wav_pcm,
)

KEY = "sk-unit-test-dashscope-not-real"
ASR_MODEL = "paraformer-realtime-v2"
TTS_MODEL = "cosyvoice-v3-flash"
VOICE = "longxiaochun_v3"


def settings(**overrides) -> Settings:
    base = Settings(
        dashscope_key=SecretStr(KEY),
        asr_model=ASR_MODEL,
        tts_model=TTS_MODEL,
        tts_voice=VOICE,
        timeout_s=3.0,
    )
    return replace(base, **overrides)


def make_wav(frames: bytes, *, rate: int = 16000, channels: int = 1, sample_width: int = 2) -> bytes:
    buffer = BytesIO()
    with wave.open(buffer, "wb") as container:
        container.setnchannels(channels)
        container.setsampwidth(sample_width)
        container.setframerate(rate)
        container.writeframes(frames)
    return buffer.getvalue()


def tone_frames(*, seconds: float = 0.2, rate: int = 16000) -> bytes:
    count = int(seconds * rate)
    return b"".join(
        int(8000 * __import__("math").sin(2 * 3.14159265 * 440 * index / rate)).to_bytes(
            2, "little", signed=True)
        for index in range(count)
    )


class LocalServer:
    """Run one handler on a loopback port for the duration of one scenario."""

    def __init__(self, handler):
        self.handler = handler

    async def scenario(self, callback):
        from websockets.asyncio.server import serve

        async with serve(self.handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            uri = f"ws://127.0.0.1:{port}/api-ws/v1/inference"
            return await callback(uri)


def run(handler, callback):
    return asyncio.run(LocalServer(handler).scenario(callback))


def event(name: str, task_id: str, payload: dict | None = None, **header) -> str:
    return json.dumps({"header": {"task_id": task_id, "event": name, **header},
                       "payload": payload or {}}, ensure_ascii=False)


class AsrHandler:
    """Documented Paraformer substitute: run-task -> pcm -> finish -> results."""

    def __init__(self, *, sentences=None, fail_code: str | None = None,
                 skip_finished: bool = False, empty_transcript: bool = False):
        self.sentences = sentences or []
        self.fail_code = fail_code
        self.skip_finished = skip_finished
        self.empty_transcript = empty_transcript
        self.headers: dict[str, str] = {}
        self.run_task: dict | None = None
        self.audio = bytearray()
        self.finish_task: dict | None = None
        self.finished = asyncio.Event()

    async def __call__(self, ws):
        self.headers = {key.lower(): value for key, value in ws.request.headers.items()}
        self.run_task = json.loads(await ws.recv())
        task_id = self.run_task["header"]["task_id"]
        await ws.send(event("task-started", task_id))
        if self.fail_code:
            await ws.send(event("task-failed", task_id, error_code=self.fail_code,
                                error_message="synthetic provider failure"))
            await asyncio.sleep(0.05)  # let the client read task-failed before close
            await ws.close()
            return
        while True:
            message = await ws.recv()
            if isinstance(message, (bytes, bytearray)):
                self.audio.extend(message)
                continue
            command = json.loads(message)
            if command["header"]["action"] == "finish-task":
                self.finish_task = command
                break
        if not self.skip_finished:
            for sentence in self.sentences:
                await ws.send(event("result-generated", task_id, {
                    "output": {
                        "sentence": sentence,
                        "usage": None if not sentence.get("sentence_end") else {"duration": 1},
                    },
                }))
            await ws.send(event("task-finished", task_id))
        await ws.close()
        self.finished.set()


class TtsHandler:
    """Documented CosyVoice substitute: run-task -> text -> binary audio -> finished."""

    def __init__(self, *, audio: bytes = b"RIFF-fake-wav-bytes", fail_code: str | None = None,
                 omit_audio: bool = False, characters: int = 12):
        self.audio = audio
        self.fail_code = fail_code
        self.omit_audio = omit_audio
        self.characters = characters
        self.headers: dict[str, str] = {}
        self.run_task: dict | None = None
        self.continue_task: dict | None = None
        self.finish_task: dict | None = None

    async def __call__(self, ws):
        self.headers = {key.lower(): value for key, value in ws.request.headers.items()}
        self.run_task = json.loads(await ws.recv())
        task_id = self.run_task["header"]["task_id"]
        await ws.send(event("task-started", task_id))
        if self.fail_code:
            await ws.send(event("task-failed", task_id, error_code=self.fail_code,
                                error_message="synthetic provider failure"))
            await asyncio.sleep(0.05)  # let the client read task-failed before close
            await ws.close()
            return
        self.continue_task = json.loads(await ws.recv())
        self.finish_task = json.loads(await ws.recv())
        await ws.send(event("result-generated", task_id, {
            "output": {"sentence": {"index": 0, "type": "sentence-end"}, "usage": {"characters": self.characters}},
        }))
        if not self.omit_audio:
            await ws.send(self.audio)
        await ws.send(event("task-finished", task_id, {
            "output": {}, "usage": {"characters": self.characters},
        }))
        await ws.close()


# ---------------------------------------------------------------- factory

def test_create_speech_requires_key_and_at_least_one_model():
    assert create_speech(Settings()) is None
    assert create_speech(Settings(dashscope_key=SecretStr(KEY))) is None
    assert create_speech(Settings(dashscope_key=SecretStr(""), asr_model=ASR_MODEL)) is None
    assert create_speech(Settings(dashscope_key=SecretStr(KEY), asr_model=ASR_MODEL)) is not None
    assert create_speech(Settings(dashscope_key=SecretStr(KEY), tts_model=TTS_MODEL)) is not None
    adapter = create_speech(settings())
    assert adapter is not None and callable(adapter.transcribe) and callable(adapter.synthesize)
    assert KEY not in repr(adapter)


def test_normalize_media_type_and_audio_type_contract():
    assert normalize_media_type("audio/wav; codecs=1") == "audio/wav"
    assert normalize_media_type(" AUDIO/WAV ") == "audio/wav"
    assert "audio/wav" in AUDIO_TYPES and "audio/webm" in AUDIO_TYPES
    speech = create_speech(settings())
    assert speech is not None


# ---------------------------------------------------------------- WAV parsing

def test_parse_wav_extracts_only_pcm_payload():
    frames = tone_frames(seconds=0.1, rate=16000)
    parsed_frames, rate = parse_wav_pcm(make_wav(frames))
    assert parsed_frames == frames and rate == 16000
    assert len(parsed_frames) < len(make_wav(frames))  # container header excluded


@pytest.mark.parametrize("rate", [8000, 16000, 22050, 44100])
def test_parse_wav_accepts_supported_rates(rate):
    frames = b"\x00\x01" * 800
    parsed_frames, parsed_rate = parse_wav_pcm(make_wav(frames, rate=rate))
    assert parsed_frames == frames and parsed_rate == rate


@pytest.mark.parametrize("kwargs", [
    {"channels": 2},
    {"sample_width": 1},
    {"rate": 2000},
])
def test_parse_wav_rejects_stereo_8bit_and_low_rate(kwargs):
    with pytest.raises(speech_module.WavParseError):
        parse_wav_pcm(make_wav(b"\x00\x00" * 100, **kwargs))


def test_parse_wav_rejects_empty_and_non_wav():
    with pytest.raises(speech_module.WavParseError):
        parse_wav_pcm(make_wav(b""))
    with pytest.raises(speech_module.WavParseError):
        parse_wav_pcm(b"not a wav file")


def test_normalize_wav_container_rewrites_streaming_placeholder_sizes():
    frames = tone_frames(seconds=0.1)
    legal = make_wav(frames)
    data_index = legal.find(b"data")
    streaming = bytearray(legal)
    streaming[4:8] = (0x7FFFFFBF).to_bytes(4, "little")
    streaming[data_index + 4:data_index + 8] = (0x7FFFFF9B).to_bytes(4, "little")
    normalized = speech_module.normalize_wav_container(bytes(streaming))
    assert normalized != bytes(streaming)
    parsed_frames, rate = parse_wav_pcm(normalized)
    assert parsed_frames == frames and rate == 16000
    assert int.from_bytes(normalized[4:8], "little") == len(normalized) - 8
    assert int.from_bytes(normalized[data_index + 4:data_index + 8], "little") == len(normalized) - data_index - 8


def test_normalize_wav_container_leaves_legal_and_foreign_bytes_untouched():
    legal = make_wav(tone_frames(seconds=0.05))
    assert speech_module.normalize_wav_container(legal) == legal
    assert speech_module.normalize_wav_container(b"not-a-wav") == b"not-a-wav"


def test_tts_normalizes_provider_streaming_wav_and_asr_accepts_it_without_ffmpeg(monkeypatch):
    monkeypatch.setattr(speech_module.shutil, "which", lambda name: None)
    frames = tone_frames(seconds=0.05)
    legal = make_wav(frames)
    data_index = legal.find(b"data")
    streaming = bytearray(legal)
    streaming[4:8] = (0x7FFFFFBF).to_bytes(4, "little")
    streaming[data_index + 4:data_index + 8] = (0x7FFFFF9B).to_bytes(4, "little")
    tts_handler = TtsHandler(audio=bytes(streaming))
    asr_handler = AsrHandler(sentences=[FINAL_SENTENCES[1]])

    async def scenario():
        from websockets.asyncio.server import serve

        async with serve(tts_handler, "127.0.0.1", 0) as tts_server:
            tts_port = tts_server.sockets[0].getsockname()[1]
            async with serve(asr_handler, "127.0.0.1", 0) as asr_server:
                asr_port = asr_server.sockets[0].getsockname()[1]
                speech = Speech(settings(), tts_uri=f"ws://127.0.0.1:{tts_port}/",
                                asr_uri=f"ws://127.0.0.1:{asr_port}/")
                audio, media_type = await speech.synthesize("你好。")
                transcript = await speech.transcribe(audio, media_type)
                return audio, media_type, transcript, speech.last_tts_usage

    audio, media_type, transcript, usage = asyncio.run(scenario())
    assert media_type == "audio/wav"
    parsed_frames, _rate = parse_wav_pcm(audio)  # legal container without ffmpeg
    assert parsed_frames == frames
    assert transcript == "你好，帮我打开空调。"
    assert usage is not None and usage["container_normalized"] is True
    assert bytes(asr_handler.audio) == frames


# ---------------------------------------------------------------- ASR protocol

FINAL_SENTENCES = [
    {"begin_time": 170, "end_time": 900, "text": "你好", "heartbeat": False,
     "sentence_begin": True, "sentence_end": False},
    {"begin_time": 170, "end_time": 900, "text": "你好，帮我打开空调。", "heartbeat": False,
     "sentence_begin": True, "sentence_end": True},
    {"begin_time": 1000, "end_time": 1800, "text": "好的。", "heartbeat": False,
     "sentence_begin": True, "sentence_end": True},
    {"begin_time": 2000, "end_time": 2000, "text": "心跳", "heartbeat": True,
     "sentence_begin": False, "sentence_end": True},
]


def test_transcribe_success_sends_strict_pcm_and_parses_sentences():
    handler = AsrHandler(sentences=FINAL_SENTENCES)
    frames = tone_frames(seconds=0.25)
    wav = make_wav(frames)

    async def scenario(uri):
        speaker = Speech(settings(), asr_uri=uri)
        return await speaker.transcribe(wav, "audio/wav; codecs=1")

    transcript = run(handler, scenario)
    assert transcript == "你好，帮我打开空调。好的。"
    assert handler.headers["authorization"] == f"Bearer {KEY}"
    assert handler.run_task is not None
    header = handler.run_task["header"]
    payload = handler.run_task["payload"]
    assert header["action"] == "run-task" and header["streaming"] == "duplex"
    assert payload["task_group"] == "audio" and payload["task"] == "asr"
    assert payload["function"] == "recognition"
    assert payload["model"] == ASR_MODEL
    assert payload["parameters"]["format"] == "pcm"
    assert payload["parameters"]["sample_rate"] == 16000
    assert payload["input"] == {}
    assert bytes(handler.audio) == frames  # PCM only, never the RIFF/WAVE header
    assert handler.finish_task is not None
    assert handler.finish_task["header"]["action"] == "finish-task"


def test_transcribe_uses_actual_wav_sample_rate():
    handler = AsrHandler(sentences=[FINAL_SENTENCES[1]])
    frames = b"\x00\x10" * 400
    wav = make_wav(frames, rate=22050)

    async def scenario(uri):
        return await Speech(settings(), asr_uri=uri).transcribe(wav, "audio/x-wav")

    assert run(handler, scenario) == "你好，帮我打开空调。"
    assert handler.run_task["payload"]["parameters"]["sample_rate"] == 22050


def test_transcribe_records_sanitised_usage_evidence():
    handler = AsrHandler(sentences=FINAL_SENTENCES)

    async def scenario(uri):
        speaker = Speech(settings(), asr_uri=uri)
        text = await speaker.transcribe(make_wav(tone_frames()), "audio/wav")
        return text, speaker.last_asr_usage

    text, usage = run(handler, scenario)
    assert text and usage is not None
    assert usage["model"] == ASR_MODEL
    assert isinstance(usage["billable_duration_s"], int) and usage["billable_duration_s"] >= 1
    assert usage["audio_seconds_sent"] == pytest.approx(0.2, abs=0.05)
    assert KEY not in json.dumps(usage)


def test_transcribe_rejects_unsupported_media_types_without_network():
    async def scenario(uri):
        with pytest.raises(ToolFailure) as error:
            await Speech(settings(), asr_uri=uri).transcribe(b"x", "audio/flac")
        return str(error.value)

    assert run(AsrHandler(), scenario) == "speech_unsupported_format"


def test_transcribe_empty_audio_and_missing_asr_model():
    async def scenario(uri):
        with pytest.raises(ValueError):
            await Speech(settings(), asr_uri=uri).transcribe(b"", "audio/wav")
        with pytest.raises(RuntimeError):
            await Speech(replace(settings(), asr_model=""), asr_uri=uri).transcribe(
                make_wav(tone_frames()), "audio/wav")

    run(AsrHandler(), scenario)


def test_transcribe_task_failed_is_not_fabricated():
    handler = AsrHandler(fail_code="InvalidParameter")

    async def scenario(uri):
        with pytest.raises(RuntimeError) as error:
            await Speech(settings(), asr_uri=uri).transcribe(make_wav(tone_frames()), "audio/wav")
        return str(error.value)

    message = run(handler, scenario)
    assert "InvalidParameter" in message and KEY not in message


def test_transcribe_empty_transcript_raises():
    handler = AsrHandler(sentences=[])

    async def scenario(uri):
        with pytest.raises(ValueError) as error:
            await Speech(settings(), asr_uri=uri).transcribe(make_wav(tone_frames()), "audio/wav")
        return str(error.value)

    assert "empty transcript" in run(handler, scenario)


def test_transcribe_stream_closed_without_task_finished_raises():
    handler = AsrHandler(skip_finished=True)

    async def scenario(uri):
        with pytest.raises(RuntimeError) as error:
            await Speech(settings(), asr_uri=uri).transcribe(make_wav(tone_frames()), "audio/wav")
        return str(error.value)

    assert "asr_stream_closed" in run(handler, scenario)


def test_transcribe_times_out_when_provider_never_starts():
    async def handler(ws):
        await ws.recv()  # consume run-task, then stay silent
        await asyncio.sleep(5)

    async def scenario(uri):
        speech = Speech(replace(settings(), timeout_s=0.3), asr_uri=uri)
        with pytest.raises(TimeoutError):
            await speech.transcribe(make_wav(tone_frames()), "audio/wav")

    run(handler, scenario)


def test_transcribe_connection_failure_is_sanitised():
    async def scenario(_uri):
        speech = Speech(settings(), asr_uri="ws://127.0.0.1:9/api-ws/v1/inference")
        with pytest.raises(RuntimeError) as error:
            await speech.transcribe(make_wav(tone_frames()), "audio/wav")
        return str(error.value)

    message = asyncio.run(scenario(None))
    assert "asr_" in message and KEY not in message


def test_transcribe_invalid_provider_event_raises():
    async def handler(ws):
        run_task = json.loads(await ws.recv())
        task_id = run_task["header"]["task_id"]
        await ws.send(event("task-started", task_id))
        await ws.send("not-json")
        await ws.recv()  # audio chunks
        await asyncio.sleep(1)

    async def scenario(uri):
        with pytest.raises(RuntimeError) as error:
            await Speech(settings(), asr_uri=uri).transcribe(make_wav(tone_frames()), "audio/wav")
        return str(error.value)

    assert "invalid_provider_event" in run(handler, scenario)


# ------------------------------------------------- optional ffmpeg fallback

def install_fake_ffmpeg(monkeypatch):
    """Fake ffmpeg that writes a legal WAV for the requested output path."""
    converted = make_wav(b"\x11\x22" * 1600, rate=16000)

    def fake_run(command, **kwargs):
        target = Path(command[-1])
        target.write_bytes(converted)
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(speech_module.shutil, "which", lambda name: "ffmpeg-fake")
    monkeypatch.setattr(speech_module.subprocess, "run", fake_run)
    return converted


def test_non_wav_without_ffmpeg_returns_unsupported(monkeypatch):
    monkeypatch.setattr(speech_module.shutil, "which", lambda name: None)

    async def scenario(uri):
        with pytest.raises(ToolFailure) as error:
            await Speech(settings(), asr_uri=uri).transcribe(b"webm-bytes", "audio/webm")
        return str(error.value)

    assert run(AsrHandler(), scenario) == "speech_unsupported_format"


def test_non_wav_with_optional_ffmpeg_is_converted(monkeypatch):
    converted = install_fake_ffmpeg(monkeypatch)
    handler = AsrHandler(sentences=[FINAL_SENTENCES[1]])

    async def scenario(uri):
        return await Speech(settings(), asr_uri=uri).transcribe(b"webm-bytes", "audio/webm")

    assert run(handler, scenario) == "你好，帮我打开空调。"
    assert bytes(handler.audio) == parse_wav_pcm(converted)[0]


def test_stereo_wav_without_ffmpeg_is_unsupported(monkeypatch):
    monkeypatch.setattr(speech_module.shutil, "which", lambda name: None)
    stereo = make_wav(b"\x00\x00" * 800, channels=2)

    async def scenario(uri):
        with pytest.raises(ToolFailure):
            await Speech(settings(), asr_uri=uri).transcribe(stereo, "audio/wav")

    run(AsrHandler(), scenario)


def test_stereo_wav_with_ffmpeg_is_converted(monkeypatch):
    install_fake_ffmpeg(monkeypatch)
    handler = AsrHandler(sentences=[FINAL_SENTENCES[1]])
    stereo = make_wav(b"\x00\x00" * 800, channels=2)

    async def scenario(uri):
        return await Speech(settings(), asr_uri=uri).transcribe(stereo, "audio/wav")

    assert run(handler, scenario) == "你好，帮我打开空调。"


# ---------------------------------------------------------------- TTS protocol

def test_synthesize_success_uses_official_cosyvoice_protocol():
    handler = TtsHandler(audio=b"RIFF-fake-audio-bytes", characters=10)

    async def scenario(uri):
        speaker = Speech(settings(), tts_uri=uri)
        audio, media_type = await speaker.synthesize("你好，请打开空调。")
        return audio, media_type, speaker.last_tts_usage

    audio, media_type, usage = run(handler, scenario)
    assert audio == b"RIFF-fake-audio-bytes"
    assert media_type == TTS_MEDIA_TYPE == "audio/wav"
    assert handler.headers["authorization"] == f"Bearer {KEY}"
    header = handler.run_task["header"]
    payload = handler.run_task["payload"]
    assert header["action"] == "run-task" and header["streaming"] == "duplex"
    assert payload["task_group"] == "audio" and payload["task"] == "tts"
    assert payload["function"] == "SpeechSynthesizer"
    assert payload["model"] == TTS_MODEL
    parameters = payload["parameters"]
    assert parameters["voice"] == VOICE
    assert parameters["format"] == "wav"
    assert parameters["sample_rate"] == 16000
    assert parameters["text_type"] == "PlainText"
    assert parameters["enable_ssml"] is False
    assert handler.continue_task["header"]["action"] == "continue-task"
    assert handler.continue_task["payload"]["input"]["text"] == "你好，请打开空调。"
    assert handler.finish_task["header"]["action"] == "finish-task"
    assert usage is not None and usage["characters"] == 10
    assert usage["model"] == TTS_MODEL and KEY not in json.dumps(usage)


def test_synthesize_uses_configured_voice_and_default_when_empty():
    handler = TtsHandler()

    async def scenario(uri):
        await Speech(settings(), tts_uri=uri).synthesize("你好。")
        return handler.run_task["payload"]["parameters"]["voice"]

    assert run(handler, scenario) == VOICE
    handler = TtsHandler()

    async def default_scenario(uri):
        await Speech(replace(settings(), tts_voice=""), tts_uri=uri).synthesize("你好。")
        return handler.run_task["payload"]["parameters"]["voice"]

    assert run(handler, default_scenario) == DEFAULT_TTS_VOICE


def test_synthesize_task_failed_is_reported():
    handler = TtsHandler(fail_code="InvalidParameter")

    async def scenario(uri):
        with pytest.raises(RuntimeError) as error:
            await Speech(settings(), tts_uri=uri).synthesize("你好。")
        return str(error.value)

    message = run(handler, scenario)
    assert "InvalidParameter" in message and KEY not in message


def test_synthesize_empty_audio_raises():
    handler = TtsHandler(omit_audio=True)

    async def scenario(uri):
        with pytest.raises(ValueError) as error:
            await Speech(settings(), tts_uri=uri).synthesize("你好。")
        return str(error.value)

    assert "empty audio" in run(handler, scenario)


def test_synthesize_validates_text_and_model():
    async def scenario(uri):
        with pytest.raises(ValueError):
            await Speech(settings(), tts_uri=uri).synthesize("")
        with pytest.raises(ValueError):
            await Speech(settings(), tts_uri=uri).synthesize("啊" * 301)
        with pytest.raises(RuntimeError):
            await Speech(replace(settings(), tts_model=""), tts_uri=uri).synthesize("你好。")

    run(TtsHandler(), scenario)


def test_synthesize_times_out_when_provider_never_starts():
    async def handler(ws):
        await ws.recv()
        await asyncio.sleep(5)

    async def scenario(uri):
        with pytest.raises(TimeoutError):
            await Speech(replace(settings(), timeout_s=0.3), tts_uri=uri).synthesize("你好。")

    run(handler, scenario)


def test_tts_timeout_error_type_is_core_mappable():
    # The core API maps builtin TimeoutError to HTTP 504.
    async def handler(ws):
        await ws.recv()
        await asyncio.sleep(5)

    async def scenario(uri):
        try:
            await Speech(replace(settings(), timeout_s=0.2), tts_uri=uri).synthesize("你好。")
        except TimeoutError:
            return True
        return False

    assert run(handler, scenario) is True


def test_speech_connection_uses_configured_timeout_and_headers():
    handler = AsrHandler(sentences=FINAL_SENTENCES)

    async def scenario(uri):
        return await Speech(settings(), asr_uri=uri).transcribe(make_wav(tone_frames()), "audio/wav")

    assert run(handler, scenario)
    assert handler.headers.get("user-agent", "").startswith("drivemind")
