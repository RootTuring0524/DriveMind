"""DSH entry point for navigation, dining, energy, cinema, parking, trip and manual."""

from drivemind.config import Settings
from drivemind.core.registry import Registry


def register_tools(registry: Registry, settings: Settings) -> None:
    """Register extension handlers here when their implementation is authorized."""
