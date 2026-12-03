import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import partial
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from starlette.requests import HTTPConnection

from backend.agent.runtime_v2 import Principal, RuntimePorts, RuntimeV2
from contracts.v2.context import ServerResultSet
from contracts.v2.core import ErrorCode, ErrorDetail, EvaluationSandbox, RunMode
from contracts.v2.events import AudioUpload, ServerEvent, SpokenReply, UIEvent, VehicleEvent
from contracts.v2.interfaces import MusicService, SpeechService, VehicleStateReader
from contracts.v2.music import MusicSubscribe
from contracts.v2.schemas import (
    ActualToolCall, ChatRequest, EvaluationQuery, EvaluationReset, EvaluationResetResult, EvaluationResult,
)
from contracts.v2.vehicle import VehicleInitialState


if TYPE_CHECKING:
    from backend.speech.provider import AudioClip


class PortError(Exception):
    def __init__(self, status: int, code: ErrorCode, message: str) -> None:
        super().__init__(code.value)
        self.status = status
        self.error = ErrorDetail(code=code, message=message)


def required(port):
    if port is None:
        raise PortError(503, ErrorCode.TOOL_UNAVAILABLE, "此组件尚未装配。")
    return port


@dataclass(frozen=True, slots=True)
class SpeechIngress:
    service: SpeechService
    # The audio implementation measures content and checks permissions; metadata alone does not establish either.
    verify: Callable[[AudioUpload, bytes], Awaitable[None]]
    issue_playback: Callable[[UUID, SpokenReply], None] | None = None
    synthesize_playback: Callable[[UUID, UUID], Awaitable["AudioClip"]] | None = None
    consume_transcript: Callable[[UUID, UUID], None] | None = None


@dataclass(frozen=True, slots=True)
class SandboxInstance:
    runtime: RuntimeV2
    vehicle: VehicleStateReader | None = None


SandboxFactory = Callable[[EvaluationSandbox, VehicleInitialState | None], Awaitable[SandboxInstance]]


@dataclass(frozen=True, slots=True)
class AccessScope:
    """Requested scope. The host authenticates the peer and decides access independently of these identifiers."""

    operation: str
    session_id: UUID | None = None
    resource_id: UUID | str | None = None
    player_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class V2Ports:
    runtime: RuntimePorts | None = None
    vehicle: VehicleStateReader | None = None
    vehicle_updates: Callable[[], AbstractAsyncContextManager[asyncio.Queue[VehicleEvent]]] | None = None
    music: MusicService | None = None
    bind_player: Callable[[UUID, UUID], Awaitable[None]] | None = None
    music_asset: Callable[[UUID, str], Awaitable[tuple[str, bytes] | None]] | None = None
    speech: SpeechIngress | None = None
    sandbox_factory: SandboxFactory | None = None
    authorize: Callable[[HTTPConnection, AccessScope], Awaitable[Principal | None]] | None = None
    unbind_player: Callable[[UUID, UUID], Awaitable[None]] | None = None
    isolated_evaluation: bool = False

    @asynccontextmanager
    async def player_connection(self, subscription: MusicSubscribe):
        # Resolve both halves before binding. B's service accepts the frozen subscribe object.
        if self.unbind_player is None:
            release = partial(required(getattr(self.music, "unbind_player", None)), subscription)
        else:
            release = partial(self.unbind_player, subscription.session_id, subscription.player_id)
        if self.bind_player is None:
            await required(getattr(self.music, "bind_player", None))(subscription)
        else:
            await self.bind_player(subscription.session_id, subscription.player_id)
        try:
            yield
        finally:
            await release()


class EventHub:
    def __init__(self) -> None:
        self._subscribers: dict[UUID, set[asyncio.Queue[ServerEvent]]] = {}

    @asynccontextmanager
    async def subscribe(self, session_id: UUID | None):
        queue: asyncio.Queue[ServerEvent] = asyncio.Queue(maxsize=32)
        if session_id is not None:
            self._subscribers.setdefault(session_id, set()).add(queue)
        try:
            yield queue
        finally:
            if session_id is not None:
                subscribers = self._subscribers[session_id]
                subscribers.remove(queue)
                if not subscribers:
                    del self._subscribers[session_id]

    @staticmethod
    def enqueue(queue: asyncio.Queue, event: ServerEvent) -> None:
        if queue.full():
            queue.get_nowait()
        queue.put_nowait(event)

    def publish(self, session_id: UUID, event: ServerEvent) -> None:
        for queue in self._subscribers.get(session_id, ()):
            self.enqueue(queue, event)

    def publish_view(self, view: ServerResultSet) -> None:
        self.publish(view.session_id, UIEvent(type="ui_result_set", timestamp=datetime.now(timezone.utc), result_set=view))


@dataclass(slots=True)
class SandboxEntry:
    scope: EvaluationSandbox
    instance: SandboxInstance
    lock: asyncio.Lock


