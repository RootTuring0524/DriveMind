"""Protocol-level tests for the DSH-owned DashScope cloud speech adapter.

All provider traffic is served by ``httpx.MockTransport`` stand-ins, following
``tests/v3/test_baseline.py``. No real DashScope credential, network call or
billed request is exercised here. The endpoint and payload shapes are the
"protocol substitute" agreed with the core team; a real provider check remains
unverified and must not be reported as passing.
"""

import asyncio
import base64
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr

from drivemind.config import Settings
from drivemind.contracts import Mode
from drivemind.core.registry import ToolFailure
from drivemind.services import speech as speech_module
from drivemind.services.speech import AUDIO_TYPES, create_speech

KEY = "sk-dashscope-mock-key-7f3a"
ASR_MODEL = "qwen3-asr-flash"
TTS_MODEL = "qwen-tts"
VOICE = "Cherry"

ASR_PATH = "/compatible-mode/v1/chat/completions"
TTS_PATH = "/api/v1/services/aigc/text2speech/speech-synthesis"
TASK_PREFIX = "/api/v1/tasks/"
AUDIO_URL = "https://dashscope.aliyuncs.com/tts/result.wav"
WAV_BYTES = b"RIFF\x24\x00\x00\x00WAVEfmt fake-wav-bytes"


def make_settings(**overrides) -> Settings:
    values = {
        "mode": Mode.LIVE,
        "dashscope_key": SecretStr(KEY),
        "asr_model": ASR_MODEL,
        "tts_model": TTS_MODEL,
        "tts_voice": VOICE,
        "timeout_s": 2.0,
    }
    values.update(overrides)
    return Settings(**values)


def adapter(**overrides) -> speech_module.Speech:
    speech = create_speech(make_settings(**overrides))
    assert speech is not None
    return speech


def install(monkeypatch, handler) -> list:
    """Route module-level ``httpx.AsyncClient`` construction through MockTransport."""
    real_client = httpx.AsyncClient
    seen: list = []

    def transport(request):
        seen.append((request.method, request.url.path))
        return handler(request)

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **params: real_client(transport=httpx.MockTransport(transport), **params),
    )
    return seen


def forbid_provider(monkeypatch) -> None:
    """Fail the test if the adapter tries to construct an HTTP client."""
    def boom(**params):
        raise AssertionError("provider must not be contacted")

    monkeypatch.setattr(httpx, "AsyncClient", boom)


