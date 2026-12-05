"""Aliyun Bailian (DashScope) cloud ASR/TTS service adapter.

The DSH team owns this provider only; the public HTTP entry points, request
validation and status mapping stay in the core-owned ``drivemind.api`` module.
``create_speech`` is a synchronous, side-effect-free factory that returns
``None`` when DashScope is not configured.

Provider protocol status: PROTOCOL SUBSTITUTE VERIFIED ONLY. Every endpoint and
payload below follows the DashScope OpenAI-compatible ASR wire and the
asynchronous TTS task wire agreed with the core team, exercised exclusively
against ``httpx.MockTransport`` stand-ins. No real DashScope key, network call
or billed request has been verified yet; do not report this adapter as a
verified production integration until the owner runs a controlled check.

Safety notes:
- The secret is read from ``SecretStr`` only to build request headers, never
  logged, stored or embedded in exception text.
- ASR audio for the ffmpeg path lives in an OS temporary directory that is
  removed after conversion; nothing is written inside the repository.
- The TTS result is kept in memory; no audio file is persisted.
- Provider HTTP failures and timeouts propagate as ``httpx`` exceptions so the
  core API keeps owning 503/504 mapping. No transcript or audio is fabricated.
"""

from __future__ import annotations

import asyncio
import base64
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from drivemind.config import Settings
from drivemind.core.registry import ToolFailure

ASR_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
TTS_URL = "https://dashscope.aliyuncs.com/api/v1/services/aigc/text2speech/speech-synthesis"
TASK_URL = "https://dashscope.aliyuncs.com/api/v1/tasks/{task_id}"

# Must stay in sync with the core audio contract in ``drivemind.api``.
AUDIO_TYPES = frozenset({"audio/webm", "audio/ogg", "audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp4"})
DIRECT_FORMATS = {"audio/wav": "wav", "audio/x-wav": "wav", "audio/mpeg": "mp3"}
TRANSCODE_TYPES = frozenset({"audio/webm", "audio/ogg", "audio/mp4"})
DEFAULT_AUDIO_TYPE = "audio/wav"
POLL_INTERVAL_S = 0.4
POLL_BUDGET_RATIO = 0.8
_TASK_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def normalize_media_type(media_type: str) -> str:
    """Normalise a media type to ``type/subtype`` without parameters."""
    return (media_type or "").partition(";")[0].strip().lower()


def _data_uri(audio: bytes, audio_format: str) -> str:
    encoded = base64.b64encode(audio).decode("ascii")
    return f"data:audio/{audio_format};base64,{encoded}"


