"""Simulated vehicle anomaly and mock-manual linkage.

The frozen telemetry contract has no fault field, so anomalies are an explicit
observation-source result, not a new Vehicle state and not a fake telemetry
attribute.  The manual text is self-authored mock content and always says so.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from drivemind.contracts_v4 import VehicleTelemetry

from .fixtures import fixture_items

FAULTS: dict[str, dict[str, object]] = {
    "battery_low": {"severity": "urgent", "title": "低压/电量不足",
                    "manual_id": "manual-010", "message": "模拟电池电量偏低，建议检查充电或搭电流程。"},
    "tire_pressure_low": {"severity": "urgent", "title": "胎压偏低",
                          "manual_id": "manual-007", "message": "模拟胎压偏低，建议安全停车检查轮胎。"},
    "washer_fluid_low": {"severity": "normal", "title": "玻璃水偏低",
                         "manual_id": "manual-009", "message": "模拟玻璃水液位偏低，可补充合格玻璃水。"},
    "adas_unavailable": {"severity": "normal", "title": "驾驶辅助暂不可用",
                         "manual_id": "manual-006", "message": "模拟驾驶辅助不可用，请人工接管。"},
    "coolant_overheat": {"severity": "urgent", "title": "冷却液温度过高",
                         "manual_id": "manual-014", "message": "模拟冷却液温度过高，建议安全停车检查。"},
    "door_open": {"severity": "urgent", "title": "车门/警示状态",
                  "manual_id": "manual-012", "message": "模拟车门警示，请确认安全后再行驶。"},
    "sensor_blocked": {"severity": "normal", "title": "传感器遮挡",
                       "manual_id": "manual-014", "message": "模拟传感器遮挡，请清洁后再使用相关功能。"},
}

# Deterministic low-SOC threshold for the development simulator.  This is a
# conservative product threshold, not a real battery-management value.
LOW_SOC_PCT = 10.0


@dataclass(frozen=True)
class Anomaly:
    code: str
    severity: str
    title: str
    message: str
    manual_id: str | None
    manual_title: str | None
    source: str
    observed_at: datetime
    vehicle_revision: int
    telemetry_sequence: int


def _manual(manual_id: object) -> dict | None:
    for row in fixture_items("manual"):
        if str(row.get("id")) == manual_id:
            return row
    return None


def anomaly(code: str, *, observed_at: datetime | None = None,
            vehicle_revision: int = 0, telemetry_sequence: int = 0) -> Anomaly:
    if code not in FAULTS:
        raise ValueError(f"unknown simulated fault: {code}")
    definition = FAULTS[code]
    manual_row = _manual(definition["manual_id"])
    return Anomaly(
        code=code, severity=str(definition["severity"]), title=str(definition["title"]),
        message=str(definition["message"]), manual_id=definition["manual_id"],  # type: ignore[arg-type]
        manual_title=str(manual_row["title"]) if manual_row else None,
        source="simulator", observed_at=observed_at or datetime.now(UTC),
        vehicle_revision=vehicle_revision, telemetry_sequence=telemetry_sequence,
    )


def anomalies_for(telemetry: VehicleTelemetry, *, low_soc_pct: float = LOW_SOC_PCT,
                  simulated_codes: tuple[str, ...] = (),
                  vehicle_revision: int = 0, telemetry_sequence: int = 0) -> tuple[Anomaly, ...]:
    """Return deterministic anomalies from explicit sources, never invented ones."""
    entries: list[Anomaly] = []
    if telemetry.soc_pct is not None and telemetry.soc_pct <= low_soc_pct:
        entries.append(anomaly("battery_low", observed_at=telemetry.observed_at,
                               vehicle_revision=vehicle_revision,
                               telemetry_sequence=telemetry_sequence))
    for code in simulated_codes:
        if code == "battery_low":
            continue
        entries.append(anomaly(code, observed_at=telemetry.observed_at,
                               vehicle_revision=vehicle_revision,
                               telemetry_sequence=telemetry_sequence))
    return tuple(sorted(entries, key=lambda item: (item.severity != "urgent", item.code)))
