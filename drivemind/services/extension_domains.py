"""DSH entry point for navigation, dining, energy, cinema, parking, trip and manual.

The public assembly hook (``drivemind.assembly``) calls ``register_tools`` only
for the ``all10`` catalog, so the three base domains stay exactly as registered
by ``drivemind.services.base_tools``. Every extension tool is backed by the
same runtime, registry and ToolContext contract.
"""

from drivemind.config import Settings
from drivemind.core.registry import Registry

from . import cinema, dining, energy, manual, navigation, parking, trip
from .amap import Amap

DOMAIN_MODULES = (navigation, dining, energy, cinema, parking, trip, manual)


def register_tools(registry: Registry, settings: Settings) -> None:
    """Register the seven DSH-owned extension domains through the public hook."""
    amap = Amap(settings)
    for module in DOMAIN_MODULES:
        module.register(registry, settings, amap)
