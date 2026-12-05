"""Aliyun Bailian (DashScope) cloud ASR and TTS adapter using the official
real-time WebSocket protocols.

- ASR: Paraformer real-time (``paraformer-realtime-v2``) duplex WebSocket task.
- TTS: CosyVoice (``cosyvoice-v3-flash``) duplex WebSocket synthesis task.

Protocol references (official Aliyun Model Studio docs, retrieved 2026-12-05):

- https://help.aliyun.com/zh/model-studio/websocket-for-paraformer-real-time-service
- https://help.aliyun.com/zh/model-studio/paraformer-client-events
- https://help.aliyun.com/zh/model-studio/paraformer-server-events
- https://help.aliyun.com/zh/model-studio/cosyvoice-websocket-api
- https://help.aliyun.com/zh/model-studio/cosyvoice-client-events
- https://help.aliyun.com/zh/model-studio/cosyvoice-server-events

The server-side WebSocket endpoint is the documented Beijing legacy domain
``wss://dashscope.aliyuncs.com/api-ws/v1/inference`` (the newer
``{WorkspaceId}.cn-beijing.maas.aliyuncs.com`` domain requires a workspace ID
that the shared configuration does not provide).

Audio handling: the browser prefers a legal 16 kHz mono PCM16 WAV file. The WAV
container is parsed strictly with the standard library and only the PCM payload
is streamed to Paraformer (``format="pcm"``); a container header is never sent
as if it were audio. Non-WAV input requires an optional local ``ffmpeg`` for
compatibility conversion and is rejected with
``ToolFailure("speech_unsupported_format")`` when ffmpeg is unavailable (the core
API maps that to HTTP 415 so the UI can fall back to text).

Safety notes:
- The secret is read from ``SecretStr`` only to build the WebSocket
  ``Authorization`` header; it is never logged, stored or embedded in
  exception text.
- ASR audio for the optional ffmpeg path lives in an OS temporary directory that
  is removed after conversion; no audio is written inside the repository and no
  TTS audio is persisted.
- Provider failures, protocol violations and timeouts propagate as exceptions so
  the core API keeps owning 503/504 mapping. No transcript or audio is
  fabricated.

Verification status (2026-12-06): the official CN-Beijing WebSocket endpoints
above were exercised once each with the owner-configured credentials in the
authorised S4 minimum probe; Paraformer returned a transcript identical to the
CosyVoice-synthesised text and CosyVoice returned a parseable 16 kHz mono WAV
after container-size normalisation. Evidence is stored under
``reports/evaluation/s4-backend/``. Known environment limits (TLS-intercepting
proxy needs CA configuration, product default 8 s timeout on a high-latency
link) are reported in ``handover/s4-backend.md``; the automatic test suite uses
local WebSocket substitutes only and never makes real provider calls.
"""

from __future__ import annotations

import asyncio
import io
import json
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any
from uuid import uuid4

from websockets.asyncio.client import connect as websocket_connect
from websockets.exceptions import WebSocketException

from drivemind.config import Settings
from drivemind.core.registry import ToolFailure

WS_URI = "wss://dashscope.aliyuncs.com/api-ws/v1/inference"

# Must stay in sync with the core audio contract in ``drivemind.api``.
AUDIO_TYPES = frozenset({"audio/webm", "audio/ogg", "audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp4"})
WAV_TYPES = frozenset({"audio/wav", "audio/x-wav"})
DEFAULT_AUDIO_TYPE = "audio/wav"

ASR_FORMAT = "pcm"
ASR_SAMPLE_RATE_MIN = 8000
ASR_SAMPLE_RATE_MAX = 48000
PCM_CHUNK_BYTES = 3200  # 100 ms of 16 kHz mono PCM16
TTS_FORMAT = "wav"
TTS_SAMPLE_RATE = 16000
TTS_MEDIA_TYPE = "audio/wav"
DEFAULT_TTS_VOICE = "longanyang"
TTS_MAX_CHARS = 300
USER_AGENT = "drivemind-v3/1.0"

