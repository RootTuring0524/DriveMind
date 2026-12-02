import asyncio
from datetime import timedelta
from uuid import uuid4

import pytest

from backend.services.music import MusicService, MusicServiceError
from backend.services.music_catalog import SyntheticMusicProvider
from contracts.schemas import utc_now
from contracts.v2.core import ErrorCode, ErrorDetail
from contracts.v2.music import MusicControlRequest, MusicPlayerReceipt, MusicSubscribe, PlayerTarget
from contracts.v2.tools import EntityArguments, SearchArguments

pytestmark = [pytest.mark.anyio, pytest.mark.parametrize("anyio_backend", ["asyncio"])]


def player(session_id=None):
    return MusicSubscribe(type="music_subscribe", session_id=session_id or uuid4(), player_id=uuid4())


def command(subscription, action, **parameters):
    return MusicControlRequest(
        request_id=uuid4(), session_id=subscription.session_id, command={"action": action, **parameters},
    )


def receipt(dispatch, status, sequence, **changes):
    fields = {
        "type": "music_player_receipt", "session_id": dispatch.session_id, "command_id": dispatch.command_id,
        "target": dispatch.target, "sequence": sequence, "timestamp": utc_now(), "status": status,
    }
    return MusicPlayerReceipt.model_validate(fields | changes)


async def test_search_and_explicit_simulated_preview_never_start_a_player():
    service = MusicService(SyntheticMusicProvider())
    subscription = player()
    songs = await service.search_songs(SearchArguments(query="示例艺人"))
    playlists = await service.search_playlists(SearchArguments(query="示例歌单"))
    assert songs.provenance.source == playlists.provenance.source == service.source == "fixture"
    assert [song.entity_id for song in songs.items] == ["song_demo"]
    assert playlists.items[0].songs[0] == songs.items[0]

    preview = await service.preview_song(EntityArguments(entity_id="song_demo"))
    assert preview.operation == "music_preview" and preview.provenance.source == "fixture"
    assert (await service.state(subscription.session_id)).status == "idle"
    with pytest.raises(MusicServiceError) as error:
        await service.asset(subscription.session_id, "synthetic_tone")
    assert error.value.code == ErrorCode.PERMISSION_DENIED

    with pytest.raises(MusicServiceError) as error:
        await service.preview_song(EntityArguments(entity_id="unknown_track"))
    assert error.value.code == ErrorCode.NOT_FOUND


async def test_real_receipts_are_required_for_each_observed_state_and_change_the_revision_once():
    service = MusicService(SyntheticMusicProvider())
    subscription = player()
    initial = await service.bind_player(subscription)
    select = await service.dispatch(command(subscription, "select", track_id="song_demo"))
    assert select.status == "pending" and select.based_on_revision == initial.revision
    assert await service.state(subscription.session_id) == initial

    ready = await service.record_receipt(receipt(select, "loaded", 1))
    assert ready.status == "ready" and ready.current_track.entity_id == "song_demo" and ready.revision == 1
    play = await service.dispatch(command(subscription, "play"))
    assert play.target == select.target and play.based_on_revision == 1
    assert await service.state(subscription.session_id) == ready
    playing = await service.record_receipt(receipt(play, "started", 2))
    assert playing.status == "playing" and playing.revision == 2

    pause = await service.dispatch(command(subscription, "pause"))
    assert pause.target == play.target
    assert await service.state(subscription.session_id) == playing
    paused = await service.record_receipt(receipt(pause, "paused", 3))
    assert paused.status == "paused" and paused.revision == 3
    resume = await service.dispatch(command(subscription, "play"))
    assert resume.target == pause.target
    resumed = await service.record_receipt(receipt(resume, "resumed", 4))
    assert resumed.status == "playing" and resumed.revision == 4
    ended = await service.record_receipt(receipt(resume, "ended", 5))
    assert ended.status == "ended" and ended.revision == 5

    following = await service.dispatch(command(subscription, "next"))
    assert following.target.track_id == "song_dawn" and following.target.playback_id != resume.target.playback_id
    assert (await service.state(subscription.session_id)) == ended
    assert (await service.record_receipt(receipt(following, "loaded", 1))).revision == 6
    previous = await service.dispatch(command(subscription, "previous"))
    assert previous.target.track_id == "song_demo" and previous.target.playback_id != resume.target.playback_id
    final = await service.record_receipt(receipt(previous, "loaded", 1))
    assert final.revision == 7 and final.status == "ready"


