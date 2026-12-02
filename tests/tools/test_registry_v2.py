import json

import pytest

from backend.services.maps import TravelServices
from backend.services.music import MusicService
from backend.services.music_catalog import SyntheticMusicProvider
from backend.tools.registry_v2 import Step2Registry
from contracts.v2.core import DomainId, ExecutionProfile
from contracts.v2.tools import CATALOG


def profile(mode="dev", domain="base3"):
    return ExecutionProfile(
        mode=mode,
        domain_profile=domain,
        model_backend="mock" if mode == "dev" else "real",
        business_backend="authorized" if mode == "live" else "fixture",
        map_tiles="authorized" if mode == "live" else "synthetic",
    )


@pytest.fixture
def registry():
    return Step2Registry(
        travel=TravelServices(), fixture_music=MusicService(SyntheticMusicProvider()),
        contest_music=MusicService(SyntheticMusicProvider()),
    )


def test_registry_exposes_only_implemented_tools_for_each_domain_profile(registry):
    base = registry.list(profile())
    extension = registry.list(profile(domain="step2_extension"))
    assert len(base) == 18 and len(extension) == 21
    assert {tool.domain_id for tool in base} == {DomainId.VEHICLE, DomainId.INFORMATION, DomainId.ENTERTAINMENT}
    assert {tool.tool_id for tool in extension} - {tool.tool_id for tool in base} == {
        "resolve_place", "plan_route", "find_energy_stations",
    }
    assert registry.get("set_window", profile(domain="step2_extension")) is None
    assert registry.list(profile(domain="expanded10")) == ()

    for tool in extension:
        frozen = CATALOG[tool.tool_id]
        assert (tool.domain_id, tool.required_permission, tool.side_effect, tool.network) == (
            frozen.domain, frozen.permission, frozen.side_effect, frozen.network,
        )
        for schema in (tool.parameters_schema, tool.result_schema):
            assert '"$ref"' not in json.dumps(schema)


def test_registry_mode_selection_never_implicitly_falls_back(registry):
    assert {spec.tool_id for spec in registry.list(profile("contest"))} == {
        spec.tool_id for spec in registry.list(profile())
    }
    live = registry.list(profile("live", "step2_extension"))
    assert len(live) == 11
    assert {tool.domain_id for tool in live} == {DomainId.VEHICLE}
    assert registry.get("preview_song", profile("live")) is None
    with pytest.raises(ValueError):
        Step2Registry(local_music=MusicService(SyntheticMusicProvider()))
    with pytest.raises(ValueError):
        music = MusicService(SyntheticMusicProvider())
        Step2Registry(fixture_music=music, contest_music=music)
    assert registry.music(profile()) is not registry.music(profile("contest"))


def test_tool_schema_copy_stays_isolated_from_consumers(registry):
    tool = registry.get("set_air_conditioning", profile())
    assert tool.parameters_schema["properties"]["enabled"]["type"] == "boolean"
    tool.parameters_schema["properties"].clear()
    assert registry.get("set_air_conditioning", profile()).parameters_schema["properties"]["enabled"]["type"] == "boolean"
