from typing import Protocol
from uuid import UUID

from contracts.v2.context import ContextSnapshot
from contracts.v2.core import ExecutionProfile, ServiceGrant
from contracts.v2.events import AudioUpload, CancelRecording, PlaybackControl, PlaybackReceipt, SpeechEvent
from contracts.v2.schemas import (
    ChatRequest, ChatResponse, EvaluationQuery, EvaluationReset, EvaluationResetResult, EvaluationResult,
)
from contracts.v2.tools import AuthorizedCall, ToolOutcome, ToolSpec
from contracts.v2.usage import TurnUsage


class Runtime(Protocol):
    async def query(self, request: ChatRequest) -> ChatResponse: ...


class UsageLedger(Protocol):
    """Restricted evidence only. Never store transport headers, credentials or private production payloads."""

    async def read_turn(self, request_id: UUID) -> TurnUsage: ...


class ContextStore(Protocol):
    async def read(self, session_id: UUID) -> ContextSnapshot: ...


class ToolRegistry(Protocol):
    def list(self, profile: ExecutionProfile) -> tuple[ToolSpec, ...]: ...


class SecureExecutor(Protocol):
    """One gate; bind/recheck versions under the simulator lock and keep network waits outside it."""

    async def execute(self, call: AuthorizedCall, profile: ExecutionProfile) -> ToolOutcome: ...


class BusinessService(Protocol):
    """Server-issued grants restrict authorized live traffic to approved HTTPS hosts."""

    async def call(self, call: AuthorizedCall, profile: ExecutionProfile, grant: ServiceGrant | None) -> ToolOutcome: ...


class SpeechService(Protocol):
    async def transcribe(self, request: AudioUpload, audio: bytes) -> SpeechEvent: ...
    async def cancel(self, request: CancelRecording) -> SpeechEvent: ...
    async def control_playback(self, request: PlaybackControl) -> None: ...
    async def record_playback(self, receipt: PlaybackReceipt) -> None: ...


class EvaluationAdapter(Protocol):
    """Runs queries through the same Runtime; the host provisions an independent evaluation sandbox."""

    async def query(self, request: EvaluationQuery) -> EvaluationResult: ...
    async def reset(self, request: EvaluationReset) -> EvaluationResetResult: ...
