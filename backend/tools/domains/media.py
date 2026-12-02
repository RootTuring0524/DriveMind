from backend.tools.base import define_tool
from backend.tools.executor import propose_update
from contracts.enums import ToolDomain
from contracts.schemas import MediaPlaybackArguments, MediaVolumeArguments, VehicleState


def _playback(state: VehicleState, arguments: MediaPlaybackArguments) -> VehicleState:
    return propose_update(state, media_playing=arguments.playing)


def _volume(state: VehicleState, arguments: MediaVolumeArguments) -> VehicleState:
    return propose_update(state, media_volume=arguments.volume)


SET_PLAYBACK = define_tool(
    "set_media_playback", "Play or pause simulated media.", MediaPlaybackArguments,
    ToolDomain.MEDIA, _playback, expected_fields=(("media_playing", "playing"),),
)
SET_VOLUME = define_tool(
    "set_media_volume", "Set simulated media volume.", MediaVolumeArguments,
    ToolDomain.MEDIA, _volume, expected_fields=(("media_volume", "volume"),),
)
