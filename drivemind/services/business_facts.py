"""Domain facts for the F4 ``ScenarioHub.publish_fact`` path.

Business modules only *observe and propose*; a fact never grants a vehicle
write.  Evidence is always bound to the current vehicle revision, telemetry
sequence and a fresh observation window.  Missing/unknown provider fields simply
produce no fact instead of an invented availability/tariff value.

The frozen ``BusinessFact`` contract has only navigation/parking/energy kinds.
Weather and multi-day trip facts are exposed as :class:`AdvisoryFact` for the
future W10/W11/W13 event extension; they are not silently put into a different
BusinessFact kind.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from drivemind.contracts import PlaceItem, Provenance
from drivemind.contracts_v4 import BusinessFact, VehicleTelemetry
from drivemind.core.scenarios import ScenarioError, ScenarioHub

from .common import haversine_m

DEFAULT_RESERVE_PCT = 15.0
FACT_TTL = timedelta(minutes=2)
NAVIGATION_NEAR_M = 2000


@dataclass(frozen=True)
class AdvisoryFact:
    """Non-BusinessFact weather/trip/advisory evidence for Codex task wiring."""

    kind: str
    message: str
    provenance: Provenance
    vehicle_revision: int
    telemetry_sequence: int
    journey_id: UUID | None = None
    stop_id: str | None = None


def _latest(hub: ScenarioHub, session_id: UUID):
    session = hub.runtime.sessions.get(session_id)
    book = hub.books.get(session_id)
    if session is None or book is None or book.latest is None:
        return None, None
    return session, book.latest


def _telemetry_evidence(telemetry: VehicleTelemetry, *, now: datetime) -> Provenance | None:
    source_prov = telemetry.provenance
    if source_prov is not None:
        if (source_prov.kind not in {"real", "simulated", "estimated", "cached"}
                or source_prov.provider is None or source_prov.observed_at is None
                or source_prov.degraded or source_prov.unknowns):
            return None
        kind = source_prov.kind
        provider = source_prov.provider
    else:
        kind = "real" if telemetry.source == "real" else "simulated"
        provider = "telemetry"
    observed = telemetry.observed_at
    return Provenance(kind=kind, provider=provider, observed_at=observed,
                      valid_until=max(now, observed) + FACT_TTL)


def _next_sequence_for(session, latest, kind: str) -> int:
    previous = session.business_facts.get(kind)
    return max(latest.sequence, previous.sequence if previous else 0) + 1


def _fact(kind: str, state: str, session, latest, provenance: Provenance,
          *, journey_id: UUID | None = None) -> BusinessFact:
    return BusinessFact(
        session_id=session.session_id, fact_id=uuid4(),
        sequence=_next_sequence_for(session, latest, kind), kind=kind, state=state,
        provenance=provenance, vehicle_revision=session.vehicle.revision,
        telemetry_sequence=latest.sequence, journey_id=journey_id,
    )


def energy_fact(hub: ScenarioHub, session_id: UUID) -> BusinessFact | None:
    session, latest = _latest(hub, session_id)
    if session is None or latest is None:
        return None
    telemetry = latest.telemetry
    if telemetry.soc_pct is None:
        return None
    now = hub.clock()
    evidence = _telemetry_evidence(telemetry, now=now)
    if evidence is None:
        return None
    plan = session.journey
    if plan is not None and not hub._journey_basis_current(session, latest, plan):
        return None
    reserve = (plan.energy.reserve_pct if plan and plan.energy else DEFAULT_RESERVE_PCT)
    state: str
    if plan is not None and plan.candidates:
        selected = next((c for c in plan.candidates if c.route.id == plan.selected_id), None)
        if selected is not None and selected.remaining_pct is not None:
            state = "sufficient" if selected.remaining_pct >= reserve else "charge_required"
        elif any(c.status == "infeasible" for c in plan.candidates):
            state = "charge_required"
        else:
            return None
    else:
        state = "charge_required" if telemetry.soc_pct <= reserve else "sufficient"
    return _fact("energy", state, session, latest, evidence,
                 journey_id=plan.plan_id if plan else None)


def navigation_fact(hub: ScenarioHub, session_id: UUID) -> BusinessFact | None:
    session, latest = _latest(hub, session_id)
    if session is None or latest is None or session.journey is None:
        return None
    telemetry = latest.telemetry
    position = telemetry.position
    if position is None:
        return None
    plan = session.journey
    if not hub._journey_basis_current(session, latest, plan):
        return None
    selected = next((candidate for candidate in plan.candidates
                     if candidate.route.id == plan.selected_id), None)
    if selected is None:
        return None
    points = selected.route.geometry.points
    if not points:
        return None
    destination = points[-1]
    remaining_m = haversine_m(position.point, destination)  # type: ignore[arg-type]
    state = "arrived" if remaining_m <= 120 else ("near_destination" if remaining_m <= NAVIGATION_NEAR_M
                                                   else "active")
    evidence = _telemetry_evidence(telemetry, now=hub.clock())
    if evidence is None:
        return None
    return _fact("navigation", state, session, latest, evidence,
                 journey_id=plan.plan_id)


def parking_fact(hub: ScenarioHub, session_id: UUID,
                 item: PlaceItem) -> BusinessFact | None:
    """Publish availability only when the parking item actually has it.

    Live AMap parking items deliberately have no availability field, so this
    returns None.  A simulated snapshot can publish because its value and
    provenance are explicitly labelled simulated.
    """
    session, latest = _latest(hub, session_id)
    if session is None or latest is None:
        return None
    available = item.attributes.get("available_spaces")
    if type(available) is not int:
        return None
    if available < 0:
        return None
    provenance = item.provenance
    if provenance is None or provenance.kind not in {"real", "simulated"}:
        return None
    # A mock parking result explicitly labels availability as a simulated
    # snapshot while still listing live-only unknowns.  Keep that honest: the
    # fact itself stays simulated and never claims live availability.
    simulated_snapshot = (item.source == "mock"
                          and item.attributes.get("availability_kind") == "simulated_snapshot")
    if provenance.degraded or (provenance.unknowns and not simulated_snapshot):
        return None
    if provenance.observed_at is None or provenance.valid_until is None:
        return None
    now = hub.clock()
    if not provenance.observed_at <= now < provenance.valid_until:
        return None
    if item.source == "real":
        # A live item with no provider-returned availability was already rejected;
        # never infer availability from a generic POI or a stale snapshot.
        return None
    state = "available" if available > 0 else "unavailable"
    # The frozen BusinessFact validator cannot carry field-level unknowns.  For
    # an explicitly simulated snapshot, availability is known *as simulated*;
    # the live-only unknowns from the raw item are not part of this simulated
    # fact.  The provenance kind/provider still say simulated, never real.
    fact_evidence = (provenance.model_copy(update={"unknowns": ()})
                     if simulated_snapshot else provenance)
    return _fact("parking", state, session, latest, fact_evidence)


async def publish_energy_fact(hub: ScenarioHub, session_id: UUID) -> BusinessFact | None:
    fact = energy_fact(hub, session_id)
    if fact is not None:
        await hub.publish_fact(fact)
    return fact


async def publish_navigation_fact(hub: ScenarioHub, session_id: UUID) -> BusinessFact | None:
    fact = navigation_fact(hub, session_id)
    if fact is not None:
        await hub.publish_fact(fact)
    return fact


async def publish_parking_fact(hub: ScenarioHub, session_id: UUID,
                               item: PlaceItem) -> BusinessFact | None:
    fact = parking_fact(hub, session_id, item)
    if fact is not None:
        await hub.publish_fact(fact)
    return fact


def weather_advisory(hub: ScenarioHub, session_id: UUID, *, city: str,
                     condition: str, impact: str) -> AdvisoryFact | None:
    """Return weather-impact evidence for the future event/task extension."""
    session, latest = _latest(hub, session_id)
    if session is None or latest is None:
        return None
    evidence = _telemetry_evidence(latest.telemetry, now=hub.clock())
    if evidence is None:
        return None
    return AdvisoryFact(kind="weather_impact", message=f"{city}当前{condition}，{impact}",
                        provenance=evidence, vehicle_revision=session.vehicle.revision,
                        telemetry_sequence=latest.sequence,
                        journey_id=session.journey.plan_id if session.journey else None)


def trip_advisory(hub: ScenarioHub, session_id: UUID, *, message: str,
                  journey_id: UUID | None = None) -> AdvisoryFact | None:
    session, latest = _latest(hub, session_id)
    if session is None or latest is None:
        return None
    evidence = _telemetry_evidence(latest.telemetry, now=hub.clock())
    if evidence is None:
        return None
    return AdvisoryFact(kind="trip_impact", message=message, provenance=evidence,
                        vehicle_revision=session.vehicle.revision,
                        telemetry_sequence=latest.sequence,
                        journey_id=journey_id or (session.journey.plan_id if session.journey else None))


def service_advisory(hub: ScenarioHub, session_id: UUID, *, service: str,
                     state: str, message: str) -> AdvisoryFact | None:
    """Service unavailable/recovered evidence; not a frozen BusinessFact kind."""
    session, latest = _latest(hub, session_id)
    if session is None or latest is None:
        return None
    evidence = _telemetry_evidence(latest.telemetry, now=hub.clock())
    if evidence is None:
        return None
    return AdvisoryFact(kind=f"service_{state}", message=f"{service}：{message}",
                        provenance=evidence, vehicle_revision=session.vehicle.revision,
                        telemetry_sequence=latest.sequence,
                        journey_id=session.journey.plan_id if session.journey else None)
