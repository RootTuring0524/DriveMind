"""Product and evaluation composition root."""

from .config import Settings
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
    if settings.catalog == "all10":
        extension_domains.register_tools(registry, settings)
    return Runtime(settings, registry, planner=planner)