def asr_response(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def tts_handler(state, *, statuses=("RUNNING", "SUCCEEDED"), audio=WAV_BYTES,
                content_type="audio/wav", audio_url=AUDIO_URL, task_id="task-abc_123"):
    """A stateful DashScope TTS substitute: create task, poll task, download audio."""
    def handler(request):
        if request.method == "POST" and request.url.path == TTS_PATH:
            assert request.url.scheme == "https"
            assert request.url.host == "dashscope.aliyuncs.com"
            assert request.headers["authorization"] == f"Bearer {KEY}"
            assert request.headers["x-dashscope-async"] == "enable"
            assert request.headers["content-type"] == "application/json"
            state.setdefault("creates", []).append(request)
            return httpx.Response(200, json={"output": {"task_id": task_id}})
        if request.method == "GET" and request.url.path == f"{TASK_PREFIX}{task_id}":
            assert request.headers["authorization"] == f"Bearer {KEY}"
            polls = state.setdefault("polls", [])
            polls.append(request)
            status = statuses[min(len(polls) - 1, len(statuses) - 1)]
            output = {"task_status": status}
            if status == "SUCCEEDED":
                output["audio_url"] = audio_url
            return httpx.Response(200, json={"output": output})
        if request.method == "GET" and str(request.url) == audio_url:
            state["download"] = request
            headers = {"content-type": content_type} if content_type else {}
            return httpx.Response(200, content=audio, headers=headers)
        raise AssertionError(f"unexpected provider request: {request.method} {request.url}")

    return handler


# ---------------------------------------------------------------------------
# Factory behaviour
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("mode", [Mode.DEV, Mode.LIVE, Mode.CONTEST])
@pytest.mark.parametrize(("overrides", "configured"), [
    ({"dashscope_key": SecretStr("")}, False),
    ({"dashscope_key": SecretStr("   ")}, False),
    ({"asr_model": "", "tts_model": ""}, False),
    ({"asr_model": "  ", "tts_model": "", "tts_voice": VOICE}, False),
    ({"asr_model": ASR_MODEL, "tts_model": ""}, True),
    ({"asr_model": "", "tts_model": TTS_MODEL}, True),
    ({"asr_model": ASR_MODEL, "tts_model": TTS_MODEL}, True),
])
def test_factory_returns_adapter_only_when_key_and_one_model_configured(mode, overrides, configured, monkeypatch):
    forbid_provider(monkeypatch)  # the factory itself is synchronous and I/O free
    result = create_speech(make_settings(mode=mode, **overrides))
    assert (result is not None) is configured


# ---------------------------------------------------------------------------
# ASR: request wire, success, failures
# ---------------------------------------------------------------------------

def test_transcribe_success_posts_expected_wire_and_returns_transcript(monkeypatch):
    audio = b"\x00\x01\x02fake-wav-audio"

    def handler(request):
        assert request.method == "POST"
        assert request.url.scheme == "https"
        assert request.url.host == "dashscope.aliyuncs.com"
        assert request.url.path == ASR_PATH
        assert request.headers["authorization"] == f"Bearer {KEY}"
        assert request.headers["content-type"] == "application/json"
        assert KEY.encode() not in request.content  # the raw key never enters the body
        body = json.loads(request.content)
        assert body["model"] == ASR_MODEL
        content = body["messages"][0]["content"]
        assert len(content) == 1 and content[0]["type"] == "input_audio"
        payload = content[0]["input_audio"]
        assert payload["format"] == "wav"
        prefix = "data:audio/wav;base64,"
        assert payload["data"].startswith(prefix)
        assert base64.b64decode(payload["data"][len(prefix):], validate=True) == audio
        return asr_response(" 打开空调 ")

    seen = install(monkeypatch, handler)
    assert asyncio.run(adapter().transcribe(audio, "audio/wav")) == "打开空调"
    assert seen == [("POST", ASR_PATH)]


@pytest.mark.parametrize(("media_type", "audio_format", "prefix"), [
    ("audio/x-wav", "wav", "data:audio/wav;base64,"),
    ("audio/mpeg", "mp3", "data:audio/mp3;base64,"),
])
def test_transcribe_direct_formats_use_matching_format_without_ffmpeg(monkeypatch, media_type, audio_format, prefix):
    audio = media_type.encode()
    captured = {}

    def handler(request):
        payload = json.loads(request.content)["messages"][0]["content"][0]["input_audio"]
        captured.update(payload)
        return asr_response([{"type": "text", "text": "打开"}, {"type": "text", "text": "空调"}])

    def no_ffmpeg(name):
        raise AssertionError("ffmpeg must not run for directly supported formats")

    monkeypatch.setattr(speech_module.shutil, "which", no_ffmpeg)
    install(monkeypatch, handler)
    assert asyncio.run(adapter().transcribe(audio, media_type)) == "打开空调"
    assert captured["format"] == audio_format
    assert captured["data"].startswith(prefix)
    assert base64.b64decode(captured["data"][len(prefix):]) == audio


@pytest.mark.parametrize("media_type", ["audio/wav; codecs=1", " Audio/WAV ;rate=16000", "AUDIO/X-WAV"])
def test_transcribe_normalizes_media_type_parameters(monkeypatch, media_type):
    audio = b"wav-bytes"
    captured = {}

    def handler(request):
        payload = json.loads(request.content)["messages"][0]["content"][0]["input_audio"]
        captured.update(payload)
        return asr_response("好的")

    install(monkeypatch, handler)
    assert asyncio.run(adapter().transcribe(audio, media_type)) == "好的"
    assert captured["format"] == "wav"
    assert captured["data"] == f"data:audio/wav;base64,{base64.b64encode(audio).decode('ascii')}"


@pytest.mark.parametrize("media_type", ["audio/flac", "", "video/mp4", "application/octet-stream"])
def test_transcribe_rejects_unsupported_media_type(monkeypatch, media_type):
    seen = install(monkeypatch, lambda request: asr_response("must not be called"))
    with pytest.raises(ToolFailure) as caught:
        asyncio.run(adapter().transcribe(b"audio", media_type))
    assert str(caught.value) == "speech_unsupported_format"
    assert seen == []


def test_transcribe_rejects_empty_audio(monkeypatch):
    forbid_provider(monkeypatch)
    with pytest.raises(ValueError):
        asyncio.run(adapter().transcribe(b"", "audio/wav"))


def test_client_uses_configured_timeout(monkeypatch):
    captured = {}
    real_client = httpx.AsyncClient

    def spy(**params):
        captured.update(params)
        return real_client(transport=httpx.MockTransport(lambda request: asr_response("好的")), **params)

    monkeypatch.setattr(httpx, "AsyncClient", spy)
    assert asyncio.run(adapter(timeout_s=3.5).transcribe(b"wav", "audio/wav")) == "好的"
    assert captured["timeout"] == 3.5


def test_transcribe_propagates_provider_status_error(monkeypatch):
    install(monkeypatch, lambda request: httpx.Response(500, json={"message": "boom"}))
    with pytest.raises(httpx.HTTPStatusError) as caught:
        asyncio.run(adapter().transcribe(b"wav", "audio/wav"))
    assert caught.value.response.status_code == 500
    # Provider URL must not leak into the error text.
    assert "dashscope.aliyuncs.com" not in str(caught.value)


def test_transcribe_propagates_provider_timeout(monkeypatch):
    def handler(request):
        raise httpx.ReadTimeout("read timeout")

    install(monkeypatch, handler)
    with pytest.raises(httpx.TimeoutException):
        asyncio.run(adapter().transcribe(b"wav", "audio/wav"))


@pytest.mark.parametrize("content", ["", "   ", None, [{"type": "text", "text": "  "}]])
def test_transcribe_empty_provider_output_raises_instead_of_fabricating(monkeypatch, content):
    install(monkeypatch, lambda request: asr_response(content))
    with pytest.raises(ValueError):
        asyncio.run(adapter().transcribe(b"wav", "audio/wav"))


@pytest.mark.parametrize("media_type", ["audio/webm", "audio/ogg", "audio/mp4"])
def test_transcribe_browser_formats_without_ffmpeg_are_unsupported(monkeypatch, media_type):
    monkeypatch.setattr(speech_module.shutil, "which", lambda name: None)
    forbid_provider(monkeypatch)
    with pytest.raises(ToolFailure) as caught:
        asyncio.run(adapter().transcribe(b"container-bytes", media_type))
    assert str(caught.value) == "speech_unsupported_format"


@pytest.mark.parametrize("media_type", ["audio/webm", "audio/ogg", "audio/mp4"])
def test_transcribe_browser_formats_transcode_to_wav(monkeypatch, media_type):
    source_audio = b"\x1aE\xdf\xa3browser-audio-bytes"
    converted = b"RIFF-converted-16k-mono-wav"
    recorded = {}

    monkeypatch.setattr(speech_module.shutil, "which", lambda name: "C:/tools/ffmpeg.exe")

    def fake_run(args, **kwargs):
        source = Path(args[args.index("-i") + 1])
        target = Path(args[-1])
        recorded["source_bytes"] = source.read_bytes()
        recorded["source_dir"] = str(source.parent)
        recorded["args"] = list(args)
        recorded["kwargs"] = dict(kwargs)
        target.write_bytes(converted)
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr(speech_module.subprocess, "run", fake_run)

    def handler(request):
        payload = json.loads(request.content)["messages"][0]["content"][0]["input_audio"]
        recorded["format"] = payload["format"]
        recorded["data"] = payload["data"]
        return asr_response("打开空调")

    install(monkeypatch, handler)
    assert asyncio.run(adapter().transcribe(source_audio, media_type)) == "打开空调"
    prefix = "data:audio/wav;base64,"
    assert recorded["source_bytes"] == source_audio
    assert recorded["format"] == "wav"
    assert recorded["data"].startswith(prefix)
    assert base64.b64decode(recorded["data"][len(prefix):]) == converted
    args = recorded["args"]
    assert args[args.index("-ar") + 1] == "16000"
    assert args[args.index("-ac") + 1] == "1"
    assert args[-1].endswith("output.wav")
    assert recorded["kwargs"]["timeout"] == 2.0
    # The temporary conversion directory is removed afterwards.
    assert not Path(recorded["source_dir"]).exists()


def test_transcribe_ffmpeg_failure_is_reported_as_unsupported(monkeypatch):
    monkeypatch.setattr(speech_module.shutil, "which", lambda name: "ffmpeg")
    monkeypatch.setattr(
        speech_module.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout=b"", stderr=b"conversion failed"),
    )
    forbid_provider(monkeypatch)
    with pytest.raises(ToolFailure) as caught:
        asyncio.run(adapter().transcribe(b"webm", "audio/webm"))
    assert str(caught.value) == "speech_unsupported_format"


