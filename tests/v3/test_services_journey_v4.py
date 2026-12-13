"""Offline tests for the V4 DriveJourney service (no network, no provider)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from drivemind.contracts import Location, Provenance, RouteGeometry, RouteItem, Vehicle
from drivemind.contracts_v4 import ChargingCandidate, Position, VehicleTelemetry
from drivemind.services.journey import (
    JourneyRequest,
    StopSpec,
    build_energy_estimate,
    detect_journey_facts,
    plan_journey,
    replan_journey,
)
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Mode
from drivemind.services.vehicle_sim import SimulatedVehicle

NOW = datetime(2026, 12, 13, 6, 0, tzinfo=UTC)


def position(lon: float = 121.0, lat: float = 31.0, when: datetime = NOW) -> Position:
    return Position(point=Location(longitude=lon, latitude=lat, crs="gcj02"),
                    source="simulator", observed_at=when)


def route(distance_m: int, route_id: str, duration_s: int | None = None) -> RouteItem:
    return RouteItem(
        kind="route", id=route_id, label=route_id, source="mock", provider="fixture-route",
        geometry=RouteGeometry(crs="gcj02", points=(
            Location(longitude=121.0, latitude=31.0, crs="gcj02"),
            Location(longitude=121.1, latitude=31.01, crs="gcj02"),
        )),
        distance_m=distance_m, duration_s=duration_s if duration_s is not None else max(60, distance_m // 20),
    )


def telemetry(**changes) -> VehicleTelemetry:
    data = dict(observed_at=NOW, source="simulator", soc_pct=80.0, capacity_kwh=80.0,
                consumption_kwh_per_100km=15.0, motion="parked", speed_kmh=0)
    data.update(changes)
    return VehicleTelemetry(**data)


def charge(*, availability: str = "available", station_id: str = "station-1") -> ChargingCandidate:
    provenance = Provenance(kind="simulated", provider="fixture-energy", observed_at=NOW,
                            valid_until=NOW + timedelta(hours=2))
    return ChargingCandidate(
        station_id=station_id, availability=availability, provenance=provenance,
        available_ports=2, power_kw=50.0, tariff_cny_per_kwh=1.2, connector="ccs",
        detour_m=100, added_energy_kwh=20.0, charge_s=1440, estimated_cost_cny=24.0,
        assumptions=("simulated_power",),
    )


def request(*, stops=(), telemetry_value=None, depart=NOW, arrive_by=None, reserve=15.0,
            fixed_order=True, destination=None):
    return JourneyRequest(
        session_id=uuid4(), vehicle=Vehicle(), telemetry=telemetry_value or telemetry(),
        telemetry_sequence=1, origin=position(), destination=destination or position(121.2, 31.2),
        depart_at=depart, arrive_by=arrive_by or depart + timedelta(hours=4),
        stops=stops, reserve_pct=reserve, fixed_order=fixed_order,
    )


def test_normal_single_leg_is_verified():
    result = plan_journey(request(), lambda _a, _b: route(100_000, "r1"))
    assert result.status == "planned"
    assert result.plan is not None
    plan = result.plan
    assert plan.selected_id is not None
    candidate = plan.candidates[0]
    assert candidate.status == "verified"
    assert candidate.remaining_pct == 61.25
    assert len(candidate.legs) == 1
    assert plan.energy is not None and plan.energy.usable_range_km == 346.666


def test_energy_estimate_missing_values_is_unavailable():
    estimate = build_energy_estimate(request(telemetry_value=telemetry(soc_pct=None)))
    assert estimate.provenance.kind == "estimated"
    assert "soc_pct" in estimate.provenance.unknowns
    assert estimate.usable_range_km is None


def test_unknown_energy_never_selects_route():
    result = plan_journey(request(telemetry_value=telemetry(soc_pct=None)),
                          lambda _a, _b: route(100_000, "r1"))
    assert result.status == "unknown"
    assert result.plan is not None
    assert result.plan.selected_id is None
    assert result.plan.candidates[0].status == "unknown"
    assert "energy_inputs_unavailable" in result.plan.candidates[0].unknowns


def test_missing_route_is_explicit_unknown_without_fake_plan():
    result = plan_journey(request(), lambda _a, _b: None)
    assert result.status == "unknown"
    assert result.plan is None
    assert "路线" in result.explanation
    assert any(item.code == "route_unavailable" for item in result.unknowns)


def test_exact_safety_margin_is_verified_and_below_is_infeasible():
    # usable 64, reserve 12; 346.666... km consumes 52 -> arrival 15.0.
    long_window = NOW + timedelta(hours=10)
    exact = plan_journey(request(arrive_by=long_window),
                         lambda _a, _b: route(346_666, "r1"))
    below = plan_journey(request(arrive_by=long_window),
                         lambda _a, _b: route(350_000, "r2"))
    assert exact.plan is not None and exact.plan.selected_id is not None
    assert exact.plan.candidates[0].status == "verified"
    assert below.plan is not None and below.plan.selected_id is None
    assert below.plan.candidates[0].status == "infeasible"
    assert "arrival_below_reserve" in below.plan.candidates[0].violations


def test_station_reach_and_post_charge_next_leg_are_verified():
    stops = (StopSpec(
        stop_id="stop-1", place_id="place-1", label="模拟充电站",
        location=position(121.05, 31.05), dwell_s=120, required=True,
        arrive_by=NOW + timedelta(hours=3), charges=(charge(),),
    ),)
    routes = [route(100_000, "r1"), route(100_000, "r2")]
    result = plan_journey(
        request(stops=stops, telemetry_value=telemetry(soc_pct=40.0),
                arrive_by=NOW + timedelta(hours=6)),
        lambda _a, _b: routes.pop(0),
    )
    assert result.status == "planned"
    plan = result.plan
    assert plan is not None and plan.selected_id is not None
    candidate = plan.candidates[0]
    assert candidate.status == "verified"
    assert candidate.remaining_pct == 27.5
    assert plan.stops[0].charging == "available"
    assert plan.stops[0].charge is not None
    assert [leg.arrival_soc_pct for leg in candidate.legs] == [21.25, 27.5]


def test_unknown_charge_candidate_is_not_selected():
    unknown = charge(availability="unknown")
    stops = (StopSpec(
        stop_id="stop-1", place_id="place-1", label="未知充电站",
        location=position(121.05, 31.05), dwell_s=60,
        charges=(unknown,),
    ),)
    routes = [route(100_000, "r1"), route(100_000, "r2")]
    result = plan_journey(
        request(stops=stops, telemetry_value=telemetry(soc_pct=40.0),
                arrive_by=NOW + timedelta(hours=6)),
        lambda _a, _b: routes.pop(0),
    )
    assert result.plan is not None
    assert result.plan.selected_id is None
    assert result.plan.candidates[0].status in {"unknown", "infeasible"}
    assert any(item.code == "charging_unverified" for item in result.plan.candidates[0].unknown_details)


def test_per_stop_deadline_violation_is_infeasible():
    stops = (StopSpec(
        stop_id="stop-1", place_id="place-1", label="晚到点",
        location=position(121.05, 31.05), dwell_s=0,
        arrive_by=NOW + timedelta(minutes=30),
    ),)
    routes = [route(100_000, "r1"), route(100_000, "r2")]
    result = plan_journey(request(stops=stops), lambda _a, _b: routes.pop(0))
    assert result.plan is not None
    assert result.plan.selected_id is None
    assert "stop_arrival_deadline" in result.plan.candidates[0].violations


def test_required_stops_keep_declared_order():
    stops = (
        StopSpec(stop_id="stop-a", place_id="place-a", label="A",
                 location=position(121.03, 31.03), dwell_s=0),
        StopSpec(stop_id="stop-b", place_id="place-b", label="B",
                 location=position(121.06, 31.06), dwell_s=0),
    )
    routes = [route(20_000, "r1"), route(20_000, "r2"), route(30_000, "r3")]
    result = plan_journey(request(stops=stops), lambda _a, _b: routes.pop(0))
    assert result.plan is not None
    assert result.plan.selected_id is not None
    assert tuple(s.stop_id for s in result.plan.candidates[0].via) == ("stop-a", "stop-b")
    assert result.plan.required_stops == ("stop-a", "stop-b")


def test_flexible_order_uses_bounded_nearest_stop_heuristic():
    stops = (
        StopSpec(stop_id="far", place_id="place-far", label="远端",
                 location=position(121.15, 31.15), dwell_s=0),
        StopSpec(stop_id="near", place_id="place-near", label="近端",
                 location=position(121.02, 31.02), dwell_s=0),
    )
    routes = [route(5_000, "r1"), route(20_000, "r2"), route(20_000, "r3")]
    result = plan_journey(request(stops=stops, fixed_order=False),
                          lambda _a, _b: routes.pop(0))
    assert result.plan is not None
    assert result.plan.stop_order == "flexible"
    assert tuple(s.stop_id for s in result.plan.candidates[0].via) == ("near", "far")


def test_replan_uses_new_plan_id_and_telemetry():
    base = request()
    first = plan_journey(base, lambda _a, _b: route(100_000, "r1"))
    updated = telemetry(soc_pct=60.0)
    second = replan_journey(base, now=NOW + timedelta(minutes=1), telemetry=updated,
                            telemetry_sequence=2, route_provider=lambda _a, _b: route(100_000, "r1"))
    assert first.plan is not None and second.plan is not None
    assert first.plan.plan_id != second.plan.plan_id
    assert first.plan.telemetry_sequence == 1 and second.plan.telemetry_sequence == 2
    assert second.plan.candidates[0].remaining_pct == 41.25


def test_plan_publishes_through_scenario_hub_with_matching_basis(tmp_path):
    settings = Settings(mode=Mode.DEV, catalog="all10", ledger_path=tmp_path / "ledger.jsonl")
    runtime = create_runtime(settings)
    access = runtime.scenarios.open_cockpit()
    session_id = access.snapshot.session_id
    telemetry_event = SimulatedVehicle().as_event(
        session_id=session_id, sequence=1, vehicle_revision=0)
    asyncio.run(runtime.scenarios.dispatch(session_id, access.token, telemetry_event))
    result = plan_journey(
        JourneyRequest(
            session_id=session_id, vehicle=Vehicle(),
            telemetry=telemetry_event.telemetry, telemetry_sequence=1,
            origin=position(), destination=position(121.2, 31.2),
            depart_at=NOW, arrive_by=NOW + timedelta(hours=4),
        ),
        lambda _a, _b: route(20_000, "r1"),
    )
    assert result.plan is not None
    asyncio.run(runtime.scenarios.set_journey(result.plan))
    assert result.plan.selected_id is not None


def test_business_facts_detect_low_soc_shortfall_and_unknown_evidence():
    low = telemetry(soc_pct=10.0)
    result = plan_journey(request(telemetry_value=low),
                          lambda _a, _b: route(350_000, "r1"))
    facts = detect_journey_facts(low, result)
    assert any(item.kind == "low_soc" for item in facts)
    assert any(item.kind == "route_energy_shortfall" for item in facts)
    assert all(item.requires_confirmation for item in facts)
    unknown = plan_journey(request(telemetry_value=telemetry(soc_pct=None)),
                           lambda _a, _b: route(10_000, "r2"))
    unknown_facts = detect_journey_facts(telemetry(soc_pct=None), unknown)
    assert any(item.kind == "unknown_evidence" for item in unknown_facts)
