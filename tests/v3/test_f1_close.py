from copy import deepcopy
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from drivemind.contracts_v4 import JourneyPlan
from drivemind.core.ledger import Ledger, Redactor, check_ledger_storage

NOW = datetime(2026, 12, 13, 23, 55, tzinfo=UTC)


def route(key, duration, distance):
    return dict(id=key, label=key, kind="route", source="mock", provider="fixture",
                geometry={"crs": "gcj02", "points": [{"longitude": 120, "latitude": 31},
                                                     {"longitude": 121, "latitude": 32}]},
                duration_s=duration, distance_m=distance)


def proposal():
    station = dict(station_id="station", availability="available",
                   provenance=dict(kind="simulated", observed_at=NOW, valid_until=NOW + timedelta(hours=2)),
                   available_ports=1, power_kw=60, tariff_cny_per_kwh=1.5, connector="gbt",
                   added_energy_kwh=10, charge_s=600, assumptions=["constant_power"])
    position = dict(point=dict(longitude=120, latitude=31, crs="gcj02"), source="simulator", observed_at=NOW)
    first = dict(place_id="station", stop_id="a", required=True, location=position, dwell_s=60,
                 arrive_by=NOW + timedelta(minutes=7), depart_by=NOW + timedelta(minutes=17), charge=station)
    second = dict(place_id="station", stop_id="b", required=True, location=position, dwell_s=0)
    legs = [
        dict(leg_id=id_, from_stop_id=fr, to_stop_id=to, route=route(id_, 360, 15000),
             departure_soc_pct=start, arrival_soc_pct=end, estimated_kwh=10, assumptions=["fixture"])
        for id_, fr, to, start, end in [("l1", None, "a", 70, 60), ("l2", "a", "b", 70, 60),
                                       ("l3", "b", None, 60, 50)]
    ]
    basis = dict(vehicle_revision=0, telemetry_sequence=1, reserve_pct=20)
    return dict(plan_id=uuid4(), session_id=uuid4(), **basis, depart_at=NOW,
                arrive_by=NOW + timedelta(minutes=30), stops=[first, second], required_stops=["a", "b"],
                candidates=[dict(route=route("plan", 1080, 45000), via=deepcopy([first, second]), legs=legs,
                                 remaining_pct=50, estimated_kwh=30, violations=[], unknowns=[], status="verified")],
                energy=dict(**basis, initial_soc_pct=70, capacity_kwh=100, consumption_kwh_per_100km=20,
                            provenance={"kind": "estimated"}), selected_id="plan")


def test_repeated_place_with_unique_instances_and_cross_midnight():
    assert JourneyPlan.model_validate(proposal()).selected_id == "plan"


@pytest.mark.parametrize("deadline,minutes", [("arrive_by", -1), ("arrive_by", 5), ("depart_by", 16)])
def test_stop_deadline_even_when_whole_trip_fits(deadline, minutes):
    value = proposal()
    value["stops"][0][deadline] = value["candidates"][0]["via"][0][deadline] = NOW + timedelta(minutes=minutes)
    with pytest.raises(ValidationError):
        JourneyPlan.model_validate(value)


@pytest.mark.parametrize("failure", ["wrong_order", "duplicate", "wrong_leg_id", "no_legs", "missed_required",
                                    "invented_soc", "stranded_before_charge", "too_short_charge", "expired_charge",
                                    "route_totals", "insufficient_total_time"])
def test_rejects_unproven_selection(failure):
    value = proposal()
    candidate = value["candidates"][0]
    leg = candidate["legs"][0]
    charge = value["stops"][0]["charge"]
    if failure == "wrong_order":
        value["required_stops"] = ["b", "a"]
    elif failure == "duplicate":
        value["required_stops"] = ["a", "a"]
    elif failure == "wrong_leg_id":
        leg["to_stop_id"] = "b"
    elif failure == "no_legs":
        candidate["legs"] = []
    elif failure == "missed_required":
        candidate["via"].pop()
    elif failure == "invented_soc":
        leg["estimated_kwh"] = 12
    elif failure == "stranded_before_charge":
        leg["estimated_kwh"] = 55
        leg["arrival_soc_pct"] = 15
    elif failure == "too_short_charge":
        charge["charge_s"] = 5
    elif failure == "expired_charge":
        charge["provenance"]["valid_until"] = NOW + timedelta(minutes=10)
    elif failure == "route_totals":
        candidate["route"]["distance_m"] += 1
    elif failure == "insufficient_total_time":
        value["arrive_by"] -= timedelta(minutes=2)
    candidate["via"][0] = value["stops"][0]
    with pytest.raises(ValidationError):
        JourneyPlan.model_validate(value)


@pytest.mark.parametrize("missing", ["tariff_cny_per_kwh", "available_ports", "power_kw", "connector"])
def test_unknown_charger_can_be_listed_but_cannot_be_selected(missing):
    value = proposal()
    value["stops"][0]["charge"][missing] = None
    candidate = value["candidates"][0]
    candidate["via"][0] = value["stops"][0]
    with pytest.raises(ValidationError, match="unverified"):
        JourneyPlan.model_validate(value)
    candidate["status"] = "conditional"
    candidate["unknown_details"] = [dict(code="missing_provider_data", field=missing, stop_id="a")]
    value["selected_id"] = None
    assert not JourneyPlan.model_validate(value).candidates[0].feasible


def test_optional_and_reorderable_contract():
    value = proposal()
    value["required_stops"].reverse()
    value["stop_order"] = "flexible"
    assert JourneyPlan.model_validate(value).selected_id == "plan"
    optional = dict(value["stops"][1], stop_id="c", required=False)
    value["stops"].append(optional)
    assert JourneyPlan.model_validate(value).selected_id == "plan"


def test_utf8_journal_and_permission_preflight(tmp_path):
    path = tmp_path / "驾驶舱" / "账本.jsonl"
    check_ledger_storage(path)
    assert not path.exists()
    journal = Ledger(path, Redactor(()))
    process = "c4260ca7-ec26-41c5-8edd-13812345678c"
    journal.append({"message": "剩余电量与路线，手机号 13812345678", "process_id": process}, durable=True)
    old = path.read_bytes()
    text = old.decode("utf-8")
    assert "剩余电量与路线" in text
    assert process in text and "手机号 13812345678" not in text
    check_ledger_storage(path)
    assert path.read_bytes() == old
    with pytest.raises(RuntimeError, match="DRIVEMIND_LEDGER"):
        check_ledger_storage(path / "blocked.jsonl")


def test_published_energy_cannot_override_authoritative_soc(tmp_path):
    import asyncio
    from uuid import UUID

    from drivemind.contracts_v4 import ScenarioEvent
    from drivemind.core.scenarios import ScenarioError

    from test_f1_final import setup

    client, runtime, sid = setup(tmp_path)
    runtime.scenarios.clock = lambda: NOW
    event = ScenarioEvent.model_validate({
        "kind": "telemetry", "event_id": uuid4(), "session_id": sid,
        "sequence": 1, "vehicle_revision": 0,
        "telemetry": {"source": "simulator", "observed_at": NOW, "soc_pct": 65,
                      "capacity_kwh": 100, "consumption_kwh_per_100km": 20},
    })
    client.post("/api/v4/events", json=event.model_dump(mode="json")).raise_for_status()
    plan = JourneyPlan.model_validate(proposal() | {"session_id": sid})
    with pytest.raises(ScenarioError, match="energy_basis_mismatch"):
        asyncio.run(runtime.scenarios.set_journey(plan))
    assert runtime.sessions[UUID(sid)].journey is None
