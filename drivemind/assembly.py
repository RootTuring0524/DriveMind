"""Product and evaluation composition root."""

from typing import Protocol

from .config import Settings
from .contracts import Mode
from .core.recovery import register_recovery
from .core.registry import Registry
from .core.runtime import Runtime
from .services import extension_domains
from .services.base_tools import register_base_tools
from .services.model import Planner
from .services.weather import Weather, WeatherLookup


def create_runtime(settings: Settings, *, planner: Planner | None = None,
                   weather: WeatherLookup | None = None) -> Runtime:
    registry = Registry(settings.catalog)
    register_base_tools(registry, weather if weather is not None else Weather(settings))
    register_recovery(registry)
    if settings.catalog == "all10":
        extension_domains.register_tools(registry, settings)
    return Runtime(settings, registry, planner=planner)


class SpeechAdapter(Protocol):
    async def transcribe(self, audio: bytes, media_type: str) -> str: ...

    async def synthesize(self, text: str) -> tuple[bytes, str]: ...


def create_speech_adapter(settings: Settings) -> SpeechAdapter | None:
    if settings.mode != Mode.LIVE:
        return None
    # The provider lives in the DSH-owned services package. Keep a clear
    # unavailable state on branches that do not yet contain that adapter.
    try:
        from .services.speech import create_speech
    except ModuleNotFoundError as exc:
        if exc.name == "drivemind.services.speech":
            return None
        raise
    return create_speech(settings)