@pytest.mark.parametrize("wrong", ["session", "command", "player", "playback", "track", "status", "timestamp"])
async def test_forged_receipt_cannot_change_state_or_consume_pending_dispatch(wrong):
    service = MusicService(SyntheticMusicProvider())
    subscription = player()
    initial = await service.bind_player(subscription)
    pending = await service.dispatch(command(subscription, "select", track_id="song_demo"))
    overrides = {
        "session": {"session_id": uuid4()},
        "command": {"command_id": uuid4()},
        "player": {"target": PlayerTarget(player_id=uuid4(), playback_id=pending.target.playback_id, track_id="song_demo")},
        "playback": {"target": PlayerTarget(player_id=subscription.player_id, playback_id=uuid4(), track_id="song_demo")},
        "track": {"target": PlayerTarget(player_id=subscription.player_id, playback_id=pending.target.playback_id, track_id="song_dawn")},
        "timestamp": {"timestamp": utc_now() - timedelta(minutes=5)},
    }
    forged = receipt(pending, "started" if wrong == "status" else "loaded", 1, **overrides.get(wrong, {}))
    with pytest.raises(MusicServiceError):
        await service.record_receipt(forged)
    assert await service.state(subscription.session_id) == initial
    assert (await service.record_receipt(receipt(pending, "loaded", 1))).revision == 1


async def test_replayed_sequences_duplicate_requests_and_early_end_fail_closed():
    service = MusicService(SyntheticMusicProvider())
    subscription = player()
    await service.bind_player(subscription)
    select_request = command(subscription, "select", track_id="song_demo")
    select = await service.dispatch(select_request)
    ready = await service.record_receipt(receipt(select, "loaded", 1))
    with pytest.raises(MusicServiceError) as duplicate:
        await service.dispatch(select_request)
    assert duplicate.value.code == ErrorCode.STATE_VERSION_CONFLICT

    play = await service.dispatch(command(subscription, "play"))
    for invalid in (receipt(play, "started", 1), receipt(play, "ended", 2)):
        with pytest.raises(MusicServiceError):
            await service.record_receipt(invalid)
        assert await service.state(subscription.session_id) == ready
    playing = await service.record_receipt(receipt(play, "started", 2))
    for stale in (receipt(select, "loaded", 3), receipt(play, "started", 3), receipt(play, "ended", 2)):
        with pytest.raises(MusicServiceError):
            await service.record_receipt(stale)
        assert await service.state(subscription.session_id) == playing
    assert (await service.record_receipt(receipt(play, "ended", 3))).revision == 3


async def test_pending_dispatch_serializes_commands_and_timeout_retires_old_player(monkeypatch):
    service = MusicService(SyntheticMusicProvider(), command_timeout_s=5)
    subscription = player()
    initial = await service.bind_player(subscription)
    clock = 100.0
    monkeypatch.setattr("backend.services.music.monotonic", lambda: clock)
    left = command(subscription, "select", track_id="song_demo")
    right = command(subscription, "select", track_id="song_dawn")
    issued, rejected = await asyncio.gather(service.dispatch(left), service.dispatch(right), return_exceptions=True)
    assert issued.status == "pending" and isinstance(rejected, MusicServiceError)
    assert rejected.code == ErrorCode.STATE_VERSION_CONFLICT

    clock += 6
    for operation in (service.dispatch(right), service.record_receipt(receipt(issued, "loaded", 1))):
        with pytest.raises(MusicServiceError) as unknown:
            await operation
        assert unknown.value.code == ErrorCode.WRITE_OUTCOME_UNKNOWN
    assert await service.state(subscription.session_id) == initial
    await service.unbind_player(subscription)

    replacement = player(subscription.session_id)
    assert await service.bind_player(replacement) == initial
    with pytest.raises(MusicServiceError) as stale:
        await service.record_receipt(receipt(issued, "loaded", 1))
    assert stale.value.code == ErrorCode.PERMISSION_DENIED
    assert (await service.dispatch(right)).target.player_id == replacement.player_id


