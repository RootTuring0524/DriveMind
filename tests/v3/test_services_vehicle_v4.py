"""Offline tests for V4 cabin controls over the frozen authoritative Vehicle."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from drivemind.contracts import Operation, Plan, Step
from drivemind.core.executor import Executor
from drivemind.core.registry import Registry
from drivemind.core.state import Session
from drivemind.services.vehicle_controls import (
    AmbientLight,
    CabinClimate,
    SeatComfort,
    WindowControl,
    register,
)
from drivemind.services.vehicle_sim import SimulatedVehicle


def execute(tool: str, arguments: dict, session: Session | None = None, *, parked: bool = True):
    registry = Registry("all10")
    register(registry)
    plan = Plan(steps=(Step(id="s1", tool=tool, arguments=arguments),))
    session = session or Session(managed=True)
    outcomes = asyncio.run(Executor(registry, 5.0, parked=lambda _session: parked).execute(
        plan, session, uuid4(), "driver", None, grant=plan))
    return outcomes[0], session


def test_cabin_climate_commits_one_operation_and_revision():
    outcome, session = execute("cabin_climate_set", {
        "passenger_temperature_c": 24, "climate_on": True, "fan_pct": 60,
        "circulation": "recirculate",
    })
    assert outcome.status == "succeeded" and outcome.result is not None
    assert session.vehicle.revision == 1
    assert session.vehicle.cabin is not None
    assert session.vehicle.cabin.passenger_temperature_c == 24
    assert session.vehicle.cabin.climate_on is True
    assert session.vehicle.cabin.fan_pct == 60
    assert session.vehicle.cabin.circulation == "recirculate"
    assert session.vehicle.temperature_c == 22
    operation = session.operations[0]
    assert isinstance(operation, Operation)
    assert operation.before.revision == 0 and operation.after.revision == 1
    assert operation.before.cabin is None


def test_seat_window_and_ambient_controls_are_independent():
    session = Session(managed=True)
    outcome, session = execute("seat_comfort_set", {
        "driver_heat_level": 2, "driver_vent_level": 1, "passenger_heat_level": 3,
    }, session)
    assert outcome.status == "succeeded"
    outcome, session = execute("window_control_set", {
        "driver_window_pct": 25, "rear_left_window_pct": 100,
    }, session)
    assert outcome.status == "succeeded"
    outcome, session = execute("ambient_light_set", {
        "ambient_light_pct": 55, "ambient_color": "#33AAFF",
    }, session)
    assert outcome.status == "succeeded"
    assert session.vehicle.cabin is not None
    assert session.vehicle.cabin.driver_heat_level == 2
    assert session.vehicle.cabin.passenger_heat_level == 3
    assert session.vehicle.cabin.driver_window_pct == 25
    assert session.vehicle.cabin.rear_left_window_pct == 100
    assert session.vehicle.cabin.ambient_light_pct == 55
    assert session.vehicle.cabin.ambient_color == "#33AAFF"
    assert session.vehicle.revision == 3


def test_out_of_bounds_and_empty_arguments_are_rejected():
    with pytest.raises(ValidationError):
        CabinClimate(passenger_temperature_c=31)
    with pytest.raises(ValidationError):
        CabinClimate()
    with pytest.raises(ValidationError):
        SeatComfort(driver_heat_level=4)
    with pytest.raises(ValidationError):
        WindowControl(passenger_window_pct=101)
    with pytest.raises(ValidationError):
        AmbientLight(ambient_color="blue")


def test_control_tool_declares_control_fields_for_executor_policy():
    registry = Registry("all10")
    register(registry)
    tool = registry.get("cabin_climate_set")
    assert tool is not None
    assert tool.policy.risk == "simulated_write"
    assert "cabin.passenger_temperature_c" in tool.policy.fields
    assert registry.get("cabin_status").policy.risk == "read"


def test_simulated_telemetry_source_updates_observation_without_control_state():
    source = SimulatedVehicle(soc_pct=80.0)
    observed = source.observe(datetime(2026, 12, 13, 6, 0, tzinfo=UTC))
    assert observed.source == "simulator"
    assert observed.soc_pct == 80.0
    assert observed.motion == "parked" and observed.speed_kmh == 0
    assert observed.provenance is not None and observed.provenance.kind == "simulated"
    driven = source.drive(distance_km=100.0, duration_s=3600)
    assert driven.motion == "driving"
    assert driven.speed_kmh == 100.0
    assert driven.soc_pct == 61.25
    parked = source.park()
    assert parked.motion == "parked" and parked.speed_kmh == 0
    # The source is telemetry-only; it cannot expose a second mutable Vehicle.
    assert not hasattr(source, "vehicle")