# ---------------------------------------------------------------------------
# TTS: async task wire, success, failures
# ---------------------------------------------------------------------------

def test_synthesize_runs_async_task_and_returns_audio(monkeypatch):
    state = {}
    install(monkeypatch, tts_handler(state))
    result = asyncio.run(adapter().synthesize("你好，请播放音乐"))

    assert isinstance(result, tuple) and len(result) == 2
    audio, media_type = result
    assert audio == WAV_BYTES
    assert media_type == "audio/wav"

    body = json.loads(state["creates"][0].content)
    assert body["model"] == TTS_MODEL
    assert body["input"] == {"text": "你好，请播放音乐", "voice": VOICE}
    assert body["parameters"] == {"format": "wav"}
    assert len(state["polls"]) == 2  # RUNNING then SUCCEEDED
    # The signed audio URL is a separate host: the key must not travel there.
    assert "authorization" not in state["download"].headers
    assert state["download"].url.host == "dashscope.aliyuncs.com"


def test_synthesize_omits_voice_when_not_configured(monkeypatch):
    state = {}
    install(monkeypatch, tts_handler(state))
    asyncio.run(adapter(tts_voice="").synthesize("你好"))
    body = json.loads(state["creates"][0].content)
    assert body["input"] == {"text": "你好"}


