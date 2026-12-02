"""Session-scoped playback control for trusted local music providers."""

import asyncio
from collections import deque
from dataclasses import dataclass, field
from datetime import timedelta
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4

from backend.services.errors import ServiceError
from backend.services.music_catalog import AudioAsset, MusicProvider
from contracts.schemas import utc_now
from contracts.v2.core import ErrorCode, ErrorDetail
from contracts.v2.music import (
    MusicAsset, MusicControlRequest, MusicDispatch, MusicPlayerReceipt, MusicPlayerState, MusicSubscribe,
    PlayerTarget, Playlist, SelectTrack, Song,
)
from contracts.v2.results import ResultList, SimulationReceipt
from contracts.v2.tools import EntityArguments, SearchArguments


class MusicServiceError(ServiceError):
    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(code)
        self.message = message
        self.args = (message,)


@dataclass(frozen=True)
class _PendingCommand:
    dispatch: MusicDispatch
    expires_at: float


@dataclass
class _Session:
    state: MusicPlayerState
    player_id: UUID | None = None
    binding_id: UUID = field(default_factory=uuid4)
    target: PlayerTarget | None = None
    pending: _PendingCommand | None = None
    playing: MusicDispatch | None = None
    requests: deque[UUID] = field(default_factory=lambda: deque(maxlen=128))

    def set_player(self, player_id: UUID | None) -> None:
        self.player_id = player_id
        self.binding_id = uuid4()
        self.target = None
        self.pending = None
        self.playing = None


_OBSERVED_STATUS = {
    "loaded": "ready",
    "started": "playing",
    "resumed": "playing",
    "paused": "paused",
    "ended": "ended",
    "error": "error",
}
_RECEIPT_SKEW = timedelta(minutes=2)


def _idle(session_id: UUID) -> MusicPlayerState:
    return MusicPlayerState(session_id=session_id, revision=0, status="idle", current_track=None, last_receipt=None)


