"""Server-only transcription credentials and the fixed OpenAI audio endpoint."""
import os
from dataclasses import dataclass
from typing import Protocol

import httpx

from contracts.v2.events import AudioUpload


@dataclass(frozen=True, slots=True)
class Transcription:
    text: str
    confidence: float | None = None


class Transcriber(Protocol):
    async def transcribe(self, metadata: AudioUpload, audio: bytes) -> Transcription: ...


class OpenAITranscriber:
    endpoint = "https://api.openai.com/v1/audio/transcriptions"

    def __init__(self, client: httpx.AsyncClient, key: str, model: str = "gpt-4o-mini-transcribe"):
        if not key.strip() or model not in {"gpt-4o-mini-transcribe", "gpt-4o-transcribe", "whisper-1"}:
            raise ValueError("Set a valid server-side speech key and supported transcription model.")
        self.client, self.key, self.model = client, key, model

    @classmethod
    def from_environment(cls, client: httpx.AsyncClient):
        return cls(client, os.environ["SPEECH_OPENAI_API_KEY"],
                   os.getenv("SPEECH_OPENAI_MODEL", "gpt-4o-mini-transcribe"))

    async def transcribe(self, metadata: AudioUpload, audio: bytes) -> Transcription:
        extension = metadata.mime_type.split("/")[1]
        result = await self.client.post(
            self.endpoint, headers={"Authorization": f"Bearer {self.key}"},
            files={"file": (f"recording.{extension}", audio, metadata.mime_type)},
            data={"model": self.model, "response_format": "json"}, follow_redirects=False, timeout=15,
        )
        result.raise_for_status()
        value = result.json().get("text")
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Empty transcription.")
        return Transcription(value.strip()[:2000])


@dataclass(frozen=True, slots=True)
class AudioClip:
    audio: bytes
    mime_type: str


class Synthesizer(Protocol):
    async def synthesize(self, text: str) -> AudioClip: ...
