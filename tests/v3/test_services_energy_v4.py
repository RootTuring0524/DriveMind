"""Offline tests for energy provenance and unknown charging candidates."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from drivemind.contracts import Domain, Location, PlaceItem, Provenance
from drivemind.services.energy import _mock_charging, charging_candidate_from_place, EnergyQuery


def place(source: str = "mock", **attributes):
    attrs = {"domain": "energy", "available_chargers": 2, "price_cny": 1.2,
             "connector_types": "fast", **attributes}
    return PlaceItem(kind="poi", id="station-1", label="测试充电站", source=source,
                     provider="fixture-energy" if source == "mock" else "amap",
                     location=Location(longitude=121.0, latitude=31.0, crs="gcj02"),
                     attributes=attrs)


def test_mock_candidate_is_labelled_simulated_and_does_not_invent_power():
    item = place()
    candidate = charging_candidate_from_place(item, added_energy_kwh=10.0, charge_s=1200,
                                              connector="fast")
    assert candidate.availability == "available"
    assert candidate.available_ports == 2
    assert candidate.power_kw is None
    assert candidate.assumptions
    assert candidate.provenance.kind == "simulated"
    assert candidate.provenance.observed_at is not None
    assert candidate.usable_at(datetime.now(UTC), datetime.now(UTC)) is False


def test_real_candidate_keeps_unknown_charging_fields_without_fake_tariff():
    item = place(source="real", price_cny=25.0, available_chargers=99)
    candidate = charging_candidate_from_place(item, added_energy_kwh=10.0, charge_s=1200)
    assert candidate.availability == "unknown"
    assert candidate.available_ports is None
    assert candidate.power_kw is None
    assert candidate.tariff_cny_per_kwh is None
    assert candidate.connector is None
    assert candidate.provenance.kind == "real"
    assert "tariff_cny_per_kwh" in candidate.provenance.unknowns
    assert candidate.estimated_cost_cny is None


def test_mock_energy_result_has_provenance_but_unknown_real_fields_are_not_fabricated():
    result = _mock_charging(EnergyQuery(city="上海", limit=5), None)
    assert result.source == "mock" and result.data is not None
    assert result.data.items
    for item in result.data.items:
        assert item.provenance is not None
        assert item.provenance.kind == "simulated"
