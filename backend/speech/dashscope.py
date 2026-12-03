"""Paraformer and CosyVoice over the fixed DashScope duplex WebSocket API."""

import asyncio
import json
import logging
import os
import re
import ssl
from uuid import uuid4

from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus, WebSocketException

from backend.speech.provider import AudioClip, Transcription
from backend.upstream import upstream_proxy
from contracts.v2.events import MAX_AUDIO_BYTES, MAX_AUDIO_MS, AudioUpload

LOGGER = logging.getLogger(__name__)

ENDPOINT = "wss://dashscope.aliyuncs.com/api-ws/v1/inference"
SAMPLE_RATE = 16000
FRAME_SIZE = 12800
MAX_SYNTHESIS_BYTES = 2 * 1024 * 1024


async def pcm_audio(metadata: AudioUpload, audio: bytes) -> bytes:
    if not audio or len(audio) != metadata.size_bytes or len(audio) > MAX_AUDIO_BYTES:
        raise ValueError("Invalid recording length.")
    demuxer = {"audio/webm": "matroska", "audio/ogg": "ogg", "audio/wav": "wav"}[metadata.mime_type]
    process = await asyncio.create_subprocess_exec(
        os.getenv("SPEECH_FFMPEG", "ffmpeg"), "-nostdin", "-v", "error", "-protocol_whitelist", "pipe",
        "-f", demuxer, "-i", "pipe:0", "-map", "0:a:0", "-t", "30.05", "-ac", "1",
        "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(audio), 5)
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.wait()
    if process.returncode or not output or len(output) > 2 * SAMPLE_RATE * MAX_AUDIO_MS // 1000:
        raise ValueError("Unable to decode a bounded PCM recording.")
    return output


class _Task:
    def __init__(self, socket):
        self.socket = socket
        self.id = uuid4().hex

    async def send(self, action: str, payload: dict):
        await self.socket.send(json.dumps({
            "header": {"action": action, "task_id": self.id, "streaming": "duplex"},
            "payload": payload,
        }, ensure_ascii=False))

    async def receive(self):
        frame = await self.socket.recv()
        if isinstance(frame, bytes):
            return "binary", frame
        value = json.loads(frame)
        header = value["header"]
        if header["task_id"] != self.id or header["event"] == "task-failed":
            raise ValueError("DashScope rejected the speech task.")
        if header["event"] not in {"task-started", "result-generated", "task-finished"}:
            raise ValueError("Unexpected DashScope event.")
        return header["event"], value.get("payload", {})

    async def start(self, kind: str, function: str, model: str, parameters: dict):
        await self.send("run-task", {
            "task_group": "audio", "task": kind, "function": function,
            "model": model, "parameters": parameters, "input": {},
        })
        event, _ = await self.receive()
        if event != "task-started":
            raise ValueError("DashScope did not initialize the speech task.")

    async def finish(self):
        await self.send("finish-task", {"input": {}})


class _Provider:
    def __init__(self, key: str, model: str, connector=connect):
        if not key.strip() or any(character in key for character in "\r\n"):
            raise ValueError("Set a valid server-side DashScope key.")
        self._key = key
        self.model = model
        self._connect = connector

    def log_failure(self, stage: str, error: Exception):
        status = error.response.status_code if isinstance(error, InvalidStatus) else None
        LOGGER.warning("DashScope speech failed at %s (%s, HTTP status=%s)", stage, type(error).__name__, status)

    def connection(self):
        proxy = upstream_proxy()
        tls = {"ssl": ssl.create_default_context()} if proxy else {}
        return self._connect(ENDPOINT, additional_headers={"Authorization": f"Bearer {self._key}"},
                             open_timeout=6, close_timeout=1, max_size=MAX_SYNTHESIS_BYTES, proxy=proxy, **tls)


class ParaformerTranscriber(_Provider):
    def __init__(self, key: str, model: str = "paraformer-realtime-v2", connector=connect):
        if model not in {"paraformer-realtime-v1", "paraformer-realtime-v2"}:
            raise ValueError("Select a supported Paraformer realtime model.")
        super().__init__(key, model, connector)

    async def transcribe(self, metadata: AudioUpload, audio: bytes) -> Transcription:
        stage = "asr_decode"
        try:
            async with asyncio.timeout(17):
                audio = await pcm_audio(metadata, audio)
                stage = "asr_connect"
                async with self.connection() as socket:
                    stage = "asr_start"
                    task = _Task(socket)
                    await task.start("asr", "recognition", self.model, {"format": "pcm", "sample_rate": SAMPLE_RATE})
                    stage = "asr_upload"
                    for start in range(0, len(audio), FRAME_SIZE):
                        await socket.send(audio[start:start + FRAME_SIZE])
                    await task.finish()
                    stage = "asr_result"
                    final: dict[tuple[object, object], str] = {}
                    while True:
                        event, payload = await task.receive()
                        if event == "task-finished":
                            break
                        if event != "result-generated":
                            raise ValueError("Unexpected recognition event.")
                        sentence = payload.get("output", {}).get("sentence") or {}
                        if sentence.get("end_time") is not None and isinstance(sentence.get("text"), str):
                            final[(sentence.get("begin_time"), sentence["end_time"])] = sentence["text"]
                    text = "".join(final.values()).strip()
                    if not text:
                        raise ValueError("No final recognition result.")
                    return Transcription(text[:2000])
        except TimeoutError as error:
            self.log_failure(stage, error)
            raise
        except (WebSocketException, OSError, AttributeError, KeyError, TypeError, ValueError) as error:
            self.log_failure(stage, error)
            raise ValueError("DashScope transcription unavailable.") from None


class CosyVoiceSynthesizer(_Provider):
    def __init__(self, key: str, model: str = "cosyvoice-v1", voice: str = "longxiaochun", connector=connect):
        if not re.fullmatch(r"cosyvoice-v[1-3](?:-[a-z0-9]+)?", model) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", voice):
            raise ValueError("Set a supported CosyVoice model and voice.")
        super().__init__(key, model, connector)
        self.voice = voice

    async def synthesize(self, text: str) -> AudioClip:
        if not text.strip() or len(text) > 400:
            raise ValueError("Speech text is outside the allowed size.")
        stage = "tts_connect"
        try:
            async with asyncio.timeout(15):
                async with self.connection() as socket:
                    stage = "tts_start"
                    task = _Task(socket)
                    await task.start("tts", "SpeechSynthesizer", self.model, {
                        "text_type": "PlainText", "voice": self.voice, "format": "mp3", "sample_rate": 22050,
                    })
                    await task.send("continue-task", {"input": {"text": text}})
                    await task.finish()
                    stage = "tts_result"
                    audio = bytearray()
                    while True:
                        event, payload = await task.receive()
                        if event == "binary":
                            if len(audio) + len(payload) > MAX_SYNTHESIS_BYTES:
                                raise ValueError("Synthesis audio exceeds the limit.")
                            audio.extend(payload)
                        elif event == "task-finished":
                            break
                        elif event != "result-generated":
                            raise ValueError("Unexpected synthesis event.")
                    if not (audio.startswith(b"ID3") or len(audio) > 1 and audio[0] == 255 and audio[1] & 224 == 224):
                        raise ValueError("No MP3 audio was produced.")
                    return AudioClip(bytes(audio), "audio/mpeg")
        except TimeoutError as error:
            self.log_failure(stage, error)
            raise
        except (WebSocketException, OSError, AttributeError, KeyError, TypeError, ValueError) as error:
            self.log_failure(stage, error)
            raise ValueError("DashScope synthesis unavailable.") from None