async def test_asset_is_bound_to_authentic_player_and_scoped_to_pending_or_current_track():
    service = MusicService(SyntheticMusicProvider())
    subscription = player()
    other = player()
    await service.bind_player(subscription)
    await service.bind_player(other)
    first = await service.dispatch(command(subscription, "select", track_id="song_demo"))

    for session_id, asset_id, player_id in (
        (other.session_id, "synthetic_tone", other.player_id),
        (subscription.session_id, "synthetic_tone", other.player_id),
        (subscription.session_id, "synthetic_dawn", subscription.player_id),
    ):
        with pytest.raises(MusicServiceError) as denied:
            await service.asset(session_id, asset_id, player_id=player_id)
        assert denied.value.code == ErrorCode.PERMISSION_DENIED
    asset = await service.asset(subscription.session_id, "synthetic_tone", player_id=subscription.player_id)
    assert asset.asset == first.track.asset and asset.content.startswith(b"RIFF")
    await service.record_receipt(receipt(first, "loaded", 1))
    assert await service.asset(subscription.session_id, "synthetic_tone") == asset
    second = await service.dispatch(command(subscription, "next"))
    await service.record_receipt(receipt(second, "loaded", 1))
    with pytest.raises(MusicServiceError, match="访问授权"):
        await service.asset(subscription.session_id, "synthetic_tone")
    await service.unbind_player(subscription)
    with pytest.raises(MusicServiceError, match="访问授权"):
        await service.asset(subscription.session_id, "synthetic_dawn")


async def test_disconnect_rechecks_asset_authorization_after_provider_returns():
    access_started = asyncio.Event()
    release_audio = asyncio.Event()

    class SlowProvider(SyntheticMusicProvider):
        async def asset(self, asset_id):
            access_started.set()
            await release_audio.wait()
            return await super().asset(asset_id)

    service = MusicService(SlowProvider())
    subscription = player()
    await service.bind_player(subscription)
    await service.dispatch(command(subscription, "select", track_id="song_demo"))
    loading = asyncio.create_task(service.asset(subscription.session_id, "synthetic_tone"))
    await access_started.wait()
    await service.close_session(subscription.session_id)
    await service.bind_player(subscription)
    await service.dispatch(command(subscription, "select", track_id="song_demo"))
    release_audio.set()
    with pytest.raises(MusicServiceError) as denied:
        await loading
    assert denied.value.code == ErrorCode.PERMISSION_DENIED


async def test_player_binding_is_exclusive_bounded_and_closing_releases_slot():
    service = MusicService(SyntheticMusicProvider(), max_sessions=1)
    subscription = player()
    other = player()
    await service.bind_player(subscription)
    with pytest.raises(MusicServiceError) as conflict:
        await service.bind_player(player(subscription.session_id))
    assert conflict.value.code == ErrorCode.STATE_VERSION_CONFLICT
    with pytest.raises(MusicServiceError) as quota:
        await service.bind_player(other)
    assert quota.value.code == ErrorCode.QUOTA_EXCEEDED
    await service.close_session(subscription.session_id)
    assert (await service.bind_player(other)).status == "idle"


async def test_player_failure_is_observed_but_untrusted_details_are_not_exposed():
    service = MusicService(SyntheticMusicProvider())
    subscription = player()
    await service.bind_player(subscription)
    select = await service.dispatch(command(subscription, "select", track_id="song_demo"))
    error = ErrorDetail(code=ErrorCode.PROVIDER_ERROR, message="sensitive player internals")
    failed = await service.record_receipt(receipt(select, "error", 1, error=error))
    assert failed.status == "error" and failed.revision == 1 and failed.current_track == select.track
    assert failed.last_receipt.error.code == ErrorCode.PLAYBACK_ERROR
    assert "sensitive player internals" not in failed.model_dump_json()


async def test_license_provenance_cannot_be_spoofed_by_relabeling_fixture_provider():
    class MislabelledProvider(SyntheticMusicProvider):
        source = "local"

    service = MusicService(MislabelledProvider())
    subscription = player()
    await service.bind_player(subscription)
    with pytest.raises(MusicServiceError) as preview:
        await service.preview_song(EntityArguments(entity_id="song_demo"))
    assert preview.value.code == ErrorCode.TOOL_UNAVAILABLE
    with pytest.raises(MusicServiceError) as search:
        await service.search_songs(SearchArguments(query="示例"))
    assert search.value.code == ErrorCode.PROVIDER_ERROR
    with pytest.raises(MusicServiceError) as dispatch:
        await service.dispatch(command(subscription, "select", track_id="song_demo"))
    assert dispatch.value.code == ErrorCode.PROVIDER_ERROR
    assert (await service.state(subscription.session_id)).status == "idle"
