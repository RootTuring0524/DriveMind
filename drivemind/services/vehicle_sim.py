"""Deterministic simulated telemetry source for DriveJourney development.

This is an *observation source*, not a second control authority. Cabin controls
remain exclusively in ``Session.vehicle``; this object only produces
``VehicleTelemetry`` observations for the ScenarioHub's controlled event path.
It never calls a provider and never writes a Vehicle directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from drivemind.contracts import Location, Provenance
from drivemind.contracts_v4 import Position, ScenarioEvent, VehicleTelemetry


@dataclass
class SimulatedVehicle:
    """State of the simulated telemetry source (not the control authority)."""

    capacity_kwh: float | None = 80.0
    consumption_kwh_per_100km: float | None = 15.0
    soc_pct: float | None = 80.0
    motion: str | None = "parked"
    speed_kmh: float | None = 0.0
    position: Location | None = None
    source: str = "simulator"
    observed_at: datetime | None = None
    fault_codes: tuple[str, ...] = ()

    def __post_init__(self):
        if self.capacity_kwh is not None and self.capacity_kwh <= 0:
            raise ValueError("capacity_kwh must be positive")
        if self.consumption_kwh_per_100km is not None and self.consumption_kwh_per_100km <= 0:
            raise ValueError("consumption must be positive")
        if self.soc_pct is not None and not 0 <= self.soc_pct <= 100:
            raise ValueError("soc must be within 0..100")
        if len(set(self.fault_codes)) != len(self.fault_codes):
            raise ValueError("duplicate fault code")
        if self.position is None:
            self.position = Location(longitude=121.47, latitude=31.23, crs="gcj02")

    def observe(self, now: datetime | None = None,
                *, accuracy_m: float | None = None) -> VehicleTelemetry:
        observed = now or datetime.now(UTC)
        self.observed_at = observed
        return VehicleTelemetry(
            observed_at=observed, source="simulator",
            provenance=Provenance(kind="simulated", provider="dsh-vehicle-sim",
                                  observed_at=observed,
                                  valid_until=observed + timedelta(seconds=60)),
            soc_pct=self.soc_pct, capacity_kwh=self.capacity_kwh,
            consumption_kwh_per_100km=self.consumption_kwh_per_100km,
            motion=self.motion, speed_kmh=self.speed_kmh,
            position=Position(point=self.position, source="simulator",
                              observed_at=observed, accuracy_m=accuracy_m),
        )

    def drive(self, *, distance_km: float, duration_s: int,
              destination: Location | None = None) -> VehicleTelemetry:
        """Advance the simulated observation; no control state is changed."""
        if distance_km < 0 or duration_s <= 0:
            raise ValueError("distance/duration must be non-negative and positive")
        if self.capacity_kwh is not None and self.consumption_kwh_per_100km is not None:
            used = distance_km * self.consumption_kwh_per_100km / 100.0
            self.soc_pct = max(0.0, (self.soc_pct or 0.0) - used / self.capacity_kwh * 100.0)
        if destination is not None:
            self.position = destination
        self.motion = "driving"
        self.speed_kmh = round(distance_km * 1000.0 / duration_s * 3.6, 1)
        return self.observe()

    def park(self) -> VehicleTelemetry:
        self.motion = "parked"
        self.speed_kmh = 0.0
        return self.observe()

    def inject_fault(self, code: str) -> None:
        if code not in self.fault_codes:
            self.fault_codes = (*self.fault_codes, code)

    def clear_fault(self, code: str | None = None) -> None:
        self.fault_codes = () if code is None else tuple(item for item in self.fault_codes if item != code)

    def as_event(self, *, session_id, sequence: int, vehicle_revision: int,
                 now: datetime | None = None) -> ScenarioEvent:
        return ScenarioEvent(
            event_id=__import__("uuid").uuid4(), session_id=session_id,
            kind="telemetry", vehicle_revision=vehicle_revision,
            sequence=sequence, telemetry=self.observe(now),
        )