def _message_text(content: object) -> str:
    """Extract transcript text from a str or a list of message content parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            part["text"] for part in content
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ]
        return "".join(parts)
    return ""


def _task_id(data: object) -> str:
    try:
        value = data["output"]["task_id"]  # type: ignore[index]
    except (KeyError, TypeError):
        raise ValueError("tts_task_invalid") from None
    if not isinstance(value, str) or not _TASK_ID.fullmatch(value):
        raise ValueError("tts_task_invalid")
    return value


def _task_output(data: object) -> dict:
    try:
        output = data["output"]  # type: ignore[index]
    except (KeyError, TypeError):
        raise ValueError("tts_task_invalid") from None
    if not isinstance(output, dict):
        raise ValueError("tts_task_invalid")
    return output


def _https_audio_url(url: object) -> str:
    """Accept only an absolute https audio URL; redirects are never followed."""
    if not isinstance(url, str) or not url:
        raise ValueError("tts_audio_url_invalid")
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.netloc:
        raise ValueError("tts_audio_url_invalid")
    return url


def _audio_media_type(header_value: str | None) -> str:
    normalized = normalize_media_type(header_value or "")
    return normalized if normalized in AUDIO_TYPES else DEFAULT_AUDIO_TYPE


def _raise_provider_status(response: httpx.Response) -> None:
    """Raise an httpx status error whose message carries no provider URL.

    The exception type, request and response stay available to the caller, but
    the default httpx message would embed the full endpoint URL, which the
    adapter contract forbids in error text.
    """
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise httpx.HTTPStatusError(
            f"speech_provider_error status={exc.response.status_code}",
            request=exc.request,
            response=exc.response,
        ) from None


class Speech:
    """DashScope adapter bound to one immutable ``Settings`` snapshot."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.asr_model = (settings.asr_model or "").strip()
        self.tts_model = (settings.tts_model or "").strip()
        self.tts_voice = (settings.tts_voice or "").strip()

    def __repr__(self) -> str:
        # Never include the credential or the SecretStr value.
        return f"Speech(asr_model={self.asr_model!r}, tts_model={self.tts_model!r})"

    def _key(self) -> str:
        return self.settings.dashscope_key.get_secret_value()

    def _client(self) -> httpx.AsyncClient:
        # A fresh client per call keeps the adapter free of shared mutable
        # state and cross-event-loop connection pools.
        return httpx.AsyncClient(timeout=self.settings.timeout_s, follow_redirects=False)

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key()}"}

    async def transcribe(self, audio: bytes, media_type: str) -> str:
        """Return the provider transcript; never invent or complete text."""
        normalized = normalize_media_type(media_type)
        if normalized not in AUDIO_TYPES:
            raise ToolFailure("speech_unsupported_format")
        if not audio:
            raise ValueError("empty audio")
        if not self.asr_model:
            raise RuntimeError("asr_not_configured")
        payload, audio_format = self._asr_audio(audio, normalized)
        body = {
            "model": self.asr_model,
            "messages": [{
                "role": "user",
                "content": [{
                    "type": "input_audio",
                    "input_audio": {"data": _data_uri(payload, audio_format), "format": audio_format},
                }],
            }],
        }
        async with self._client() as client:
            response = await client.post(ASR_URL, headers=self._auth_headers(), json=body)
            _raise_provider_status(response)
            data = response.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ValueError("invalid transcript response") from None
        transcript = _message_text(content).strip()
        if not transcript:
            raise ValueError("empty transcript")
        return transcript

    def _asr_audio(self, audio: bytes, media_type: str) -> tuple[bytes, str]:
        audio_format = DIRECT_FORMATS.get(media_type)
        if audio_format is not None:
            return audio, audio_format
        if media_type not in TRANSCODE_TYPES:
            raise ToolFailure("speech_unsupported_format")
        # webm/ogg/mp4 are not accepted directly by the ASR wire; convert via
        # the local ffmpeg binary, or fail explicitly when it is unavailable.
        return self._transcode(audio), "wav"

    def _transcode(self, audio: bytes) -> bytes:
        executable = shutil.which("ffmpeg")
        if not executable:
            raise ToolFailure("speech_unsupported_format")
        try:
            with tempfile.TemporaryDirectory(prefix="drivemind-asr-") as directory:
                source = Path(directory) / "input.audio"
                target = Path(directory) / "output.wav"
                source.write_bytes(audio)
                completed = subprocess.run(
                    [
                        executable, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                        "-i", str(source), "-vn", "-ar", "16000", "-ac", "1", "-f", "wav", str(target),
                    ],
                    capture_output=True,
                    timeout=self.settings.timeout_s,
                )
                if completed.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
                    raise ToolFailure("speech_unsupported_format")
                return target.read_bytes()
        except (OSError, subprocess.SubprocessError):
            raise ToolFailure("speech_unsupported_format") from None

    async def synthesize(self, text: str) -> tuple[bytes, str]:
        """Run the DashScope async TTS task and return ``(audio, media_type)``."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("empty text")
        if not self.tts_model:
            raise RuntimeError("tts_not_configured")
        task_input: dict[str, object] = {"text": text}
        if self.tts_voice:
            task_input["voice"] = self.tts_voice
        body = {"model": self.tts_model, "input": task_input, "parameters": {"format": "wav"}}
        headers = {**self._auth_headers(), "X-DashScope-Async": "enable"}
        async with self._client() as client:
            created = await client.post(TTS_URL, headers=headers, json=body)
            _raise_provider_status(created)
            task_id = _task_id(created.json())
            audio_url = await self._poll_task(client, task_id)
            # The audio URL is a provider-signed link on another host; never
            # send the Authorization header to it.
            audio_response = await client.get(audio_url)
            if not audio_response.is_success:
                raise RuntimeError("tts_download_failed")
            if not audio_response.content:
                raise ValueError("empty audio")
            audio = audio_response.content
            media_type = _audio_media_type(audio_response.headers.get("content-type"))
        return audio, media_type

    async def _poll_task(self, client: httpx.AsyncClient, task_id: str) -> str:
        deadline = time.monotonic() + self.settings.timeout_s * POLL_BUDGET_RATIO
        url = TASK_URL.format(task_id=task_id)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("speech_poll_timeout")
            response = await client.get(url, headers=self._auth_headers())
            _raise_provider_status(response)
            output = _task_output(response.json())
            status = output.get("task_status")
            if status == "SUCCEEDED":
                return _https_audio_url(output.get("audio_url"))
            if status == "FAILED":
                raise RuntimeError("tts_failed")
            await asyncio.sleep(min(POLL_INTERVAL_S, remaining))


def create_speech(settings: Settings) -> Speech | None:
    """Build the adapter when a key and at least one speech model exist.

    Synchronous and I/O free. Mode is intentionally not inspected here: the
    core composition root decides whether LIVE mode should request an adapter.
    A partially configured adapter raises a plain exception for its missing
    capability at call time; the core API maps that to 503 instead of faking
    a transcript or audio.
    """
    if not settings.dashscope_key.get_secret_value().strip():
        return None
    if not (settings.asr_model or "").strip() and not (settings.tts_model or "").strip():
        return None
    return Speech(settings)
