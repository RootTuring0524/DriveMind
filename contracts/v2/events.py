from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from contracts.schemas import Contract, StrictNonnegative, Text
from contracts.v2.context import ServerResultSet
from contracts.v2.core import ErrorDetail
from contracts.v2.music import MusicPlayerReceipt, MusicPlayerState, MusicSubscribe
from contracts.v2.vehicle import VehicleCursor, VehicleSnapshot

MAX_AUDIO_BYTES = 5 * 1024 * 1024
MAX_AUDIO_MS = 30_000
AudioMime = Literal["audio/webm", "audio/ogg", "audio/wav"]
SpokenText = Annotated[str, Field(min_length=1, max_length=400)]


class AudioUpload(Contract):
    """Metadata for a bounded multipart audio upload. Size/duration require server checks against bytes."""

    session_id: UUID
    recording_id: UUID
    mime_type: AudioMime
    size_bytes: Annotated[int, Field(strict=True, ge=1, le=MAX_AUDIO_BYTES)]
    duration_ms: Annotated[int, Field(strict=True, ge=1, le=MAX_AUDIO_MS)]


class CancelRecording(Contract):
    session_id: UUID
    recording_id: UUID


class SpeechEvent(Contract):
    type: Literal["speech_transcript"]
    session_id: UUID
    recording_id: UUID
    sequence: StrictNonnegative
    timestamp: AwareDatetime
    status: Literal["partial", "final", "low_confidence", "cancelled", "error"]
    text: Text | None = None
    confidence: Annotated[float, Field(strict=True, ge=0, le=1)] | None = None
    error: ErrorDetail | None = None

    @model_validator(mode="after")
    def check_transcript(self) -> Self:
        if (self.status in {"partial", "final", "low_confidence"}) != (self.text is not None):
            raise ValueError("only transcript events include editable text")
        if self.text is None and self.confidence is not None:
            raise ValueError("only transcript events include confidence")
        if (self.status == "error") != (self.error is not None):
            raise ValueError("only error events carry an error")
        return self


class SpokenReply(Contract):
    playback_id: UUID
    spoken_text: SpokenText


class PlaybackControl(Contract):
    session_id: UUID
    playback_id: UUID
    action: Literal["stop", "interrupt"]


class PlaybackReceipt(Contract):
    type: Literal["playback_receipt"]
    session_id: UUID
    playback_id: UUID
    sequence: StrictNonnegative
    timestamp: AwareDatetime
    status: Literal["started", "completed", "stopped", "interrupted", "error"]
    error: ErrorDetail | None = None

    @model_validator(mode="after")
    def check_error(self) -> Self:
        if (self.status == "error") != (self.error is not None):
            raise ValueError("only playback errors carry an error")
        return self


class VehicleSubscribe(Contract):
    type: Literal["vehicle_subscribe"]
    after: VehicleCursor | None = None


class VehicleEvent(Contract):
    type: Literal["vehicle_state"]
    reason: Literal["initial", "reconnect", "update"]
    timestamp: AwareDatetime
    state: VehicleSnapshot

    @model_validator(mode="after")
    def check_snapshot_time(self) -> Self:
        if self.timestamp < self.state.timestamp or (self.reason == "update" and self.state.version == 0):
            raise ValueError("vehicle event must describe an existing snapshot or a committed update")
        return self


class UIEvent(Contract):
    type: Literal["ui_result_set"]
    timestamp: AwareDatetime
    result_set: ServerResultSet


class MediaEvent(MusicPlayerState):
    type: Literal["media_playback"]
    timestamp: AwareDatetime


ServerEvent = Annotated[VehicleEvent | UIEvent | MediaEvent | SpeechEvent, Field(discriminator="type")]
ClientEvent = Annotated[PlaybackReceipt | MusicPlayerReceipt | MusicSubscribe | VehicleSubscribe, Field(discriminator="type")]