@pytest.mark.parametrize(("content_type", "expected"), [
    ("audio/wav", "audio/wav"),
    ("audio/wav; charset=binary", "audio/wav"),
    ("AUDIO/MPEG", "audio/mpeg"),
    ("application/octet-stream", "audio/wav"),
    (None, "audio/wav"),
])
def test_synthesize_derives_media_type_from_download_header(monkeypatch, content_type, expected):
    state = {}
    install(monkeypatch, tts_handler(state, content_type=content_type))
    audio, media_type = asyncio.run(adapter().synthesize("你好"))
    assert audio == WAV_BYTES
    assert media_type == expected
    assert media_type in AUDIO_TYPES


def test_synthesize_failed_task_raises(monkeypatch):
    state = {}
    install(monkeypatch, tts_handler(state, statuses=("FAILED",)))
    with pytest.raises(RuntimeError):
        asyncio.run(adapter().synthesize("你好"))


@pytest.mark.parametrize("audio_url", [
    "http://dashscope.aliyuncs.com/tts/result.wav",
    "http://127.0.0.1/tts/result.wav",
    "file:///C:/Windows/win.ini",
    "https:///no-host.wav",
])
def test_synthesize_rejects_non_https_audio_url(monkeypatch, audio_url):
    state = {}
    install(monkeypatch, tts_handler(state, audio_url=audio_url))
    with pytest.raises(ValueError):
        asyncio.run(adapter().synthesize("你好"))
    assert "download" not in state