# Conservative unit prices verified from official docs on 2026-12-05 (CN Beijing):
# Paraformer realtime 0.00024 CNY/s (monthly free quota 36,000 s) and CosyVoice
# v3-flash 1 CNY / 10,000 input characters (no free quota). Used only to budget
# the small authorised live probe; never presented as a bill.
PARAFORMER_CNY_PER_SECOND = 0.00024
COSYVOICE_CNY_PER_CHARACTER = 1.0 / 10_000


class WavParseError(ValueError):
    """The WAV container is not PCM16 mono with a supported sample rate."""


def normalize_media_type(media_type: str) -> str:
    """Normalise a media type to ``type/subtype`` without parameters."""
    return (media_type or "").partition(";")[0].strip().lower()


def _sample_rate_ok(rate: int) -> bool:
    return ASR_SAMPLE_RATE_MIN <= rate <= ASR_SAMPLE_RATE_MAX


def parse_wav_pcm(audio: bytes) -> tuple[bytes, int]:
    """Strictly parse a PCM16 mono WAV container and return (frames, rate).

    Only the PCM payload is returned; the RIFF header is never streamed to the
    ASR service. Raises :class:`WavParseError` for unsupported WAV layouts.
    """
    try:
        with wave.open(io.BytesIO(audio), "rb") as container:
            channels = container.getnchannels()
            sample_width = container.getsampwidth()
            frame_rate = container.getframerate()
            compression = container.getcomptype()
            frame_count = container.getnframes()
            frames = container.readframes(frame_count)
    except (wave.Error, EOFError) as exc:
        raise WavParseError("invalid_wav_container") from exc
    if compression != "NONE" or sample_width != 2:
        raise WavParseError("wav_not_pcm16")
    if channels != 1:
        raise WavParseError("wav_not_mono")
    if not _sample_rate_ok(frame_rate):
        raise WavParseError("wav_rate_unsupported")
    if not frames:
        raise WavParseError("wav_empty")
    if frame_count * sample_width * channels != len(frames):
        raise WavParseError("wav_truncated")
    return frames, frame_rate


def normalize_wav_container(audio: bytes) -> bytes:
    """Rewrite streaming RIFF/WAVE placeholder sizes to the real byte counts.

    CosyVoice returns a complete WAV byte stream whose RIFF and ``data`` chunk
    sizes are placeholder maxima (for example ``0x7FFFFFBF``) because the audio
    is streamed. Browsers and strict WAV parsers expect real sizes, so the
    adapter rewrites only those two length fields; audio payload bytes are never
    altered. Non-WAV or malformed input is returned unchanged.
    """
    if len(audio) < 44 or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        return audio
    offset = 12
    while offset + 8 <= len(audio):
        chunk_id = audio[offset:offset + 4]
        size = int.from_bytes(audio[offset + 4:offset + 8], "little")
        if chunk_id == b"data":
            actual = len(audio) - (offset + 8)
            if actual <= 0:
                return audio
            rewritten = bytearray(audio)
            rewritten[4:8] = (len(audio) - 8).to_bytes(4, "little")
            rewritten[offset + 4:offset + 8] = actual.to_bytes(4, "little")
            return bytes(rewritten)
        if offset + 8 + size + (size & 1) > len(audio):
            return audio
        offset += 8 + size + (size & 1)
    return audio


def _wav_media_type(media_type: str) -> bool:
    return media_type in WAV_TYPES


