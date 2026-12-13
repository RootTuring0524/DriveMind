"""F4 integration tests: product cabin turns, DriveJourney adapter and facts."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest

from drivemind.api import create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Location, PlaceItem, Provenance, Step
from drivemind.contracts_v4 import (
    JourneyEdit,
    Position,
    ScenarioEvent,
    ScenarioSteps,
    VehicleTelemetry,
)
from drivemind.core.scenarios import ScenarioError
from drivemind.services.business_facts import (
    energy_fact,
    navigation_fact,
    parking_fact,
    publish_energy_fact,
    publish_navigation_fact,
    publish_parking_fact,
    trip_advisory,
    weather_advisory,
)
from drivemind.services.journey_adapter import (
    JourneyIntent,
    PlaceResolution,
    parse_user_intent,
    plan_edit,
    plan_intent,
)


def _telemetry(now: datetime, *, motion: str = "parked", soc: float = 80.0,
               position: tuple[float, float] | None = (121.47, 31.23)) -> VehicleTelemetry:
    return VehicleTelemetry(
        observed_at=now, source="simulator",
        provenance=Provenance(kind="simulated", provider="f4-test",
                              observed_at=now, valid_until=now + timedelta(minutes=5)),
        soc_pct=soc, capacity_kwh=80.0, consumption_kwh_per_100km=15.0,
        motion=motion, speed_kmh=0 if motion == "parked" else 40,
        position=None if position is None else Position(
            point=Location(longitude=position[0], latitude=position[1], crs="gcj02"),
            source="simulator", observed_at=now),
    )


def _event(sid: UUID, now: datetime, telemetry: VehicleTelemetry, sequence: int = 1,
           vehicle_revision: int = 0) -> ScenarioEvent:
    return ScenarioEvent(event_id=uuid4(), session_id=sid, kind="telemetry",
                         vehicle_revision=vehicle_revision, sequence=sequence, telemetry=telemetry)


async def _open(tmp_path: Path, *, soc: float = 80.0, motion: str = "parked",
                position: tuple[float, float] | None = (121.47, 31.23),
                telemetry: VehicleTelemetry | None = None, with_event: bool = True):
    tmp_path.mkdir(parents=True, exist_ok=True)
    runtime = create_runtime(Settings(ledger_path=tmp_path / "turns.jsonl", catalog="all10"))
    hub = runtime.scenarios
    now = datetime.now(UTC)
    hub.clock = lambda: now
    access = hub.open()
    sid = access.snapshot.session_id
    if with_event:
        await hub.dispatch(sid, access.token, _event(
            sid, now, telemetry or _telemetry(now, motion=motion, soc=soc, position=position)))
    return runtime, hub, sid, access.token, now


async def _turn(conn: httpx.AsyncClient, sid, headers, query: str, *, speaker: str = "driver",
                request_id: UUID | None = None):
    return await conn.post(
        "/api/v3/turn", headers=headers | {"X-Request-ID": str(request_id or uuid4())},
        json={"session_id": str(sid), "speaker": speaker, "query": query})


def test_product_cabin_fast_path_and_field_permissions(tmp_path):
    async def actual():
        runtime = create_runtime(Settings(ledger_path=tmp_path / "turns.jsonl", catalog="all10"))
        hub = runtime.scenarios
        now = datetime.now(UTC)
        hub.clock = lambda: now
        access = hub.open()
        sid = access.snapshot.session_id
        headers = {"X-Scenario-Token": access.token}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(runtime)),
                                     base_url="http://127.0.0.1") as conn:
            first = await _turn(conn, sid, headers, "副驾温度调到24度")
            assert first.json()["path"] == "fast" and first.json()["status"] == "success"
            assert first.json()["vehicle"]["cabin"]["passenger_temperature_c"] == 24
            assert len(first.json()["operations"]) == 1

            passenger = await _turn(conn, sid, headers, "副驾座椅加热调到二档", speaker="passenger")
            assert passenger.json()["status"] == "success"
            assert passenger.json()["vehicle"]["cabin"]["passenger_heat_level"] == 2

            denied = await _turn(conn, sid, headers, "主驾和副驾座椅加热调到二档", speaker="passenger")
            assert denied.json()["outcomes"][0]["code"] == "permission_denied"
            assert denied.json()["vehicle"]["cabin"]["driver_heat_level"] is None

            invalid = await _turn(conn, sid, headers, "副驾温度调到40度")
            assert invalid.json()["status"] == "clarify"
            assert invalid.json()["outcomes"] == []
            assert invalid.json()["vehicle"]["cabin"]["passenger_temperature_c"] == 24

            for query, field, expected in (
                ("打开空调", "climate_on", True),
                ("风量调到60%", "fan_pct", 60),
                ("切换到内循环", "circulation", "recirculate"),
                ("主驾座椅加热调到2档", "driver_heat_level", 2),
                ("氛围灯调到55%", "ambient_light_pct", 55),
                ("氛围灯调成蓝色", "ambient_color", "#0000FF"),
            ):
                response = await _turn(conn, sid, headers, query)
                assert response.json()["status"] == "success", (query, response.text)
                assert response.json()["vehicle"]["cabin"][field] == expected

            denied_fan = await _turn(conn, sid, headers, "风量调到80%", speaker="passenger")
            assert denied_fan.json()["outcomes"][0]["code"] == "permission_denied"

            request_id = uuid4()
            duplicate = await _turn(conn, sid, headers, "副驾温度调到23度", request_id=request_id)
            again = await _turn(conn, sid, headers, "副驾温度调到23度", request_id=request_id)
            assert duplicate.json()["turn_id"] == again.json()["turn_id"]
            assert len(duplicate.json()["operations"]) == 1 and len(again.json()["operations"]) == 1

            # Driving window request must be rejected before handler execution.
            event = _event(sid, now, _telemetry(now, motion="driving"),
                           vehicle_revision=hub.runtime.sessions[sid].vehicle.revision)
            await hub.dispatch(sid, access.token, event)
            driving = await _turn(conn, sid, headers, "主驾车窗开到30%")
            assert driving.json()["outcomes"][0]["code"] == "parked_state_required"
            assert driving.json()["vehicle"]["cabin"]["driver_window_pct"] is None

            # Parked window request succeeds after a fresh telemetry basis.
            parked = _event(sid, now, _telemetry(now, motion="parked"), sequence=2,
                            vehicle_revision=hub.runtime.sessions[sid].vehicle.revision)
            await hub.dispatch(sid, access.token, parked)
            window = await _turn(conn, sid, headers, "主驾车窗开到30%")
            assert window.json()["status"] == "success"
            assert window.json()["vehicle"]["cabin"]["driver_window_pct"] == 30

            assert runtime.registry.get("cabin_status").scenario_read is True
            assert runtime.registry.get("window_control_set").write_access.parked_only is True
            assert runtime.registry.get("cabin_climate_set").write_access.parked_only is False
            assert all(runtime.registry.get(name).write_access.policy.scenario == "deny"
                       for name in ("cabin_climate_set", "seat_comfort_set",
                                    "window_control_set", "ambient_light_set"))
            try:
                hub.validate_action(ScenarioSteps(kind="steps", steps=(
                    Step(id="x", tool="cabin_climate_set", arguments={"fan_pct": 50}),)))
            except ScenarioError as exc:
                assert str(exc) == "scenario_tool_denied"
            else:
                raise AssertionError("proactive cabin writes must be denied")
    asyncio.run(actual())


async def _setup_journey(tmp_path: Path, *, soc: float = 80.0, position=(121.47, 31.23)):
    runtime, hub, sid, token, now = await _open(
        tmp_path, soc=soc, position=position, motion="parked")
    intent = JourneyIntent(
        session_id=sid, origin_query=None, destination_query="云杉公园",
        depart_at=now + timedelta(minutes=1), arrive_by=now + timedelta(hours=2),
        city="上海")
    return runtime, hub, sid, token, now, intent


def test_journey_intent_parser_is_bounded_and_keeps_deadline_explicit():
    now = datetime.now(UTC)
    intent = parse_user_intent("导航到云杉公园", session_id=uuid4(), depart_at=now,
                               arrive_by=now + timedelta(hours=1), city="上海")
    assert intent is not None and intent.destination_query == "云杉公园"
    assert parse_user_intent("明天去云杉公园", session_id=uuid4(), depart_at=now,
                             arrive_by=now + timedelta(hours=1)) is None
    assert parse_user_intent("如果去云杉公园", session_id=uuid4(), depart_at=now,
                             arrive_by=now + timedelta(hours=1)) is None
    assert parse_user_intent("云杉公园怎么走？", session_id=uuid4(), depart_at=now,
                             arrive_by=now + timedelta(hours=1)) is None


def test_journey_adapter_plans_and_edits_stable_plan_id(tmp_path):
    async def run():
        runtime, hub, sid, token, now, intent = await _setup_journey(tmp_path)
        result = await plan_intent(hub, intent)
        assert result.status == "planned" and result.plan is not None
        assert hub.runtime.sessions[sid].journey.plan_id == result.plan.plan_id
        old = hub.runtime.sessions[sid].journey
        assert old is not None and old.selected_id is not None
        destination = Location(longitude=121.481, latitude=31.236, crs="gcj02")
        edit = JourneyEdit(session_id=sid, plan_id=old.plan_id, request_id=uuid4(),
                           expected_cursor=hub.runtime.sessions[sid].cursor,
                           destination=destination)
        updated = await plan_edit(hub, edit)
        assert updated.status == "planned" and updated.plan is not None
        assert updated.plan.plan_id == old.plan_id
        assert hub.runtime.sessions[sid].journey.plan_id == old.plan_id
        assert hub.runtime.sessions[sid].journey_edit is None
        # The new destination is reflected in the selected route's last point.
        selected = next(c for c in updated.plan.candidates if c.route.id == updated.plan.selected_id)
        last = selected.route.geometry.points[-1]
        assert abs(last.longitude - destination.longitude) < .001
        assert abs(last.latitude - destination.latitude) < .001

        # A stale cursor cannot be used to publish another edit.
        stale = JourneyEdit(session_id=sid, plan_id=old.plan_id, request_id=uuid4(),
                            expected_cursor=0, destination=destination)
        blocked = await plan_edit(hub, stale)
        assert blocked.status == "conflict"
    asyncio.run(run())


def test_journey_adapter_honours_ambiguity_and_unknown_route(tmp_path):
    async def run():
        runtime, hub, sid, token, now, intent = await _setup_journey(tmp_path)
        ambiguous = await plan_intent(hub, intent, resolver=_Ambiguous())
        assert ambiguous.status == "needs_clarification" and ambiguous.candidates

        class NoRoute:
            async def route(self, origin, destination):
                return None

        missing = await plan_intent(hub, intent, route_source=NoRoute())
        assert missing.status == "unknown" and missing.plan is None

        no_position_runtime, no_position_hub, no_position_sid, _, _ = await _open(
            tmp_path / "nopos", position=None, with_event=True)
        no_position = await plan_intent(no_position_hub, JourneyIntent(
            session_id=no_position_sid, origin_query=None, destination_query="云杉公园",
            depart_at=now + timedelta(minutes=1), arrive_by=now + timedelta(hours=2), city="上海"))
        assert no_position.status == "unknown"
    asyncio.run(run())


def _ambiguous_resolver_impl() -> PlaceResolution:
    from drivemind.services.common import place_item
    item = place_item(item_id="ambiguous", label="候选地点", source="mock",
                      provider="fixture", domain="navigation", longitude=121.48,
                      latitude=31.23, attributes={"city": "上海"})
    return PlaceResolution(query="云杉公园", role="目的地", candidates=(item, item))


class _Ambiguous:
    async def resolve(self, query, city, role):
        return _ambiguous_resolver_impl()


def test_facts_publish_with_current_basis_and_trigger_task(tmp_path):
    async def run():
        runtime, hub, sid, token, now, intent = await _setup_journey(tmp_path, soc=10.0)
        plan_result = await plan_intent(hub, intent)
        assert plan_result.plan is not None
        session = hub.runtime.sessions[sid]

        # A business rule can consume the energy fact; the fact itself never
        # grants a vehicle write.
        rule = hub.preview(sid, token, "当需要补能时提醒我寻找可用补能站", "driver")
        await hub.dispatch(sid, token, rule)
        fact = await publish_energy_fact(hub, sid)
        assert fact is not None and fact.state == "charge_required"
        assert session.business_facts["energy"].fact_id == fact.fact_id
        await hub.tick(sid)
        assert hub.books[sid].notifications

        weather = weather_advisory(hub, sid, city="上海", condition="小雨", impact="建议减速")
        assert weather is not None and weather.vehicle_revision == session.vehicle.revision
        trip = trip_advisory(hub, sid, message="预计延误10分钟")
        assert trip is not None and trip.journey_id == plan_result.plan.plan_id
    asyncio.run(run())


def test_navigation_and_parking_facts_need_current_journey_and_evidence(tmp_path):
    async def run():
        runtime, hub, sid, token, now, intent = await _setup_journey(tmp_path, soc=80.0)
        plan_result = await plan_intent(hub, intent)
        assert plan_result.plan is not None and plan_result.plan.selected_id is not None
        session = hub.runtime.sessions[sid]
        navigation = navigation_fact(hub, sid)
        assert navigation is not None and navigation.kind == "navigation"
        assert navigation.journey_id == plan_result.plan.plan_id
        assert navigation.state in {"active", "near_destination", "arrived"}
        published = await publish_navigation_fact(hub, sid)
        assert published is not None

        parking_prov = Provenance(kind="simulated", provider="fixture-parking",
                                  observed_at=now, valid_until=now + timedelta(minutes=5))
        parking_item = PlaceItem(kind="poi", id="lot-1", label="模拟停车场",
                                 source="mock", provider="fixture-parking",
                                 location=Location(longitude=121.48, latitude=31.23, crs="gcj02"),
                                 attributes={"available_spaces": 4}, provenance=parking_prov)
        parking = await publish_parking_fact(hub, sid, parking_item)
        assert parking is not None and parking.state == "available"
        unavailable_item = parking_item.model_copy(update={
            "attributes": {"available_spaces": 0}, "id": "lot-2"})
        unavailable = await publish_parking_fact(hub, sid, unavailable_item)
        assert unavailable is not None and unavailable.state == "unavailable"
        unknown_item = parking_item.model_copy(update={"attributes": {}, "id": "lot-3"})
        assert parking_fact(hub, sid, unknown_item) is None
    asyncio.run(run())
