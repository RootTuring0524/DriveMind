import asyncio
from io import BytesIO
from wave import open as open_wave

from backend.services.music_catalog import SyntheticMusicProvider
from contracts.v2.tools import SearchArguments


def test_songs_search_by_title_or_artist_and_honor_limit():
    async def check():
        provider = SyntheticMusicProvider()
        title = await provider.search_songs(SearchArguments(query="示例歌曲"))
        artist = await provider.search_songs(SearchArguments(query="DRIVEMIND　合成乐队", limit=1))
        missing = await provider.search_songs(SearchArguments(query="未授权曲目"))
        assert [song.entity_id for song in title.items] == ["song_demo"]
        assert [song.entity_id for song in artist.items] == ["song_dawn"]
        assert missing.items == ()
        assert title.provenance == artist.provenance == missing.provenance
        assert title.provenance.source == provider.source == "fixture"
        assert title.provenance.fixture_id == "synthetic_music_v2"

    asyncio.run(check())


def test_playlist_search_preserves_fixed_playable_queue():
    async def check():
        provider = SyntheticMusicProvider()
        result = await provider.search_playlists(SearchArguments(query="歌单"))
        assert [playlist.entity_id for playlist in result.items] == ["playlist_demo"]
        assert tuple(song.entity_id for song in result.items[0].songs) == provider.queue()
        assert all(song.playback_allowed and song.asset.source == "synthetic" for song in result.items[0].songs)
        assert provider.get_song("song_dawn").entity_id == "song_dawn"
        assert provider.get_song("outside_catalog") is None

    asyncio.run(check())


def test_assets_are_distinct_deterministic_pcm_with_no_path_lookup():
    async def check():
        provider = SyntheticMusicProvider()
        clips = []
        for track_id in provider.queue():
            song = provider.get_song(track_id)
            clip = await provider.asset(song.asset.asset_id)
            assert clip.asset == song.asset and clip.asset.mime_type == "audio/wav"
            assert clip == await provider.asset(song.asset.asset_id)
            with open_wave(BytesIO(clip.content), "rb") as wav:
                assert (wav.getnchannels(), wav.getsampwidth(), wav.getcomptype()) == (1, 2, "NONE")
                assert wav.getnframes() == song.duration_s * wav.getframerate()
                assert len(set(wav.readframes(wav.getnframes()))) > 10
            clips.append(clip.content)
        assert len(set(clips)) == len(provider.queue())
        assert await provider.asset("../../.env") is None
        assert await provider.asset("https://example.invalid/sound.wav") is None

    asyncio.run(check())
