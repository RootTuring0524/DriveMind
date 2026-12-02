from dataclasses import replace

import pytest

from backend.tools.domains import climate
from backend.tools.registry import Registry
from contracts.enums import Permission, ToolDomain
from contracts.schemas import (
    AmbientLightArguments, FanLevelArguments, MediaPlaybackArguments, MediaVolumeArguments, SeatHeatingArguments,
    TemperatureArguments, VehicleStateArguments,
)


def test_registry_exposes_exact_frozen_tool_contracts():
    expected = {
        "get_vehicle_state": (VehicleStateArguments, ToolDomain.VEHICLE),
        "set_driver_temperature": (TemperatureArguments, ToolDomain.CLIMATE),
        "set_media_playback": (MediaPlaybackArguments, ToolDomain.MEDIA),
        "set_passenger_temperature": (TemperatureArguments, ToolDomain.CLIMATE),
        "set_fan_level": (FanLevelArguments, ToolDomain.CLIMATE),
        "set_driver_seat_heating": (SeatHeatingArguments, ToolDomain.SEAT),
        "set_ambient_light": (AmbientLightArguments, ToolDomain.LIGHTING),
        "set_media_volume": (MediaVolumeArguments, ToolDomain.MEDIA),
    }
    registry = Registry()
    assert {spec.name for spec in registry.list()} == expected.keys()
    for spec in registry.list():
        arguments, domain = expected[spec.name]
        writes = spec.name != "get_vehicle_state"
        assert spec.domain == domain
        assert spec.modifies_state is writes
        assert spec.required_permission == (Permission.CONTROL if writes else Permission.READ)
        assert spec.parameters_schema == arguments.model_json_schema()
        assert spec.parameters_schema["additionalProperties"] is False
        assert registry.get(spec.name).arguments is arguments
        assert not hasattr(registry.get(spec.name), "handler")


def test_registry_copies_public_metadata_and_has_no_runtime_registration():
    registry = Registry()
    name = "set_driver_temperature"
    registry.get(name).spec.parameters_schema["properties"].clear()
    next(spec for spec in registry.list() if spec.name == name).parameters_schema.clear()
    assert registry.get(name).spec.parameters_schema == TemperatureArguments.model_json_schema()
    assert registry.get("unknown_tool") is None
    assert not hasattr(registry, "register")


def test_duplicate_registration_fails_at_startup():
    with pytest.raises(ValueError, match="Duplicate tool registration"):
        Registry(extensions=(climate.SET_DRIVER_TEMPERATURE,))


def test_invalid_registration_fails_at_startup():
    invalid = replace(climate.SET_DRIVER_TEMPERATURE, expected_fields=(("version", "temperature_c"),))
    name = invalid.metadata.spec.model_copy(update={"name": "invalid_fixture_tool"})
    invalid = replace(invalid, metadata=replace(invalid.metadata, spec=name))
    with pytest.raises(ValueError, match="Invalid tool registration"):
        Registry(extensions=(invalid,))