class RuntimeEvaluation:
    def __init__(
        self, runtime: RuntimeV2, factory: SandboxFactory | None, vehicle: VehicleStateReader | None = None,
    ) -> None:
        self.runtime = runtime
        self._factory = factory
        self._vehicle = vehicle
        self._entries: dict[UUID, SandboxEntry] = {}
        self._creation_lock = asyncio.Lock()

    async def provision(self, session_id: UUID) -> EvaluationSandbox:
        if self.runtime.profile.mode == RunMode.LIVE:
            raise PortError(403, ErrorCode.PERMISSION_DENIED, "实时模式不开放评测沙盒。")
        async with self._creation_lock:
            if len(self._entries) >= 16:
                raise PortError(503, ErrorCode.BUDGET_EXCEEDED, "评测沙盒已满。")
            scope = EvaluationSandbox(sandbox_id=uuid4(), session_id=session_id)
            instance = await self._new_instance(scope, None)
            self._entries[scope.sandbox_id] = SandboxEntry(scope=scope, instance=instance, lock=asyncio.Lock())
        return scope

    async def release_session(self, session_id: UUID) -> None:
        async with self._creation_lock:
            for sandbox_id, entry in tuple(self._entries.items()):
                if entry.scope.session_id == session_id:
                    del self._entries[sandbox_id]

    async def _new_instance(
        self, scope: EvaluationSandbox, state: VehicleInitialState | None,
    ) -> SandboxInstance:
        instance = await required(self._factory)(scope, state)
        occupied = [self.runtime, *(entry.instance.runtime for entry in self._entries.values())]
        vehicles = [self._vehicle, *(entry.instance.vehicle for entry in self._entries.values())]
        if instance.vehicle is not None:
            provided = await instance.vehicle.snapshot()
            if provided.version != 0:
                raise PortError(503, ErrorCode.TOOL_UNAVAILABLE, "评测沙盒须从独立初态开始。")
            for vehicle in vehicles:
                if vehicle is not None and (vehicle is instance.vehicle or (await vehicle.snapshot()).stream_id == provided.stream_id):
                    raise PortError(503, ErrorCode.TOOL_UNAVAILABLE, "评测沙盒复用了车辆状态流。")
        if instance.runtime.profile != self.runtime.profile or any(
            instance.runtime.context is runtime.context or instance.runtime.ledger is runtime.ledger
            for runtime in occupied
        ):
            raise PortError(503, ErrorCode.TOOL_UNAVAILABLE, "评测沙盒没有独立运行状态。")
        return instance

    def _scope(self, requested: EvaluationSandbox) -> SandboxEntry:
        entry = self._entries.get(requested.sandbox_id)
        if entry is None or entry.scope != requested:
            raise PortError(403, ErrorCode.PERMISSION_DENIED, "评测沙盒与会话不匹配。")
        return entry

    async def query(self, request: EvaluationQuery, *, principal: Principal | None = None) -> EvaluationResult:
        try:
            grant = self.runtime.principal(principal)
            if request.sandbox is None:
                request.validate_for(self.runtime.profile, None)
                turn = await self.runtime.run(self._chat(request), grant)
            else:
                if self.runtime.profile.mode == RunMode.LIVE:
                    raise PortError(403, ErrorCode.PERMISSION_DENIED, "实时模式不开放评测沙盒。")
                entry = self._scope(request.sandbox)
                request.validate_for(self.runtime.profile, entry.scope)
                async with entry.lock:
                    turn = await entry.instance.runtime.run(self._chat(request), grant, fault=request.fault)
        except ValueError:
            raise PortError(403, ErrorCode.PERMISSION_DENIED, "评测模式、域或会话与服务端配置不匹配。") from None
        response = turn.response
        report = response.execution
        usage = turn.evidence.usage()
        actual = () if report is None else tuple(
            ActualToolCall(call=step.call, outcome=outcome)
            for step, outcome in zip(report.plan.steps, report.outcomes, strict=True) if outcome.attempted
        )
        result = EvaluationResult(
            **response.model_dump(), action="query", actual_calls=actual, input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens, llm_calls=usage.llm_calls, usage_complete=usage.usage_complete,
            trace=tuple(turn.evidence.trace), latency_ms=turn.latency_ms,
        )
        result.validate_usage(usage)
        return result

    async def reset(self, request: EvaluationReset) -> EvaluationResetResult:
        entry = self._scope(request.sandbox)
        try:
            request.validate_for(self.runtime.profile, entry.scope)
        except ValueError:
            raise PortError(403, ErrorCode.PERMISSION_DENIED, "评测重置仅限已绑定的隔离实例。") from None
        async with entry.lock, self._creation_lock:
            current = await required(entry.instance.vehicle).snapshot()
            instance = await self._new_instance(entry.scope, request.initial_state)
            state = await required(instance.vehicle).snapshot()
            if state.stream_id == current.stream_id or state.version != 0:
                raise PortError(503, ErrorCode.TOOL_UNAVAILABLE, "评测重置未建立全新的车辆状态流。")
            entry.instance = instance
            return EvaluationResetResult(action="reset", request_id=request.request_id, sandbox=entry.scope, state=state)

    @staticmethod
    def _chat(request: EvaluationQuery) -> ChatRequest:
        return ChatRequest.model_validate(request.model_dump(include=ChatRequest.model_fields.keys()))
