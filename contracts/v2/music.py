from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from contracts.schemas import Contract, Identifier, StrictNonnegative, Text
from contracts.v2.core import Entity, ErrorDetail

MusicMime = Literal["audio/wav", "audio/ogg", "audio/mpeg"]


class MusicAsset(Contract):
    """Opaque server inventory handle. Registration verifies local rights or synthetic origin."""

    asset_id: Identifier
    source: Literal["authorized_local", "synthetic"]
    authorization_id: Identifier
    mime_type: MusicMime


class Song(Entity):
    kind: Literal["song"]
    artist: Text
    album: Text | None = None
    duration_s: StrictNonnegative | None = None
    playback_allowed: StrictBool = False
    asset: MusicAsset | None = None

    @model_validator(mode="after")
    def check_playback(self) -> Self:
        if self.provenance.source not in {"fixture", "local"}:
            raise ValueError("music metadata remains fixture-only or licensed local while catalog authorization is pending")
        if self.playback_allowed != (self.asset is not None):
            raise ValueError("playable songs require a server-approved asset handle")
        if self.provenance.source == "local" and (self.asset is None or self.asset.source != "authorized_local"):
            raise ValueError("local music must have licensed local provenance")
        return self


class Playlist(Entity):
    kind: Literal["playlist"]
    songs: tuple[Song, ...] = Field(max_length=30)

    @model_validator(mode="after")
    def check_songs(self) -> Self:
        if self.provenance.source not in {"fixture", "local"}:
            raise ValueError("playlists must use fixture or licensed local provenance")
        if self.provenance.source == "local" and any(song.provenance.source != "local" for song in self.songs):
            raise ValueError("local playlists can only list licensed local songs")
        if len({song.entity_id for song in self.songs}) != len(self.songs):
            raise ValueError("playlist song IDs must be unique")
        return self


class SelectTrack(Contract):
    action: Literal["select"]
    track_id: Identifier


class MusicTransport(Contract):
    action: Literal["play", "pause", "previous", "next"]


MusicAction = Annotated[SelectTrack | MusicTransport, Field(discriminator="action")]


class MusicControlRequest(Contract):
    request_id: UUID
    session_id: UUID
    command: MusicAction


class PlayerTarget(Contract):
    player_id: UUID
    playback_id: UUID
    track_id: Identifier


class MusicDispatch(Contract):
    kind: Literal["music_dispatch"]
    status: Literal["pending"]
    command_id: UUID
    session_id: UUID
    based_on_revision: StrictNonnegative
    command: MusicAction
    target: PlayerTarget
    track: Song

    @model_validator(mode="after")
    def check_selection(self) -> Self:
        if not self.track.playback_allowed or self.track.entity_id != self.target.track_id:
            raise ValueError("dispatch requires the actual playable target track and asset")
        if isinstance(self.command, SelectTrack) and self.target.track_id != self.command.track_id:
            raise ValueError("selected and dispatched track IDs must match")
        return self


class MusicSubscribe(Contract):
    type: Literal["music_subscribe"]
    session_id: UUID
    player_id: UUID


class MusicPlayerReceipt(Contract):
    type: Literal["music_player_receipt"]
    session_id: UUID
    command_id: UUID
    target: PlayerTarget
    sequence: StrictNonnegative
    timestamp: AwareDatetime
    status: Literal["loaded", "started", "resumed", "paused", "ended", "error"]
    position_ms: StrictNonnegative | None = None
    error: ErrorDetail | None = None

    @model_validator(mode="after")
    def check_error(self) -> Self:
        if (self.status == "error") != (self.error is not None):
            raise ValueError("only an error receipt carries a playback error")
        return self

    def validate_dispatch(self, dispatch: MusicDispatch, previous: Self | None = None) -> None:
        if (self.session_id, self.command_id, self.target) != (dispatch.session_id, dispatch.command_id, dispatch.target):
            raise ValueError("receipt does not match the dispatched command and player")
        transitions = {
            "select": {"loaded"}, "previous": {"loaded"}, "next": {"loaded"},
            "play": {"started", "resumed", "ended"}, "pause": {"paused"},
        }
        if self.status != "error" and self.status not in transitions[dispatch.command.action]:
            raise ValueError("receipt status does not match the dispatched music action")
        same_player_track = previous is not None and (previous.session_id, previous.target) == (self.session_id, self.target)
        if same_player_track and self.sequence <= previous.sequence:
            raise ValueError("receipt sequence must advance for the same playback")
        if self.status == "ended" and (
            not same_player_track or previous.command_id != self.command_id or previous.status not in {"started", "resumed"}
        ):
            raise ValueError("end of playback requires a preceding start or resume receipt")


class MusicPlayerState(Contract):
    session_id: UUID
    revision: StrictNonnegative
    status: Literal["idle", "ready", "playing", "paused", "ended", "error"]
    current_track: Song | None
    last_receipt: MusicPlayerReceipt | None

    @model_validator(mode="after")
    def check_observed_state(self) -> Self:
        if self.status == "idle":
            if self.current_track is not None or self.last_receipt is not None:
                raise ValueError("idle music has no track or receipt")
            return self
        track, receipt = self.current_track, self.last_receipt
        if track is None or not track.playback_allowed or receipt is None:
            raise ValueError("player state requires a playable track and an observed receipt")
        if (receipt.session_id, receipt.target.track_id) != (self.session_id, track.entity_id):
            raise ValueError("receipt must belong to the state session and current track")
        observed = {
            "loaded": "ready", "started": "playing", "resumed": "playing",
            "paused": "paused", "ended": "ended", "error": "error",
        }
        if observed[receipt.status] != self.status:
            raise ValueError("music status must reflect the actual player receipt")
        return self


class MusicStateResult(Contract):
    kind: Literal["music_state"]
    state: MusicPlayerState
