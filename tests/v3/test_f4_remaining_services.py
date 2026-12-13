"""F4 remaining-service tests: anomalies/manual, weather travel, cross-domain stops."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

from drivemind.contracts import ListItem, Provenance
from drivemind.contracts_v4 import ChargingCandidate
from drivemind.services.energy import charging_candidate_from_place
from drivemind.services.journey import _best_charge
from drivemind.services.common import place_item
from drivemind.services.journey_adapter import (
    cinema_stop_from_item,
    stop_from_item,
    stops_from_items,
)
from drivemind.services.vehicle_diagnostics import anomalies_for, anomaly
from drivemind.services.vehicle_sim import SimulatedVehicle
from drivemind.services.weather import result as weather_result, travel_assessment


def test_simulated_faults_link_to_mock_manual():
    observed = datetime.now(UTC)
    low = anomalies_for(
        SimulatedVehicle(soc_pct=8.0).observe(observed),
        simulated_codes=("tire_pressure_low",),
        vehicle_revision=2, telemetry_sequence=4,
    )
    assert [item.code for item in low] == ["battery_low", "tire_pressure_low"]
    assert all(item.manual_id and item.manual_title for item in low)
    assert low[0].severity == "urgent" and low[0].source == "simulator"
    assert low[0].vehicle_revision == 2 and low[0].telemetry_sequence == 4
    try:
        anomaly("unknown_fault")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown fault must not be invented")


def test_weather_assessment_is_observed_only_and_freshness_aware():
    # Deterministic clock: the fixture timestamp is explicitly derived from the
    # same clock, so this test cannot race a real-time provider observation.
    now = datetime(2026, 12, 13, 6, 0, tzinfo=UTC)
    current_result = weather_result("上海", "小雨", 19, "rain", "mock", observed_at=now)
    current = travel_assessment(current_result, now=now, departure=now + timedelta(minutes=5),
                                arrival=now + timedelta(minutes=20))
    assert current.fresh and not current.forecast_known
    assert current.observation_covers_arrival
    assert current.condition == "rain" and "湿滑" in current.impact
    assert "不是预报" in current.impact

    later = travel_assessment(current_result, now=now, departure=now + timedelta(hours=2),
                              arrival=now + timedelta(hours=3))
    assert later.fresh and not later.forecast_known
    assert not later.observation_covers_arrival
    assert "未知" in later.impact and "没有可用预报" not in later.impact

    unknown_result = weather_result("天津", "雾", 12, "unknown", "mock",
                                    observed_at=now)
    unknown = travel_assessment(unknown_result, now=now, departure=now + timedelta(minutes=5),
                                arrival=now + timedelta(minutes=20))
    assert unknown.condition == "unknown" and "人工确认" in unknown.impact
    assert unknown.forecast_known is False

    expired = travel_assessment(current_result, now=now + timedelta(hours=2),
                                departure=now + timedelta(hours=2),
                                arrival=now + timedelta(hours=3))
    assert not expired.fresh and not expired.forecast_known
    assert "已过期" in expired.impact


def test_cross_domain_stop_builder_requires_coordinates():
    place = ListItem(kind="item", id="cinema-show-1", label="模拟影院",
                     source="mock", provider="fixture-cinema",
                     attributes={"longitude": 121.4478, "latitude": 31.2291,
                                 "date": "2026-12-12", "start_time": "10:30",
                                 "arrival_by": "10:10", "duration_min": 118})
    stop = cinema_stop_from_item(place)
    assert stop.place is not None
    assert stop.arrive_by == datetime(2026, 12, 12, 10, 10, tzinfo=timezone(timedelta(hours=8)))
    assert stop.dwell_s == 118 * 60
    assert stop_from_item(place).place.place_id.startswith("cross-domain-")
    assert len(stops_from_items((place,))) == 1

    no_coordinates = ListItem(kind="item", id="x", label="无坐标",
                              source="mock", provider="fixture",
                              attributes={"city": "上海"})
    try:
        stop_from_item(no_coordinates)
    except ValueError:
        pass
    else:
        raise AssertionError("missing coordinates must fail explicitly")


def test_charging_candidates_compare_detour_cost_and_time():
    now = datetime.now(UTC)
    provenance = Provenance(kind="simulated", provider="fixture-energy",
                            observed_at=now, valid_until=now + timedelta(hours=1))
    common = dict(availability="available", provenance=provenance, available_ports=1,
                  power_kw=60.0, tariff_cny_per_kwh=1.0, connector="fast",
                  added_energy_kwh=10.0, charge_s=600, assumptions=("simulated_power",))
    cheap = ChargingCandidate(station_id="station-cheap", detour_m=100,
                              estimated_cost_cny=5, **common)
    expensive = ChargingCandidate(station_id="station-expensive",
                                  detour_m=100, estimated_cost_cny=20, **common)
    close = ChargingCandidate(station_id="station-close", detour_m=50, **common)
    chosen = _best_charge((expensive, cheap), arrival=now, departure=now + timedelta(minutes=20))
    assert chosen is not None and chosen.station_id == "station-cheap"
    assert _best_charge((close, cheap), arrival=now,
                        departure=now + timedelta(minutes=20)).station_id == "station-close"

    place = place_item(item_id="energy-sh-01", label="模拟站", source="mock",
                       provider="fixture-energy", domain="energy", longitude=121.45,
                       latitude=31.23, attributes={"available_chargers": 1,
                                                  "price_cny": 1.2,
                                                  "connector_types": "fast"})
    candidate = charging_candidate_from_place(
        place, added_energy_kwh=10.0, charge_s=600, connector="fast", power_kw=60.0,
        observed_at=now)
    assert candidate.power_kw == 60.0
    assert candidate.usable_at(now, now + timedelta(minutes=10))
