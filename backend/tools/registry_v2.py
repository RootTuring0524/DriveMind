"""Enable only the implemented Step 2 entries from the frozen catalog."""
from functools import cache
import json
from pathlib import Path
from typing import TYPE_CHECKING

from contracts.v2.core import DomainId, DomainProfile, ExecutionProfile, RunMode, ServiceGrant
from contracts.v2.tools import Availability, ToolSpec

if TYPE_CHECKING:
    from backend.services.maps import TravelServices
    from backend.services.music import MusicService

_CATALOG_DIR = Path(__file__).resolve().parents[2] / "contracts" / "generated" / "v2"
_SCHEMA_FILE_REF = "./contracts.schema.json#"
_SUPPORTED_PROFILES = {DomainProfile.BASE3, DomainProfile.STEP2_EXTENSION}
_TRAVEL = {DomainId.INFORMATION, DomainId.NAVIGATION, DomainId.ENERGY}
_SUPPORTED_AVAILABILITY = {Availability.EXISTING_SIMULATOR, Availability.STEP2_PROPOSED}


def _local_schema(value, definitions):
    """Resolve the frozen artifact's local pointers for consumers sending standalone tool schemas."""
    if isinstance(value, dict):
        ref = value.get("$ref")
        if ref is not None:
            pointer = ref.removeprefix(_SCHEMA_FILE_REF)
            if not pointer.startswith("/$defs/"):
                pointer = pointer.removeprefix("#")
            if not pointer.startswith("/$defs/"):
                raise ValueError("Unexpected tool schema reference")
            target = definitions
            for segment in pointer[1:].split("/"):
                target = target[segment.replace("~1", "/").replace("~0", "~")]
            siblings = {key: item for key, item in value.items() if key != "$ref"}
            if siblings:
                return {"allOf": [_local_schema(target, definitions), _local_schema(siblings, definitions)]}
            return _local_schema(target, definitions)
        return {key: _local_schema(item, definitions) for key, item in value.items()}
    if isinstance(value, list):
        return [_local_schema(item, definitions) for item in value]
    return value


@cache
def _specifications() -> dict[str, ToolSpec]:
    catalog = json.loads((_CATALOG_DIR / "tool_catalog.json").read_text(encoding="utf-8"))
    schema = json.loads((_CATALOG_DIR / "contracts.schema.json").read_text(encoding="utf-8"))
    specs = {}
    for item in catalog["tools"]:
        spec = ToolSpec.model_validate(item)
        if spec.availability not in _SUPPORTED_AVAILABILITY and spec.tool_id != "preview_song":
            continue
        specs[spec.tool_id] = spec.model_copy(update={
            "parameters_schema": _local_schema(spec.parameters_schema, schema),
            "result_schema": _local_schema(spec.result_schema, schema),
        })
    return specs


class Step2Registry:
    def __init__(
        self, *, travel: "TravelServices | None" = None, amap_grant: ServiceGrant | None = None,
        fixture_music: "MusicService | None" = None, contest_music: "MusicService | None" = None,
        local_music: "MusicService | None" = None,
    ) -> None:
        if any(service is not None and service.source != "fixture" for service in (fixture_music, contest_music)):
            raise ValueError("Fixture music registration requires a fixture provider")
        if fixture_music is not None and fixture_music is contest_music:
            raise ValueError("Development and contest require separate player state")
        if local_music is not None and local_music.source != "local":
            raise ValueError("Live music registration requires an explicitly authorized local provider")

        self.travel = travel
        self.amap_grant = amap_grant
        self._music_by_mode = {RunMode.DEV: fixture_music, RunMode.CONTEST: contest_music, RunMode.LIVE: local_music}

    def music(self, profile: ExecutionProfile) -> "MusicService | None":
        return self._music_by_mode[profile.mode]

    def _enabled(self, spec: ToolSpec, profile: ExecutionProfile) -> bool:
        if profile.domain_profile not in _SUPPORTED_PROFILES or spec.domain_id not in profile.domain_profile.domains:
            return False
        if spec.domain_id in _TRAVEL:
            grant = self.amap_grant if profile.mode == RunMode.LIVE else None
            return self.travel is not None and self.travel.available(profile, grant)
        if spec.domain_id == DomainId.ENTERTAINMENT:
            if spec.tool_id == "preview_song" and profile.mode == RunMode.LIVE:
                return False
            return self.music(profile) is not None
        return spec.domain_id == DomainId.VEHICLE

    def get(self, name: str, profile: ExecutionProfile) -> ToolSpec | None:
        spec = _specifications().get(name)
        return spec.model_copy(deep=True) if spec is not None and self._enabled(spec, profile) else None

    def list(self, profile: ExecutionProfile) -> tuple[ToolSpec, ...]:
        return tuple(spec.model_copy(deep=True) for spec in _specifications().values() if self._enabled(spec, profile))