class MusicService:
    """Keep pending commands and observations separate within one trusted execution profile.

    The API composition layer must authenticate the session before binding a player,
    accepting receipts for its socket, or serving its asset. Dispatch only records
    a pending command. The observed state changes only on a matching receipt.
    """

    def __init__(self, provider: MusicProvider, *, max_sessions: int = 256, command_timeout_s: float = 30.0) -> None:
        if max_sessions < 1 or not 0 < command_timeout_s <= 120:
            raise ValueError("Invalid music service limits")
        if provider.source not in {"fixture", "local"}:
            raise ValueError("Music requires a trusted local or synthetic provider")
        self._provider = provider
        self._max_sessions = max_sessions
        self._command_timeout_s = command_timeout_s
        self._sessions: dict[UUID, _Session] = {}
        self._lock = asyncio.Lock()

    @property
    def source(self) -> Literal["fixture", "local"]:
        return self._provider.source

    async def search_songs(self, query: SearchArguments) -> ResultList:
        return self._check_list(await self._provider.search_songs(query), query.limit, Song)

    async def search_playlists(self, query: SearchArguments) -> ResultList:
        return self._check_list(await self._provider.search_playlists(query), query.limit, Playlist)

    def _check_list(self, result: ResultList, limit: int, item_type: type[Song] | type[Playlist]) -> ResultList:
        if result.provenance.source != self.source or len(result.items) > limit or any(
            not isinstance(item, item_type) or item.provenance.source != self.source for item in result.items
        ):
            raise MusicServiceError(ErrorCode.PROVIDER_ERROR, "音乐目录返回了无效的来源或结果。")
        return result

    async def preview_song(self, query: EntityArguments) -> SimulationReceipt:
        if self.source != "fixture":
            raise MusicServiceError(ErrorCode.TOOL_UNAVAILABLE, "当前模式不提供合成试听。")
        song = self._song(query.entity_id)
        return SimulationReceipt(
            kind="simulation", provenance=song.provenance, entity_id=song.entity_id, operation="music_preview",
        )

    def _song(self, track_id: str) -> Song:
        song = self._provider.get_song(track_id)
        if song is None or song.asset is None or not song.playback_allowed:
            raise MusicServiceError(ErrorCode.NOT_FOUND, "没有找到可播放的曲目。")
        expected_source = "synthetic" if self.source == "fixture" else "authorized_local"
        if song.entity_id != track_id or song.provenance.source != self.source or song.asset.source != expected_source:
            raise MusicServiceError(ErrorCode.PROVIDER_ERROR, "曲目授权或来源不匹配。")
        return song

    async def bind_player(self, subscription: MusicSubscribe) -> MusicPlayerState:
        async with self._lock:
            session = self._sessions.get(subscription.session_id)
            if session is None:
                if len(self._sessions) >= self._max_sessions:
                    raise MusicServiceError(ErrorCode.QUOTA_EXCEEDED, "音乐会话已达上限。")
                session = _Session(_idle(subscription.session_id))
                self._sessions[subscription.session_id] = session
            if session.player_id is not None:
                raise MusicServiceError(ErrorCode.STATE_VERSION_CONFLICT, "已有播放器绑定到此会话。")
            session.set_player(subscription.player_id)
            return session.state

    async def unbind_player(self, subscription: MusicSubscribe) -> None:
        async with self._lock:
            session = self._sessions.get(subscription.session_id)
            if session is not None and session.player_id == subscription.player_id:
                session.set_player(None)

    async def close_session(self, session_id: UUID) -> None:
        """Revoke an expired or closed session. Only the trusted API owner calls this."""
        async with self._lock:
            self._sessions.pop(session_id, None)

    async def state(self, session_id: UUID) -> MusicPlayerState:
        async with self._lock:
            session = self._sessions.get(session_id)
            return _idle(session_id) if session is None else session.state

    async def dispatch(self, request: MusicControlRequest) -> MusicDispatch:
        async with self._lock:
            session = self._sessions.get(request.session_id)
            if session is None or session.player_id is None:
                raise MusicServiceError(ErrorCode.PLAYBACK_ERROR, "请先绑定音乐播放器。")
            now = monotonic()
            if session.pending is not None:
                if now >= session.pending.expires_at:
                    raise MusicServiceError(ErrorCode.WRITE_OUTCOME_UNKNOWN, "上一个播放指令的结果未知，请重新连接播放器。")
                raise MusicServiceError(ErrorCode.STATE_VERSION_CONFLICT, "播放器仍在处理上一个指令。")
            if request.request_id in session.requests:
                raise MusicServiceError(ErrorCode.STATE_VERSION_CONFLICT, "播放请求已经发出。")

            target, track = self._target(session, session.player_id, request)
            dispatch = MusicDispatch(
                kind="music_dispatch", status="pending", command_id=uuid4(), session_id=request.session_id,
                based_on_revision=session.state.revision, command=request.command, target=target, track=track,
            )
            session.requests.append(request.request_id)
            session.pending = _PendingCommand(dispatch, now + self._command_timeout_s)
            return dispatch

    def _target(self, session: _Session, player_id: UUID, request: MusicControlRequest) -> tuple[PlayerTarget, Song]:
        command = request.command
        if isinstance(command, SelectTrack):
            track = self._song(command.track_id)
            return PlayerTarget(player_id=player_id, playback_id=uuid4(), track_id=track.entity_id), track

        track, target = session.state.current_track, session.target
        if track is None or target is None:
            raise MusicServiceError(ErrorCode.PLAYBACK_ERROR, "请先选择曲目。")
        action, status = command.action, session.state.status
        if action in {"next", "previous"}:
            queue = self._provider.queue()
            if track.entity_id not in queue:
                raise MusicServiceError(ErrorCode.NOT_FOUND, "当前曲目不在播放队列。")
            offset = 1 if action == "next" else -1
            track = self._song(queue[(queue.index(track.entity_id) + offset) % len(queue)])
            return PlayerTarget(player_id=player_id, playback_id=uuid4(), track_id=track.entity_id), track

        if (action == "play" and status not in {"ready", "paused", "ended"}) or (action == "pause" and status != "playing"):
            raise MusicServiceError(ErrorCode.STATE_VERSION_CONFLICT, "当前播放器状态不支持此指令。")
        return target, track

    async def record_receipt(self, receipt: MusicPlayerReceipt) -> MusicPlayerState:
        async with self._lock:
            session = self._sessions.get(receipt.session_id)
            if session is None or session.player_id != receipt.target.player_id:
                raise MusicServiceError(ErrorCode.PERMISSION_DENIED, "播放器回执不属于当前会话。")
            if abs(utc_now() - receipt.timestamp) > _RECEIPT_SKEW:
                raise MusicServiceError(ErrorCode.PLAYBACK_ERROR, "播放器回执已超出有效时间窗口。")

            dispatch = self._receipt_dispatch(session, receipt)
            try:
                receipt.validate_dispatch(dispatch, session.state.last_receipt)
            except ValueError:
                raise MusicServiceError(ErrorCode.PLAYBACK_ERROR, "播放器回执与有效指令不匹配。") from None

            if receipt.error is not None:
                safe_error = ErrorDetail(code=ErrorCode.PLAYBACK_ERROR, message="播放器报告执行失败。")
                receipt = receipt.model_copy(update={"error": safe_error})
            state = MusicPlayerState(
                session_id=receipt.session_id, revision=session.state.revision + 1,
                status=_OBSERVED_STATUS[receipt.status], current_track=dispatch.track, last_receipt=receipt,
            )
            session.state = state
            session.target = dispatch.target
            session.pending = None
            session.playing = dispatch if state.status == "playing" else None
            return state

    @staticmethod
    def _receipt_dispatch(session: _Session, receipt: MusicPlayerReceipt) -> MusicDispatch:
        revision = session.state.revision
        if session.pending is not None:
            dispatch = session.pending.dispatch
            if monotonic() >= session.pending.expires_at:
                raise MusicServiceError(ErrorCode.WRITE_OUTCOME_UNKNOWN, "播放指令未在有效期内确认。")
            if receipt.command_id == dispatch.command_id and dispatch.based_on_revision == revision:
                return dispatch
        elif session.playing is not None and receipt.status in {"ended", "error"}:
            dispatch = session.playing
            if receipt.command_id == dispatch.command_id and dispatch.based_on_revision + 1 == revision:
                return dispatch
        raise MusicServiceError(ErrorCode.STATE_VERSION_CONFLICT, "播放器回执不是当前有效指令的结果。")

    def _authorized_asset(self, session_id: UUID, asset_id: str, player_id: UUID | None) -> tuple[MusicAsset, UUID]:
        session = self._sessions.get(session_id)
        if session is None or session.player_id is None or (player_id is not None and player_id != session.player_id):
            raise MusicServiceError(ErrorCode.PERMISSION_DENIED, "当前会话没有此音频的访问授权。")

        pending_song = None
        if session.pending is not None and monotonic() < session.pending.expires_at:
            pending_song = session.pending.dispatch.track
        current_song = session.state.current_track if session.target is not None else None
        for song in (pending_song, current_song):
            if song is not None and song.asset is not None and song.asset.asset_id == asset_id:
                return song.asset, session.binding_id
        raise MusicServiceError(ErrorCode.PERMISSION_DENIED, "当前会话没有此音频的访问授权。")

    async def asset(self, session_id: UUID, asset_id: str, *, player_id: UUID | None = None) -> AudioAsset:
        async with self._lock:
            expected = self._authorized_asset(session_id, asset_id, player_id)
        audio = await self._provider.asset(asset_id)
        if audio is None or audio.asset != expected[0] or not audio.content:
            raise MusicServiceError(ErrorCode.NOT_FOUND, "没有找到授权音频。")
        async with self._lock:
            if self._authorized_asset(session_id, asset_id, player_id) != expected:
                raise MusicServiceError(ErrorCode.PERMISSION_DENIED, "当前会话没有此音频的访问授权。")
        return audio