def test_synthesize_polling_timeout_raises_timeout_error(monkeypatch):
    state = {}
    install(monkeypatch, tts_handler(state, statuses=("RUNNING",)))
    with pytest.raises(TimeoutError):
        asyncio.run(adapter(timeout_s=0.3).synthesize("你好"))
    assert state["polls"]


def test_synthesize_propagates_provider_status_error(monkeypatch):
    install(monkeypatch, lambda request: httpx.Response(503, json={"code": "ServiceUnavailable"}))
    with pytest.raises(httpx.HTTPStatusError) as caught:
        asyncio.run(adapter().synthesize("你好"))
    assert caught.value.response.status_code == 503
    assert "dashscope.aliyuncs.com" not in str(caught.value)


# ---------------------------------------------------------------------------
# Contract shape, state isolation and credential safety
# ---------------------------------------------------------------------------

def test_transcribe_returns_non_empty_string_without_cross_call_state(monkeypatch):
    def handler(request):
        payload = json.loads(request.content)["messages"][0]["content"][0]["input_audio"]
        raw = base64.b64decode(payload["data"].split(",", 1)[1])
        return asr_response(f"转写{raw.decode()}")

    install(monkeypatch, handler)
    speech = adapter()
    first = asyncio.run(speech.transcribe(b"one", "audio/wav"))
    second = asyncio.run(speech.transcribe(b"two", "audio/wav"))
    assert isinstance(first, str) and first == "转写one"
    assert isinstance(second, str) and second == "转写two"
    assert first != second


def test_synthesize_returns_contract_tuple_on_every_call(monkeypatch):
    state = {"count": 0}

    def handler(request):
        if request.method == "POST" and request.url.path == TTS_PATH:
            state["count"] += 1
            state["active"] = state["count"]
            return httpx.Response(200, json={"output": {"task_id": f"task-{state['active']}"}})
        active = state["active"]
        if request.method == "GET" and request.url.path == f"{TASK_PREFIX}task-{active}":
            return httpx.Response(200, json={"output": {
                "task_status": "SUCCEEDED",
                "audio_url": f"https://dashscope.aliyuncs.com/tts/audio-{active}.wav",
            }})
        if request.method == "GET" and request.url.path == f"/tts/audio-{active}.wav":
            return httpx.Response(200, content=f"audio-{active}".encode(),
                                  headers={"content-type": "audio/wav"})
        raise AssertionError(f"unexpected provider request: {request.method} {request.url}")

    install(monkeypatch, handler)
    speech = adapter()
    first = asyncio.run(speech.synthesize("第一句"))
    second = asyncio.run(speech.synthesize("第二句"))
    for result in (first, second):
        assert isinstance(result, tuple) and len(result) == 2
        audio, media_type = result
        assert isinstance(audio, bytes) and audio
        assert media_type in AUDIO_TYPES
    assert first == (b"audio-1", "audio/wav")
    assert second == (b"audio-2", "audio/wav")


def test_unconfigured_capability_raises_plain_exception(monkeypatch):
    forbid_provider(monkeypatch)
    with pytest.raises(RuntimeError):
        asyncio.run(adapter(asr_model="").transcribe(b"wav", "audio/wav"))
    with pytest.raises(RuntimeError):
        asyncio.run(adapter(tts_model="").synthesize("你好"))


def test_secret_never_leaks_through_repr_or_errors(monkeypatch):
    secret = "sk-dashscope-ultra-secret-0123456789"
    speech = create_speech(make_settings(dashscope_key=SecretStr(secret)))
    assert speech is not None
    assert secret not in repr(speech)
    assert secret not in str(speech)

    install(monkeypatch, lambda request: httpx.Response(500, json={"message": "provider failed"}))
    with pytest.raises(httpx.HTTPStatusError) as caught:
        asyncio.run(speech.transcribe(b"wav", "audio/wav"))
    assert secret not in str(caught.value)
    assert "dashscope.aliyuncs.com" not in str(caught.value)

    with pytest.raises(ToolFailure) as unsupported:
        asyncio.run(speech.transcribe(b"wav", "audio/flac"))
    assert secret not in str(unsupported.value)
