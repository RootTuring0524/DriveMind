"""Validate recorded audio, send it to an operator-configured ASR provider, and discard it."""
import asyncio
import io
import json
import os
import wave
from uuid import UUID
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from time import monotonic

import httpx

from backend.api.v2_ports import PortError, SpeechIngress
from backend.speech.provider import Synthesizer, Transcriber, Transcription
from backend.speech.tts import PlaybackLedger
from contracts.v2.core import ErrorCode, ErrorDetail
from contracts.v2.events import MAX_AUDIO_BYTES, MAX_AUDIO_MS, AudioUpload, CancelRecording, SpeechEvent


def wav_duration(audio: bytes) -> float:
    with wave.open(io.BytesIO(audio)) as stream:
        if stream.getnchannels() not in {1, 2} or stream.getsampwidth() != 2 or not 8_000 <= stream.getframerate() <= 48_000:
            raise ValueError("Unsupported WAV encoding.")
        frames = stream.getnframes()
        if len(stream.readframes(frames)) != frames * stream.getnchannels() * stream.getsampwidth():
            raise ValueError("Incomplete WAV data.")
        return 1000 * frames / stream.getframerate()


async def compressed_duration(metadata: AudioUpload, audio: bytes) -> float:
    # Measured from packet timestamps because MediaRecorder often omits container duration.
    process = await asyncio.create_subprocess_exec(
        os.getenv("SPEECH_FFPROBE", "ffprobe"), "-v", "error", "-protocol_whitelist", "pipe",
        "-f", "matroska" if metadata.mime_type == "audio/webm" else "ogg", "-i", "pipe:0",
        "-show_entries", "stream=codec_type,codec_name:packet=pts_time,duration_time", "-of", "json",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(audio), 4)
    except (TimeoutError, asyncio.CancelledError):
        if process.returncode is None:
            process.kill()
        await process.wait()
        raise
    if process.returncode:
        raise ValueError("Invalid audio container.")
    decoded = json.loads(output)
    streams = decoded["streams"]
    if len(streams) != 1 or streams[0]["codec_type"] != "audio" or streams[0]["codec_name"] not in {"opus", "vorbis"}:
        raise ValueError("Unsupported audio codec.")
    packets = [(float(packet["pts_time"]), float(packet["duration_time"])) for packet in decoded["packets"]]
    return 1000 * (max(start + length for start, length in packets) - min(start for start, _ in packets))


async def verify_recording(metadata: AudioUpload, audio: bytes):
    if len(audio) > MAX_AUDIO_BYTES:
        raise PortError(413, ErrorCode.AUDIO_TOO_LARGE, "录音超过 5 MiB。")
    if len(audio) != metadata.size_bytes:
        raise PortError(400, ErrorCode.AUDIO_UNSUPPORTED, "录音字节数不符。")
    try:
        duration = wav_duration(audio) if metadata.mime_type == "audio/wav" else await compressed_duration(metadata, audio)
    except (TimeoutError, EOFError, wave.Error, OSError, ValueError, KeyError, TypeError):
        raise PortError(400, ErrorCode.AUDIO_UNSUPPORTED, "暂无法读取此音频格式。") from None
    if duration > MAX_AUDIO_MS:
        raise PortError(413, ErrorCode.AUDIO_TOO_LARGE, "录音超过 30 秒。")
    if not duration > 0 or abs(duration - metadata.duration_ms) > 1200:
        raise PortError(400, ErrorCode.AUDIO_UNSUPPORTED, "录音时长与实测不符。")


@dataclass(slots=True)
class Recognition:
    task: asyncio.Task[Transcription]
    cancelled: SpeechEvent | None = None


class SpeechAdapter(PlaybackLedger):
    def __init__(self, provider: Transcriber | None, synthesizer: Synthesizer | None = None):
        super().__init__(synthesizer)
        self.provider = provider
        self.active: dict[tuple[UUID, UUID], Recognition] = {}
        self.completed: OrderedDict[tuple[UUID, UUID], SpeechEvent | None] = OrderedDict()

        self._usable: OrderedDict[tuple[UUID, UUID], float] = OrderedDict()

    def ingress(self, *, trusted_playback: bool = False):
        if trusted_playback:
            return SpeechIngress(self, verify_recording, self.issue_playback, self.synthesize_playback,
                                 self.consume_transcript)
        return SpeechIngress(self, verify_recording)

    def consume_transcript(self, session_id: UUID, recording_id: UUID) -> None:
        if self._usable.pop((session_id, recording_id), 0) <= monotonic():
            raise PortError(403, ErrorCode.PERMISSION_DENIED, "当前会话没有可用的录音转写。")

    def _event(self, request, status, sequence, **fields):
        return SpeechEvent(type="speech_transcript", session_id=request.session_id, recording_id=request.recording_id,
                           timestamp=datetime.now(timezone.utc), status=status, sequence=sequence, **fields)

    async def transcribe(self, request: AudioUpload, audio: bytes) -> SpeechEvent:
        key = request.session_id, request.recording_id
        if (cancelled := self.completed.get(key)) is not None:
            return cancelled
        if key in self.active or key in self.completed:
            raise PortError(409, ErrorCode.ASR_ERROR, "录音已提交。")
        if self.provider is None:
            raise PortError(503, ErrorCode.ASR_ERROR, "尚未配置语音识别服务，请使用文字。")
        if len(self.active) >= 8:
            raise PortError(503, ErrorCode.ASR_ERROR, "语音识别繁忙，请使用文字。")
        recognition = Recognition(asyncio.create_task(self.provider.transcribe(request, audio)))
        self.active[key] = recognition
        try:
            transcript = await asyncio.wait_for(recognition.task, 18)
            status = "low_confidence" if transcript.confidence is not None and transcript.confidence < 0.65 else "final"
            event = self._event(request, status, 0, text=transcript.text, confidence=transcript.confidence)
        except asyncio.CancelledError:
            if recognition.cancelled is None:
                raise
            return recognition.cancelled
        except (TimeoutError, httpx.TimeoutException):
            event = self._event(request, "error", 0, error=ErrorDetail(
                code=ErrorCode.AUDIO_TIMEOUT, message="转写超时，请使用文字。",
            ))
        except (httpx.HTTPError, ValueError, AttributeError):
            event = self._event(request, "error", 0, error=ErrorDetail(
                code=ErrorCode.ASR_ERROR, message="转写失败，请使用文字。",
            ))
        finally:
            self.active.pop(key, None)
        if recognition.cancelled is not None:
            return recognition.cancelled
        self._remember(self.completed, key, None)
        if event.status in {"final", "low_confidence"}:
            self._remember(self._usable, key, monotonic() + 300)
        return event

    async def cancel(self, request: CancelRecording) -> SpeechEvent:
        key = request.session_id, request.recording_id
        self._usable.pop(key, None)
        previous = self.completed.get(key)
        if previous is not None and previous.status == "cancelled":
            return previous
        event = self._event(request, "cancelled", 1 if key in self.completed else 0)
        self._remember(self.completed, key, event)
        if (recognition := self.active.get(key)) is not None:
            recognition.cancelled = event
            recognition.task.cancel()
        return event

    async def revoke_session(self, session_id: UUID):
        tasks = []
        for key, recognition in tuple(self.active.items()):
            if key[0] == session_id:
                tasks.append(recognition.task)
        for records in (self._usable, self.completed):
            for key in tuple(records):
                if key[0] == session_id:
                    del records[key]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, *self.revoke_playback(session_id), return_exceptions=True)

    async def close(self):
        tasks = [recognition.task for recognition in self.active.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.close_playback()