class Speech:
    """DashScope adapter bound to one immutable ``Settings`` snapshot.

    ``ws_uri``/``asr_uri``/``tts_uri`` are internal hooks used by the local
    protocol substitute tests; product code must keep the defaults.
    """

    def __init__(self, settings: Settings, *, ws_uri: str | None = None,
                 asr_uri: str | None = None, tts_uri: str | None = None):
        self.settings = settings
        self.asr_model = (settings.asr_model or "").strip()
        self.tts_model = (settings.tts_model or "").strip()
        self.tts_voice = (settings.tts_voice or "").strip() or DEFAULT_TTS_VOICE
        self.ws_uri = ws_uri or WS_URI
        self.asr_uri = asr_uri or self.ws_uri
        self.tts_uri = tts_uri or self.ws_uri
        # Sanitised usage evidence for the authorised live probe; never secrets.
        self.last_asr_usage: dict[str, Any] | None = None
        self.last_tts_usage: dict[str, Any] | None = None

    def __repr__(self) -> str:
        # Never include the credential or the SecretStr value.
        return f"Speech(asr_model={self.asr_model!r}, tts_model={self.tts_model!r})"

    def _key(self) -> str:
        return self.settings.dashscope_key.get_secret_value()

    def _connect(self, uri: str):
        return websocket_connect(
            uri,
            additional_headers={
                "Authorization": f"Bearer {self._key()}",
                "user-agent": USER_AGENT,
            },
            open_timeout=self.settings.timeout_s,
            close_timeout=2.0,
            ping_interval=None,
            max_size=None,
        )

    @staticmethod
    def _event(message: str | bytes) -> tuple[str, dict[str, Any]]:
        if isinstance(message, (bytes, bytearray)):
            raise RuntimeError("unexpected_binary_event")
        try:
            payload = json.loads(message)
        except (ValueError, TypeError) as exc:
            raise RuntimeError("invalid_provider_event") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("invalid_provider_event")
        header = payload.get("header")
        if not isinstance(header, dict):
            raise RuntimeError("invalid_provider_event")
        return str(header.get("event") or ""), payload

    async def _await_task_started(self, ws, task_id: str) -> None:
        while True:
            name, event = self._event(await ws.recv())
            header = event["header"]
            if header.get("task_id") not in (None, task_id):
                raise RuntimeError("provider_task_mismatch")
            if name == "task-started":
                return
            if name == "task-failed":
                raise RuntimeError(f"provider_task_failed:{header.get('error_code') or 'unknown'}")
            # Tolerate unrelated informational events before task-started.

    @staticmethod
    def _require_text(value: Any, error: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise RuntimeError(error)
        return value

    # ------------------------------------------------------------------ ASR

    async def transcribe(self, audio: bytes, media_type: str) -> str:
        """Return the provider transcript; never invent or complete text."""
        normalized = normalize_media_type(media_type)
        if normalized not in AUDIO_TYPES:
            raise ToolFailure("speech_unsupported_format")
        if not audio:
            raise ValueError("empty audio")
        if not self.asr_model:
            raise RuntimeError("asr_not_configured")
        try:
            pcm, sample_rate = self._asr_pcm(audio, normalized)
        except WavParseError:
            raise ToolFailure("speech_unsupported_format") from None
        task_id = str(uuid4())
        run_task = {
            "header": {"action": "run-task", "task_id": task_id, "streaming": "duplex"},
            "payload": {
                "task_group": "audio",
                "task": "asr",
                "function": "recognition",
                "model": self.asr_model,
                "input": {},
                "parameters": {
                    "format": ASR_FORMAT,
                    "sample_rate": sample_rate,
                    "disfluency_removal_enabled": False,
                    "punctuation_prediction_enabled": True,
                    "semantic_punctuation_enabled": False,
                },
            },
        }
        finish_task = {
            "header": {"action": "finish-task", "task_id": task_id, "streaming": "duplex"},
            "payload": {"input": {}},
        }
        sentences: dict[int, str] = {}
        usage: dict[str, Any] | None = None
        try:
            async with asyncio.timeout(self.settings.timeout_s):
                async with self._connect(self.asr_uri) as ws:
                    await ws.send(json.dumps(run_task, ensure_ascii=False))
                    await self._await_task_started(ws, task_id)
                    for offset in range(0, len(pcm), PCM_CHUNK_BYTES):
                        await ws.send(pcm[offset:offset + PCM_CHUNK_BYTES])
                        await asyncio.sleep(0)
                    await ws.send(json.dumps(finish_task, ensure_ascii=False))
                    finished = False
                    while True:
                        try:
                            message = await ws.recv()
                        except WebSocketException:
                            break
                        if isinstance(message, (bytes, bytearray)):
                            continue  # ASR does not return audio frames
                        name, event = self._event(message)
                        header = event["header"]
                        if name == "task-finished":
                            finished = True
                            break
                        if name == "task-failed":
                            raise RuntimeError(
                                f"provider_task_failed:{header.get('error_code') or 'unknown'}")
                        if name != "result-generated":
                            continue
                        output = (event.get("payload") or {}).get("output") or {}
                        sentence = output.get("sentence")
                        if not isinstance(sentence, dict) or sentence.get("heartbeat"):
                            continue
                        text = sentence.get("text")
                        if not isinstance(text, str) or not text:
                            continue
                        begin_time = sentence.get("begin_time")
                        key = begin_time if isinstance(begin_time, int) else len(sentences)
                        sentences[key] = text
                        reported = output.get("usage")
                        if isinstance(reported, dict) and isinstance(reported.get("duration"), int):
                            usage = {"duration_s": reported["duration"]}
                    if not finished:
                        raise RuntimeError("asr_stream_closed")
        except ToolFailure:
            raise
        except TimeoutError:
            raise TimeoutError("speech_asr_timeout") from None
        except WebSocketException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            raise RuntimeError(f"asr_handshake_failed:{status}" if status else "asr_connection_failed") from None
        except OSError:
            raise RuntimeError("asr_connection_failed") from None
        transcript = "".join(sentences[key] for key in sorted(sentences)).strip()
        self.last_asr_usage = {
            "model": self.asr_model,
            "task_id": task_id,
            "audio_seconds_sent": round(len(pcm) / 2 / sample_rate, 3),
            "billable_duration_s": (usage or {}).get("duration_s"),
        }
        if not transcript:
            raise ValueError("empty transcript")
        return transcript

    def _asr_pcm(self, audio: bytes, media_type: str) -> tuple[bytes, int]:
        """Return strict PCM16 mono frames and sample rate, or raise WavParseError."""
        if _wav_media_type(media_type):
            try:
                return parse_wav_pcm(audio)
            except WavParseError:
                # A legal but non-PCM16/mono WAV may be converted by optional ffmpeg.
                return self._transcode_to_pcm(audio, ".wav")
        return self._transcode_to_pcm(audio, _suffix(media_type))

    def _transcode_to_pcm(self, audio: bytes, suffix: str) -> tuple[bytes, int]:
        executable = shutil.which("ffmpeg")
        if not executable:
            raise WavParseError("ffmpeg_unavailable")
        try:
            with tempfile.TemporaryDirectory(prefix="drivemind-asr-") as directory:
                source = Path(directory) / f"input{suffix}"
                target = Path(directory) / "output.wav"
                source.write_bytes(audio)
                completed = subprocess.run(
                    [
                        executable, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                        "-i", str(source), "-vn", "-ac", "1", "-ar", "16000",
                        "-sample_fmt", "s16", "-f", "wav", str(target),
                    ],
                    capture_output=True,
                    timeout=max(1.0, self.settings.timeout_s * 0.8),
                )
                if completed.returncode != 0 or not target.is_file():
                    raise WavParseError("ffmpeg_failed")
                return parse_wav_pcm(target.read_bytes())
        except (OSError, subprocess.SubprocessError) as exc:
            raise WavParseError("ffmpeg_failed") from exc

    # ------------------------------------------------------------------ TTS

    async def synthesize(self, text: str) -> tuple[bytes, str]:
        """Synthesize speech through CosyVoice and return ``(audio, media_type)``."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("empty text")
        if len(text) > TTS_MAX_CHARS:
            raise ValueError("text_too_long")
        if not self.tts_model:
            raise RuntimeError("tts_not_configured")
        task_id = str(uuid4())
        run_task = {
            "header": {"action": "run-task", "task_id": task_id, "streaming": "duplex"},
            "payload": {
                "task_group": "audio",
                "task": "tts",
                "function": "SpeechSynthesizer",
                "model": self.tts_model,
                "parameters": {
                    "text_type": "PlainText",
                    "voice": self.tts_voice,
                    "format": TTS_FORMAT,
                    "sample_rate": TTS_SAMPLE_RATE,
                    "volume": 50,
                    "rate": 1,
                    "pitch": 1,
                    "enable_ssml": False,
                },
                "input": {},
            },
        }
        continue_task = {
            "header": {"action": "continue-task", "task_id": task_id, "streaming": "duplex"},
            "payload": {"input": {"text": text}},
        }
        finish_task = {
            "header": {"action": "finish-task", "task_id": task_id, "streaming": "duplex"},
            "payload": {"input": {}},
        }
        audio = bytearray()
        usage: dict[str, Any] | None = None
        try:
            async with asyncio.timeout(self.settings.timeout_s):
                async with self._connect(self.tts_uri) as ws:
                    await ws.send(json.dumps(run_task, ensure_ascii=False))
                    await self._await_task_started(ws, task_id)
                    await ws.send(json.dumps(continue_task, ensure_ascii=False))
                    await ws.send(json.dumps(finish_task, ensure_ascii=False))
                    finished = False
                    while True:
                        try:
                            message = await ws.recv()
                        except WebSocketException:
                            break
                        if isinstance(message, (bytes, bytearray)):
                            audio.extend(message)
                            continue
                        name, event = self._event(message)
                        header = event["header"]
                        if name == "task-finished":
                            finished = True
                            payload = event.get("payload") or {}
                            reported = payload.get("usage")
                            if isinstance(reported, dict) and isinstance(reported.get("characters"), int):
                                usage = {"characters": reported["characters"]}
                            break
                        if name == "task-failed":
                            raise RuntimeError(
                                f"provider_task_failed:{header.get('error_code') or 'unknown'}")
                        # result-generated carries sentence metadata only; audio is binary.
                    if not finished:
                        raise RuntimeError("tts_stream_closed")
        except ToolFailure:
            raise
        except TimeoutError:
            raise TimeoutError("speech_tts_timeout") from None
        except WebSocketException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            raise RuntimeError(f"tts_handshake_failed:{status}" if status else "tts_connection_failed") from None
        except OSError:
            raise RuntimeError("tts_connection_failed") from None
        if not audio:
            raise ValueError("empty audio")
        raw = bytes(audio)
        normalized = normalize_wav_container(raw) if TTS_FORMAT == "wav" else raw
        self.last_tts_usage = {
            "model": self.tts_model,
            "task_id": task_id,
            "voice": self.tts_voice,
            "characters": (usage or {}).get("characters", len(text)),
            "audio_bytes": len(normalized),
            "container_normalized": normalized != raw,
        }
        return normalized, TTS_MEDIA_TYPE


def _suffix(media_type: str) -> str:
    return {
        "audio/webm": ".webm",
        "audio/ogg": ".ogg",
        "audio/mp4": ".mp4",
        "audio/mpeg": ".mp3",
    }.get(media_type, ".audio")


def create_speech(settings: Settings) -> Speech | None:
    """Build the adapter when a key and at least one speech model exist.

    Synchronous and I/O free. Mode is intentionally not inspected here: the
    core composition root decides whether LIVE mode should request an adapter.
    A partially configured adapter raises a plain exception for its missing
    capability at call time; the core API maps that to 503 instead of faking a
    transcript or audio.
    """
    if not settings.dashscope_key.get_secret_value().strip():
        return None
    if not (settings.asr_model or "").strip() and not (settings.tts_model or "").strip():
        return None
    return Speech(settings)
