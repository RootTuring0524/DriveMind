"""Trusted local catalog ports and a fixed catalog of original synthesized tracks."""

from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from io import BytesIO
from math import sin, tau
from struct import pack_into
from typing import Literal, Protocol
from unicodedata import normalize
from wave import open as open_wave

from contracts.v2.core import Provenance
from contracts.v2.music import MusicAsset, Playlist, Song
from contracts.v2.results import ResultList
from contracts.v2.tools import SearchArguments


@dataclass(frozen=True)
class AudioAsset:
    asset: MusicAsset
    content: bytes


class MusicProvider(Protocol):
    """In-process inventory of generated or explicitly licensed assets."""

    @property
    def source(self) -> Literal["fixture", "local"]: ...

    async def search_songs(self, query: SearchArguments) -> ResultList: ...

    async def search_playlists(self, query: SearchArguments) -> ResultList: ...

    def get_song(self, track_id: str) -> Song | None: ...

    def queue(self) -> tuple[str, ...]: ...

    async def asset(self, asset_id: str) -> AudioAsset | None: ...


_SAMPLE_RATE = 16_000
_NOTE_FRAMES = _SAMPLE_RATE // 2
_NOTES = {
    "synthetic_tone": (330, 440, 392, 330),
    "synthetic_dawn": (262, 330, 440, 523),
    "synthetic_dusk": (523, 392, 330, 262),
}
_PROVENANCE = Provenance(
    provider="synthetic_music",
    source="fixture",
    fixture_id="synthetic_music_v2",
    observed_at=datetime(2026, 12, 2, 2, 0, 10, tzinfo=timezone.utc),
)


def _song(track_id: str, name: str, artist: str, asset_id: str) -> Song:
    return Song(
        kind="song",
        entity_id=track_id,
        name=name,
        artist=artist,
        album="合成音轨",
        duration_s=len(_NOTES[asset_id]) * _NOTE_FRAMES // _SAMPLE_RATE,
        provenance=_PROVENANCE,
        playback_allowed=True,
        asset=MusicAsset(
            asset_id=asset_id,
            source="synthetic",
            authorization_id="fixture_tone",
            mime_type="audio/wav",
        ),
    )


_SONGS = (
    _song("song_demo", "示例歌曲", "示例艺人", "synthetic_tone"),
    _song("song_dawn", "合成晨光", "DriveMind 合成乐队", "synthetic_dawn"),
    _song("song_dusk", "合成暮色", "DriveMind 合成乐队", "synthetic_dusk"),
)
_PLAYLISTS = (
    Playlist(
        kind="playlist",
        entity_id="playlist_demo",
        name="合成示例歌单",
        provenance=_PROVENANCE,
        songs=_SONGS,
    ),
)


def _key(value: str) -> str:
    return " ".join(normalize("NFKC", value).casefold().split())


def _search(query: SearchArguments, records: tuple[Song, ...] | tuple[Playlist, ...]) -> ResultList:
    normalized = _key(query.query)
    terms = normalized.split()
    matches: list[tuple[bool, bool, str, Song | Playlist]] = []
    if not terms:
        return ResultList(kind="list", provenance=_PROVENANCE, items=())
    for item in records:
        fields = (_key(item.name), _key(item.artist)) if isinstance(item, Song) else (_key(item.name),)
        if not all(any(term in field for field in fields) for term in terms):
            continue
        exact_match = normalized in fields
        prefix_match = any(field.startswith(normalized) for field in fields)
        matches.append((not exact_match, not prefix_match, item.entity_id, item))
    matches.sort(key=lambda match: (match[0], match[1], match[2]))
    return ResultList(kind="list", provenance=_PROVENANCE, items=tuple(match[3] for match in matches[:query.limit]))


@lru_cache(maxsize=len(_NOTES))
def _wav(asset_id: str) -> bytes:
    notes = _NOTES[asset_id]
    frames = bytearray(2 * _NOTE_FRAMES * len(notes))
    fade_frames = _SAMPLE_RATE // 100
    for note_index, frequency in enumerate(notes):
        for sample_index in range(_NOTE_FRAMES):
            # Fade note edges to keep each generated clip free of abrupt amplitude jumps.
            envelope = min(sample_index, _NOTE_FRAMES - 1 - sample_index, fade_frames) / fade_frames
            sample = int(4800 * envelope * sin(tau * frequency * sample_index / _SAMPLE_RATE))
            pack_into("<h", frames, 2 * (note_index * _NOTE_FRAMES + sample_index), sample)
    buffer = BytesIO()
    with open_wave(buffer, "wb") as wav:
        wav.setparams((1, 2, _SAMPLE_RATE, 0, "NONE", "not compressed"))
        wav.writeframes(frames)
    return buffer.getvalue()


class SyntheticMusicProvider:
    """Offline catalog using only repository-generated tones and metadata."""

    source: Literal["fixture"] = "fixture"

    async def search_songs(self, query: SearchArguments) -> ResultList:
        return _search(query, _SONGS)

    async def search_playlists(self, query: SearchArguments) -> ResultList:
        return _search(query, _PLAYLISTS)

    def get_song(self, track_id: str) -> Song | None:
        return next((song for song in _SONGS if song.entity_id == track_id), None)

    def queue(self) -> tuple[str, ...]:
        return tuple(song.entity_id for song in _SONGS)

    async def asset(self, asset_id: str) -> AudioAsset | None:
        for song in _SONGS:
            if song.asset is not None and song.asset.asset_id == asset_id:
                return AudioAsset(song.asset, _wav(asset_id))
        return None
