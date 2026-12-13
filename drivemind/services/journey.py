"""DriveJourney service: deterministic energy-aware itinerary planning.

This module owns the business algorithm only. It consumes the frozen V4
contracts (VehicleTelemetry, RouteItem, JourneyPlan, JourneyLeg, JourneyStop,
ChargingCandidate, EnergyEstimate) and never calls a provider directly. Callers
inject a route provider; live and mock providers are therefore replaceable and
testable without network access.

The model is deliberately simple and explicitly an estimate. It is not a
production vehicle range predictor and must not be presented as one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from math import floor
from typing import Callable, Iterable, Protocol, Sequence
from uuid import UUID, uuid4

from drivemind.contracts import (
    Location,
    Provenance,
    RouteGeometry,
    RouteItem,
    Vehicle,
)
from drivemind.contracts_v4 import (
    ChargingCandidate,
    EnergyEstimate,
    JourneyCandidate,
    JourneyLeg,
    JourneyPlan,
    JourneyStop,
    UnknownRef,
    VehicleTelemetry,
    Position,
)
from .common import haversine_m, stable_id

RESERVE_DEFAULT = 15.0
MODEL = "linear_distance_v1"
ERROR_BAND = 0.18
DEFAULT_ROUTE_SOURCE = "mock"


class JourneyInputError(ValueError):
    """Invalid caller input (not an unknown provider field)."""


class RouteProvider(Protocol):
    def __call__(self, origin: Location, destination: Location) -> RouteItem | None:
        ...


@dataclass(frozen=True)
class StopSpec:
    """One intermediate stop instance (not the final destination)."""

    stop_id: str
    place_id: str
    label: str
    location: Position
    dwell_s: int = 0
    required: bool = True
    arrive_by: datetime | None = None
    depart_by: datetime | None = None
    charges: tuple[ChargingCandidate, ...] = ()


@dataclass(frozen=True)
class JourneyRequest:
    session_id: UUID
    vehicle: Vehicle
    telemetry: VehicleTelemetry
    telemetry_sequence: int
    origin: Position
    destination: Position
    depart_at: datetime
    arrive_by: datetime
    stops: tuple[StopSpec, ...] = ()
    reserve_pct: float = RESERVE_DEFAULT
    fixed_order: bool = True
    temperature_c: float | None = None
    now: datetime | None = None


@dataclass(frozen=True)
class JourneyResult:
    plan: JourneyPlan | None
    status: str  # planned | unknown | infeasible
    explanation: str
    unknowns: tuple[UnknownRef, ...] = ()


def _position(location: Location, *, source: str = "simulator",
              observed_at: datetime | None = None, accuracy_m: float | None = None) -> Position:
    return Position(point=location, source=source, observed_at=observed_at or datetime.now(UTC),
                    accuracy_m=accuracy_m)


def _provenance(*, kind: str, provider: str | None, observed_at: datetime | None,
                valid_until: datetime | None = None, degraded: bool = False,
                unknowns: Iterable[str] = ()) -> Provenance:
    return Provenance(kind=kind, provider=provider, observed_at=observed_at,
                      valid_until=valid_until, degraded=degraded, unknowns=tuple(unknowns))


def _soc_after(soc: float, energy_kwh: float, capacity_kwh: float) -> float:
    return soc - 100.0 * energy_kwh / capacity_kwh


def _energy_factor(temperature_c: float | None) -> float:
    if temperature_c is None:
        return 1.0
    if temperature_c < 0:
        return 1.20
    if temperature_c < 8:
        return 1.12
    if temperature_c > 32:
        return 1.10
    return 1.0


def build_energy_estimate(request: JourneyRequest) -> EnergyEstimate:
    """Create the frozen EnergyEstimate from the authoritative telemetry.

    Missing capacity/SOC/consumption stays unavailable; it is never replaced by
    a fixture or a model-supplied value.
    """
    telemetry = request.telemetry
    provenance = _provenance(
        kind="estimated", provider="drivemind-journey",
        observed_at=telemetry.observed_at,
        valid_until=telemetry.observed_at + timedelta(minutes=10),
        unknowns=tuple(
            name for name, value in (
                ("capacity_kwh", telemetry.capacity_kwh),
                ("soc_pct", telemetry.soc_pct),
                ("consumption_kwh_per_100km", telemetry.consumption_kwh_per_100km),
            ) if value is None
        ),
    )
    complete = (telemetry.capacity_kwh is not None and telemetry.soc_pct is not None
                and telemetry.consumption_kwh_per_100km is not None)
    usable_range = None
    if complete:
        maximum = (telemetry.capacity_kwh * max(0.0, telemetry.soc_pct - request.reserve_pct)
                   / telemetry.consumption_kwh_per_100km)
        # Round down; the contract compares against the exact upper bound.
        usable_range = floor(maximum * 1000) / 1000
    return EnergyEstimate(
        vehicle_revision=request.vehicle.revision,
        telemetry_sequence=request.telemetry_sequence,
        provenance=provenance,
        capacity_kwh=telemetry.capacity_kwh,
        consumption_kwh_per_100km=telemetry.consumption_kwh_per_100km,
        initial_soc_pct=telemetry.soc_pct,
        reserve_pct=request.reserve_pct,
        usable_range_km=usable_range,
        assumptions=("linear_distance_v1", "simulated_vehicle_parameters", "reserve_policy")
        if complete else ("energy_inputs_unavailable",),
    )


def _combine_routes(routes: Sequence[RouteItem], *, now: datetime) -> RouteItem:
    points: list[Location] = []
    crs = routes[0].geometry.crs
    for route in routes:
        for point in route.geometry.points:
            location = Location(longitude=point.longitude, latitude=point.latitude, crs=crs)
            if not points or points[-1] != location:
                points.append(location)
    if len(points) < 2:
        raise JourneyInputError("aggregate route has fewer than two points")
    sources = {route.source for route in routes}
    source = next(iter(sources)) if len(sources) == 1 else "mock"
    provider = routes[0].provider if routes else "journey"
    return RouteItem(
        kind="route", id=stable_id("journey", routes[0].id, "aggregate", len(routes)),
        label="DriveJourney", source=source, provider=provider,
        geometry=RouteGeometry(crs=crs, points=tuple(points)),
        distance_m=sum(route.distance_m for route in routes),
        duration_s=sum(route.duration_s for route in routes),
        provenance=_provenance(kind="simulated" if source == "mock" else "real",
                               provider=provider, observed_at=now,
                               valid_until=now + timedelta(minutes=10)),
    )


def _best_charge(candidates: Sequence[ChargingCandidate], *, arrival: datetime,
                 departure: datetime) -> ChargingCandidate | None:
    """Filter by hard availability/evidence, then prefer a defensible trade-off."""
    usable = [candidate for candidate in candidates
              if candidate.availability == "available" and candidate.usable_at(arrival, departure)]
    if not usable:
        return None
    return min(usable, key=lambda candidate: (
        candidate.detour_m if candidate.detour_m is not None else 10**9,
        candidate.estimated_cost_cny if candidate.estimated_cost_cny is not None else 10**9,
        candidate.charge_s if candidate.charge_s is not None else 10**9,
        candidate.added_energy_kwh if candidate.added_energy_kwh is not None else 10**9,
        candidate.station_id,
    ))


def _stop_from_spec(spec: StopSpec) -> JourneyStop:
    if not spec.stop_id or not spec.place_id:
        raise JourneyInputError("stop instance and place IDs are required")
    return JourneyStop(
        place_id=spec.place_id, location=spec.location, dwell_s=spec.dwell_s,
        stop_id=spec.stop_id, required=spec.required,
        arrive_by=spec.arrive_by, depart_by=spec.depart_by,
    )


def plan_journey(request: JourneyRequest, route_provider: RouteProvider) -> JourneyResult:
    """Plan a bounded itinerary and return a frozen JourneyPlan or an explicit failure.

    Unknown energy or missing routes produce no fake plan. Infeasible but
    fully routed plans are returned with a candidate marked infeasible and no
    selected route so the UI can explain the blocking constraint.
    """
    now = request.now or datetime.now(UTC)
    if request.depart_at >= request.arrive_by:
        return JourneyResult(None, "infeasible", "出发时间必须早于到达截止时间。")
    if not 0 <= request.reserve_pct <= 100:
        raise JourneyInputError("reserve_pct must be between 0 and 100")
    ordered_stops = list(request.stops)
    if not request.fixed_order:
        # Bounded deterministic insertion heuristic: nearest stop first. This
        # is deliberately not an unbounded TSP; required instances stay present.
        ordered_stops.sort(key=lambda spec: (
            haversine_m(request.origin.point, spec.location.point), spec.stop_id))

    stops = [_stop_from_spec(spec) for spec in ordered_stops]
    required_stops = tuple(spec.stop_id for spec in ordered_stops if spec.required)
    if len({stop.stop_id for stop in stops}) != len(stops):
        raise JourneyInputError("duplicate stop_id")
    if len(set(required_stops)) != len(required_stops):
        raise JourneyInputError("required stop IDs must be unique")
    if any(spec.arrive_by and spec.arrive_by < request.depart_at for spec in ordered_stops):
        raise JourneyInputError("stop deadline precedes journey departure")

    energy = build_energy_estimate(request)
    telemetry = request.telemetry
    complete_energy = (telemetry.capacity_kwh is not None and telemetry.soc_pct is not None
                       and telemetry.consumption_kwh_per_100km is not None)

    # Resolve route legs first. A missing route means no fake aggregate route.
    current = request.origin.point
    points = [request.origin.point]
    targets = [spec.location.point for spec in ordered_stops] + [request.destination.point]
    routes: list[RouteItem] = []
    for target in targets:
        route = route_provider(current, target)
        if route is None:
            return JourneyResult(
                None, "unknown",
                "地图未返回完整路线，不能生成虚构距离或到站时间。",
                (UnknownRef(code="route_unavailable", field="route", provider="map"),),
            )
        routes.append(route)
        points.append(target)
        current = target

    aggregate = _combine_routes(routes, now=now)
    unknown_details: list[UnknownRef] = []
    if not complete_energy:
        unknown_details.append(UnknownRef(code="energy_inputs_unavailable", field="energy"))
    if not telemetry.provenance and telemetry.source not in ("simulator", "real"):
        unknown_details.append(UnknownRef(code="telemetry_source_unverified", field="telemetry"))

    # Build legs and stop charging sequentially. The candidate remains
    # conditional/unknown if an energy basis is missing.
    leg_models: list[JourneyLeg] = []
    via_specs = list(ordered_stops)
    soc = telemetry.soc_pct
    clock = request.depart_at
    total_energy = 0.0
    final_soc: float | None = None
    violation_codes: list[str] = []
    explanations: list[str] = []
    verified = complete_energy and not unknown_details
    stops_with_charge: dict[str, ChargingCandidate] = {}

    for index, route in enumerate(routes):
        leg_from = None if index == 0 else via_specs[index - 1].stop_id
        leg_to = None if index == len(via_specs) else via_specs[index].stop_id
        # A route without energy evidence still has a real route/provenance;
        # only calculate SOC when all energy inputs are known.
        energy_used = None
        arrival_soc = None
        departure_soc = None
        if complete_energy:
            factor = _energy_factor(request.temperature_c)
            energy_used = route.distance_m / 1000.0 * telemetry.consumption_kwh_per_100km / 100.0 * factor
            departure_soc = soc
            arrival_soc = _soc_after(soc, energy_used, telemetry.capacity_kwh)
            soc = arrival_soc
            total_energy += energy_used
            if arrival_soc + 1e-6 < request.reserve_pct:
                violation_codes.append("arrival_below_reserve")
                explanations.append(f"第{index + 1}段到达电量{arrival_soc:.1f}%低于安全余量。")
            # Percent is 0..100; a physically impossible negative estimate is
            # retained as a violation rather than clamped to a fake 0%/100%.
            if not 0 <= departure_soc <= 100 or not 0 <= arrival_soc <= 100:
                departure_soc = None
                arrival_soc = None
        leg_clock = clock
        clock = clock + timedelta(seconds=route.duration_s)
        leg_models.append(JourneyLeg(
            leg_id=stable_id("leg", index + 1, leg_from or "origin", leg_to or "destination"),
            from_stop_id=leg_from, to_stop_id=leg_to, route=route,
            depart_at=leg_clock, arrive_at=clock,
            departure_soc_pct=departure_soc, arrival_soc_pct=arrival_soc,
            estimated_kwh=energy_used,
            assumptions=("linear_distance_v1", "map_route_distance") if complete_energy
            else ("linear_distance_v1", "energy_inputs_unavailable"),
        ))
        if index == len(via_specs):
            break
        spec = via_specs[index]
        if spec.arrive_by is not None and clock > spec.arrive_by:
            violation_codes.append("stop_arrival_deadline")
            explanations.append(f"{spec.label}到达时间晚于要求。")
        if complete_energy and spec.charges:
            # Charge only when the remaining legs would otherwise violate the
            # reserve. A station on the route is not a reason to stop by itself.
            remaining_energy = 0.0
            if soc is not None and telemetry.capacity_kwh and telemetry.consumption_kwh_per_100km:
                factor = _energy_factor(request.temperature_c)
                remaining_energy = sum(
                    route.distance_m / 1000.0 * telemetry.consumption_kwh_per_100km / 100.0 * factor
                    for route in routes[index + 1:])
            needs_charge = (soc is not None and telemetry.capacity_kwh is not None
                            and _soc_after(soc, remaining_energy, telemetry.capacity_kwh)
                            < request.reserve_pct)
            if needs_charge:
                usable = _best_charge(spec.charges, arrival=clock,
                                      departure=clock + timedelta(seconds=spec.dwell_s))
                if usable is None:
                    unknown_details.extend(
                        UnknownRef(code="charging_unverified", field="charging", stop_id=spec.stop_id)
                        for _ in [0]
                    )
                    violation_codes.append("no_usable_charging")
                    explanations.append(f"{spec.label}需要补能，但没有可验证的补能候选。")
                else:
                    stops_with_charge[spec.stop_id] = usable
                    stops[index] = stops[index].model_copy(update={
                        "charging": usable.availability, "charge": usable,
                        "charging_provenance": usable.provenance,
                    })
                    clock = clock + timedelta(seconds=usable.charge_s or 0)
                    assert usable.added_energy_kwh is not None
                    soc = (soc or 0.0) + 100.0 * usable.added_energy_kwh / telemetry.capacity_kwh
                    if soc > 100 + 1e-6:
                        violation_codes.append("charging_exceeds_capacity")
                        explanations.append(f"{spec.label}补能超过电池容量。")
        clock = clock + timedelta(seconds=spec.dwell_s)
        if spec.depart_by is not None and clock > spec.depart_by:
            violation_codes.append("stop_depart_deadline")
            explanations.append(f"{spec.label}离开时间晚于要求。")
        final_soc = soc

    if clock > request.arrive_by:
        violation_codes.append("journey_deadline")
        explanations.append("行程预计到达时间晚于用户截止时间。")

    # Fill final SOC from the last route leg (after charging/dwell at stops).
    if complete_energy:
        final_soc = soc if 0 <= soc <= 100 else None
    if complete_energy and final_soc is not None and final_soc + 1e-6 < request.reserve_pct:
        if "arrival_below_reserve" not in violation_codes:
            violation_codes.append("arrival_below_reserve")
            explanations.append("最终到达电量低于安全余量。")

    # A route observation that is already expired at the scheduled departure
    # cannot support a *verified* future itinerary.  Keep the route preview and
    # stops, but downgrade the candidate to unknown instead of raising a 500
    # from the frozen JourneyPlan evidence validator.
    for index, leg in enumerate(leg_models):
        provenance = leg.route.provenance
        if provenance and provenance.valid_until and leg.depart_at >= provenance.valid_until:
            unknown_details.append(UnknownRef(
                code="route_evidence_expired_at_departure", field="route",
                stop_id=(leg_models[index].to_stop_id or None)))
    status = ("infeasible" if violation_codes
              else "verified" if verified and not unknown_details
              else "unknown")
    candidate = JourneyCandidate(
        route=aggregate, via=tuple(stops), legs=tuple(leg_models),
        estimated_kwh=total_energy if complete_energy else None,
        remaining_pct=final_soc if complete_energy else None,
        violations=tuple(dict.fromkeys(violation_codes)),
        unknowns=tuple(dict.fromkeys(item.code for item in unknown_details)),
        status=status,
        unknown_details=tuple(unknown_details),
        explanation="；".join(explanations) or ("可验证行程计划。" if status == "verified"
                                                else "能源或充电证据不完整，未选中路线。"),
    )
    plan = JourneyPlan(
        plan_id=uuid4(), session_id=request.session_id,
        vehicle_revision=request.vehicle.revision,
        telemetry_sequence=request.telemetry_sequence,
        depart_at=request.depart_at, arrive_by=request.arrive_by,
        reserve_pct=request.reserve_pct,
        required_stops=required_stops, candidates=(candidate,),
        selected_id=aggregate.id if status == "verified" else None,
        energy=energy, stops=tuple(stops), stop_order="fixed" if request.fixed_order else "flexible",
        earliest_depart_at=None, latest_depart_at=None,
    )
    if status == "verified":
        explanation = "可验证行程计划：安全余量、逐段能源和到站时间均满足。"
    elif status == "infeasible":
        explanation = "；".join(explanations) or "行程存在硬约束冲突。"
    else:
        explanation = "；".join(explanations) or "存在未知能源或充电证据，未选中路线。"
    return JourneyResult(plan, "planned" if status in ("verified", "infeasible") else "unknown",
                         explanation, tuple(unknown_details))


@dataclass(frozen=True)
class JourneyFact:
    """Business fact for the future event/task layer; no vehicle writes."""

    kind: str
    severity: str
    message: str
    source: str
    requires_confirmation: bool = True
    stop_id: str | None = None


def detect_journey_facts(telemetry: VehicleTelemetry, result: JourneyResult,
                         *, threshold_pct: float = 15.0) -> tuple[JourneyFact, ...]:
    """Derive low-SOC/route/charging/time facts from a plan observation.

    The frozen ScenarioEvent currently only accepts telemetry events. These
    facts are deliberately returned as data for the W10/W11/W13 extension; they
    never change a Vehicle and never call a model.
    """
    facts: list[JourneyFact] = []
    if telemetry.soc_pct is not None and telemetry.soc_pct < threshold_pct:
        facts.append(JourneyFact(
            kind="low_soc", severity="urgent",
            message=f"当前SOC {telemetry.soc_pct:.1f}%低于安全阈值 {threshold_pct:.1f}%",
            source="simulator" if telemetry.source == "simulator" else "provider",
        ))
    if result.plan:
        candidate = result.plan.candidates[0] if result.plan.candidates else None
        if candidate:
            for code in candidate.violations:
                kind = {
                    "arrival_below_reserve": "route_energy_shortfall",
                    "no_usable_charging": "charging_unavailable",
                    "stop_arrival_deadline": "trip_delay",
                    "stop_depart_deadline": "trip_delay",
                    "journey_deadline": "trip_delay",
                }.get(code, "journey_infeasible")
                facts.append(JourneyFact(
                    kind=kind, severity="urgent" if kind in {"route_energy_shortfall",
                                                               "charging_unavailable"} else "normal",
                    message=candidate.explanation or code,
                    source="simulator" if telemetry.source == "simulator" else "provider",
                ))
            for unknown in candidate.unknown_details:
                if unknown.code in {"charging_unverified", "route_unavailable"}:
                    facts.append(JourneyFact(
                        kind="unknown_evidence", severity="normal",
                        message=f"{unknown.field or '数据'}不可验证，不能自动执行",
                        source="provider", stop_id=unknown.stop_id,
                    ))
    if result.status == "unknown" and not facts:
        facts.append(JourneyFact(kind="unknown_evidence", severity="normal",
                                 message=result.explanation, source="algorithm"))
    # Deterministic order: urgent first, then stable kind/message.
    return tuple(sorted(facts, key=lambda item: (item.severity != "urgent", item.kind,
                                                 item.message, item.stop_id or "")))


def replan_journey(previous: JourneyRequest, *, now: datetime,
                   depart_at: datetime | None = None,
                   stops: tuple[StopSpec, ...] | None = None,
                   telemetry: VehicleTelemetry | None = None,
                   telemetry_sequence: int | None = None,
                   route_provider: RouteProvider) -> JourneyResult:
    """Re-run planning from a new observation; old confirmations must not carry.

    This is intentionally a fresh plan with a new plan_id; callers publish it
    through ScenarioHub.set_journey only after its basis is revalidated.
    """
    from dataclasses import replace

    updated = replace(
        previous,
        depart_at=depart_at or previous.depart_at,
        stops=stops if stops is not None else previous.stops,
        telemetry=telemetry or previous.telemetry,
        telemetry_sequence=telemetry_sequence if telemetry_sequence is not None
        else previous.telemetry_sequence,
        now=now,
    )
    return plan_journey(updated, route_provider)
