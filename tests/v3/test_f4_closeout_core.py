"""F4 closeout product-entry tests for core confirmation, journey and simulation."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from drivemind.api import create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Plan, Step, TurnRequest
from drivemind.contracts_v4 import (
    JourneyCancelRequest, JourneyEdit, JourneyReplanRequest, SimulationDriveRequest,
)
from drivemind.core.scenarios import ScenarioError
from drivemind.services import journey_adapter
from drivemind.services.journey_adapter import (
    FixturePlaceResolver, JourneyIntent, MockRouteSource, plan_edit, plan_intent,
)


class QueuePlanner:
    provider = model = "offline-f4-closeout"

    def __init__(self):
        self.next: Plan | None = None

    async def plan(self, messages, attempt):
        assert self.next is not None
        return self.next


async def _client(tmp_path: Path):
    runtime = create_runtime(
        Settings(ledger_path=tmp_path / "ledger.jsonl", catalog="all10"),
        planner=QueuePlanner())
    return runtime, httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(runtime)), base_url="http://127.0.0.1")


async def _session(conn):
    response = await conn.post("/api/v4/cockpit/sessions")
    access = response.json()
    return access["snapshot"]["session_id"], {"X-Scenario-Token": access["token"]}, access


async def _turn(conn, sid, headers, query, request_id=None):
    return await conn.post("/api/v3/turn", headers=headers | {
        "X-Request-ID": str(request_id or uuid4())},
        json={"session_id": sid, "query": query})


async def _decide(conn, headers, confirmation):
    return await conn.post("/api/v4/confirmations/decision", headers=headers, json={
        "session_id": confirmation["session_id"],
        "confirmation_id": confirmation["confirmation_id"],
        "request_id": str(uuid4()), "decision": "confirm"})


def test_confirmation_revalidates_vehicle_revision_and_rejects_replay(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            runtime.planner.next = Plan(steps=(Step(id="s1", tool="cabin_climate_set",
                                                    arguments={"passenger_temperature_c": 24}),))
            pending = (await _turn(client, sid, headers,
                                   "请把副驾温度设定为24摄氏度，然后查上海天气")).json()
            confirmation = pending["confirmation"]
            changed = await _turn(client, sid, headers, "副驾温度调到25度")
            assert changed.json()["status"] == "success"
            decision = await _decide(client, headers, confirmation)
            assert decision.status_code == 200
            assert decision.json()["status"] == "stale"
            assert decision.json()["vehicle"]["cabin"]["passenger_temperature_c"] == 25
            replay = await client.post("/api/v4/confirmations/decision", headers=headers, json={
                "session_id": sid, "confirmation_id": confirmation["confirmation_id"],
                "request_id": str(uuid4()), "decision": "confirm"})
            assert replay.status_code == 404
    asyncio.run(run())


def test_seeded_cockpit_enroll_and_restore_keep_empty_live_state(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, access = await _session(client)
            assert access["snapshot"]["telemetry"]["telemetry"]["source"] == "simulator"
            enrolled = await client.post("/api/v4/profiles/enroll", headers=headers, json={
                "session_id": sid, "speaker": "driver"})
            assert enrolled.status_code == 200, enrolled.text
            assert enrolled.json()["recovery_key"]
            # The seed is not archived as a private observation.
            archived = await client.get(f"/api/v4/profiles/{sid}/history", headers=headers)
            assert archived.status_code == 200
            assert archived.json()["current_observations"] is False
            assert archived.json()["archive"]["observations"] == []
            # A real turn makes the session no longer fresh for a second enrollment.
            assert (await _turn(client, sid, headers, "副驾温度调到24度")).json()["status"] == "success"
            again = await client.post("/api/v4/profiles/enroll", headers=headers, json={
                "session_id": sid, "speaker": "driver"})
            assert again.status_code == 409, again.text
    asyncio.run(run())


def test_seed_replacement_and_ordered_event_guards(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            now = datetime.now(UTC)
            def event(sequence, observed_at):
                return {"kind": "telemetry", "event_id": str(uuid4()), "session_id": sid,
                        "vehicle_revision": 0, "sequence": sequence,
                        "telemetry": {"observed_at": observed_at.isoformat(),
                                      "source": "simulator", "motion": "parked", "speed_kmh": 0}}
            # First client observation replaces the server seed at sequence 1.
            assert (await client.post("/api/v4/events", headers=headers,
                                      json=event(1, now))).status_code == 200
            assert (await client.post("/api/v4/events", headers=headers,
                                      json=event(1, now))).status_code == 409
            assert (await client.post("/api/v4/events", headers=headers,
                                      json=event(2, now - timedelta(seconds=1)))).status_code == 409
    asyncio.run(run())


def test_ui_cabin_phrases_are_product_executable(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            for query, field, expected in (
                ("切换内循环", "circulation", "recirculate"),
                ("切换外循环", "circulation", "fresh"),
                ("循环设为自动", "circulation", "auto"),
                ("氛围灯颜色调为橙色", "ambient_color", "#FF8C42"),
                ("氛围灯颜色调为青绿色", "ambient_color", "#35D0A5"),
                ("氛围灯颜色调为蓝色", "ambient_color", "#4C9EFF"),
                ("主驾车窗调到30%", "driver_window_pct", 30),
            ):
                response = await _turn(client, sid, headers, query)
                assert response.json()["status"] == "success", (query, response.text)
                assert response.json()["vehicle"]["cabin"][field] == expected
    asyncio.run(run())


def test_slow_cabin_confirmation_and_multi_field(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, access = await _session(client)
            planner = runtime.planner
            planner.next = Plan(steps=(Step(id="s1", tool="cabin_climate_set",
                                            arguments={"passenger_temperature_c": 24}),))
            first = await _turn(client, sid, headers,
                                "请把副驾温度设定为24摄氏度，然后查上海天气")
            body = first.json()
            assert body["status"] == "clarify" and body["confirmation"]
            assert body["confirmation"]["target"] == "cabin_control"
            assert body["confirmation"]["final_value"] == "cabin.passenger_temperature_c=24"
            receipt = (await _decide(client, headers, body["confirmation"])).json()
            assert receipt["status"] == "completed"
            assert receipt["vehicle"]["cabin"]["passenger_temperature_c"] == 24

            planner.next = Plan(steps=(Step(id="s1", tool="cabin_climate_set", arguments={
                "passenger_temperature_c": 23, "fan_pct": 60}),))
            multi = await _turn(client, sid, headers,
                                "请把副驾温度设定为23摄氏度，风量设定为60%，然后查天气")
            multi_body = multi.json()
            assert multi_body["status"] == "clarify" and multi_body["confirmation"]
            receipt = (await _decide(client, headers, multi_body["confirmation"])).json()
            assert receipt["status"] == "completed"
            assert receipt["vehicle"]["cabin"]["passenger_temperature_c"] == 23
            assert receipt["vehicle"]["cabin"]["fan_pct"] == 60
            assert len(receipt["operations"]) == 1
    asyncio.run(run())


def test_relative_uses_latest_state_and_missing_state_is_unknown(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            runtime.planner.next = Plan(steps=(Step(id="s1", tool="cabin_climate_set",
                                                    arguments={"passenger_temperature_delta_c": 2}),))
            slow_unknown = await _turn(client, sid, headers,
                                       "请把副驾温度调高2度，然后查上海天气")
            assert slow_unknown.json()["status"] == "failed"
            assert slow_unknown.json()["outcomes"][0]["code"] == "unknown_state"
            assert slow_unknown.json()["vehicle"].get("cabin") is None

            unknown = await _turn(client, sid, headers, "副驾温度调高2度")
            assert unknown.json()["outcomes"][0]["code"] == "unknown_state"

            absolute = await _turn(client, sid, headers, "副驾温度调到24度")
            assert absolute.json()["status"] == "success"
            runtime.planner.next = Plan(steps=(Step(id="s1", tool="cabin_climate_set",
                                                    arguments={"passenger_temperature_delta_c": 2}),))
            slow = await _turn(client, sid, headers,
                               "请把副驾温度调高2度，然后查上海天气")
            body = slow.json()
            assert body["confirmation"]["final_value"] == "cabin.passenger_temperature_c=26"
            receipt = (await _decide(client, headers, body["confirmation"])).json()
            assert receipt["vehicle"]["cabin"]["passenger_temperature_c"] == 26
    asyncio.run(run())


def test_window_requires_fresh_parked_telemetry_and_simulation_drives(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, access = await _session(client)
            assert access["snapshot"]["telemetry"]["telemetry"]["motion"] == "parked"
            allowed = await _turn(client, sid, headers, "主驾车窗开到30%")
            assert allowed.json()["status"] == "success"
            assert allowed.json()["vehicle"]["cabin"]["driver_window_pct"] == 30

            driving = await client.post("/api/v4/simulation/drive", headers=headers, json={
                "session_id": sid, "distance_km": 5, "duration_s": 600})
            assert driving.status_code == 200
            assert driving.json()["snapshot"]["telemetry"]["telemetry"]["motion"] == "driving"
            rejected = await _turn(client, sid, headers, "主驾车窗开到20%")
            assert rejected.json()["outcomes"][0]["code"] == "parked_state_required"

            parked = await client.post("/api/v4/simulation/drive", headers=headers, json={
                "session_id": sid, "park": True})
            assert parked.status_code == 200
            assert parked.json()["snapshot"]["telemetry"]["telemetry"]["motion"] == "parked"
            allowed_again = await _turn(client, sid, headers, "主驾车窗开到20%")
            assert allowed_again.json()["status"] == "success"
            assert allowed_again.json()["vehicle"]["cabin"]["driver_window_pct"] == 20
    asyncio.run(run())


def test_journey_plan_with_stops_does_not_500_and_stays_honest(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            now = datetime.now(UTC)
            response = await client.post("/api/v4/journeys/plan", headers=headers, json={
                "session_id": sid, "destination_query": "云杉公园", "city": "上海",
                "depart_at": (now + timedelta(minutes=2)).isoformat(),
                "arrive_by": (now + timedelta(hours=2)).isoformat(),
                "stops": [{"query": "星港购物中心", "dwell_s": 600, "required": True}],
                "reserve_pct": 15.0})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["journey"] is not None
            assert body["journey"]["selected_id"] is None
            assert body["status"] in {"unknown", "planned", "infeasible"}
            assert any(item["code"] in {"route_evidence_expired_at_departure",
                                        "energy_inputs_unavailable",
                                        "charging_unverified"}
                       for item in body["journey"]["candidates"][0]["unknown_details"])
            assert len(body["journey"]["stops"]) == 1
            assert body["journey"]["stops"][0]["stop_id"]
    asyncio.run(run())


def test_parking_search_publishes_parking_fact_on_product_path(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            runtime.planner.next = Plan(steps=(Step(
                id="parking", tool="parking_search",
                arguments={"city": "上海", "limit": 3}),))
            response = await _turn(client, sid, headers, "上海有什么停车场")
            assert response.status_code == 200
            session = next(s for key, s in runtime.sessions.items() if str(key) == sid)
            fact = session.business_facts.get("parking")
            assert fact is not None
            assert fact.kind == "parking"
            assert fact.provenance is not None
            assert fact.provenance.kind == "simulated"
    asyncio.run(run())


def test_stop_instance_ids_are_independent_of_place_identity(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            now = datetime.now(UTC)
            payload = {
                "session_id": sid, "destination_query": "云杉公园", "city": "上海",
                "depart_at": (now + timedelta(minutes=2)).isoformat(),
                "arrive_by": (now + timedelta(hours=2)).isoformat(),
                "stops": [
                    {"stop_id": "visit-a", "query": "星港购物中心", "dwell_s": 600,
                     "required": True, "arrive_by": (now + timedelta(minutes=45)).isoformat()},
                    {"stop_id": "visit-b", "query": "星港购物中心", "dwell_s": 300,
                     "required": True, "arrive_by": (now + timedelta(minutes=75)).isoformat()},
                ],
                "reserve_pct": 15.0}
            response = await client.post("/api/v4/journeys/plan", headers=headers, json=payload)
            assert response.status_code == 200, response.text
            journey = response.json()["journey"]
            stops = journey["stops"]
            assert [item["stop_id"] for item in stops] == ["visit-a", "visit-b"]
            assert len({item["place_id"] for item in stops}) == 1
            assert stops[0]["arrive_by"] != stops[1]["arrive_by"]
            duplicate = await client.post("/api/v4/journeys/plan", headers=headers, json={
                **payload, "stops": [payload["stops"][0], payload["stops"][0]]})
            assert duplicate.status_code == 422, duplicate.text
    asyncio.run(run())


def test_journey_edit_preserves_stop_instances(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            now = datetime.now(UTC)
            planned = (await client.post("/api/v4/journeys/plan", headers=headers, json={
                "session_id": sid, "destination_query": "云杉公园", "city": "上海",
                "depart_at": (now + timedelta(minutes=2)).isoformat(),
                "arrive_by": (now + timedelta(hours=2)).isoformat(),
                "stops": [{"stop_id": "stop-keep", "query": "星港购物中心",
                           "dwell_s": 300, "required": True}]})).json()
            plan = planned["journey"]
            update = (await client.get(f"/api/v4/cockpit/sessions/{sid}/updates",
                                       headers=headers)).json()
            changed = await client.post("/api/v4/journeys/change", headers=headers, json={
                "session_id": sid, "plan_id": plan["plan_id"], "request_id": str(uuid4()),
                "expected_cursor": update["cursor"],
                "arrive_by": (now + timedelta(hours=3)).isoformat()})
            assert changed.status_code == 200, changed.text
            body = changed.json()
            assert body["journey"]["plan_id"] == plan["plan_id"]
            assert [item["stop_id"] for item in body["journey"]["stops"]] == ["stop-keep"]
    asyncio.run(run())


def test_stale_seed_is_not_revived_by_cabin_write(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            stale_now = datetime.now(UTC) + timedelta(hours=2)
            runtime.scenarios.clock = lambda: stale_now
            changed = await _turn(client, sid, headers, "副驾温度调到24度")
            assert changed.json()["status"] == "success"
            hub = runtime.scenarios
            session = next(s for key, s in runtime.sessions.items() if str(key) == sid)
            book = hub.books[next(key for key in hub.books if str(key) == sid)]
            # The expired seed must not be stamped with the new revision.
            assert book.latest.vehicle_revision == 0
            assert session.vehicle.revision == 1
            window = await _turn(client, sid, headers, "主驾车窗开到20%")
            assert window.json()["outcomes"][0]["code"] == "parked_state_required"
    asyncio.run(run())


def test_simulation_drive_requests_are_serialized(tmp_path):
    async def run():
        runtime = create_runtime(Settings(ledger_path=tmp_path / "serial.jsonl", catalog="all10"))
        hub = runtime.scenarios
        access = hub.open_cockpit()
        sid = access.snapshot.session_id
        results = await asyncio.gather(
            hub.simulate_drive(SimulationDriveRequest(
                session_id=sid, distance_km=5, duration_s=600), access.token),
            hub.simulate_drive(SimulationDriveRequest(
                session_id=sid, distance_km=5, duration_s=600), access.token),
            return_exceptions=True)
        assert sum(isinstance(item, Exception) for item in results) <= 1
        latest = hub.books[next(key for key in hub.books if str(key) == str(sid))].latest
        assert latest is not None and latest.sequence == 3
        assert hub.books[next(key for key in hub.books if str(key) == str(sid))].latest.telemetry.source == "simulator"
    asyncio.run(run())


def test_normal_assistant_journey_entry_and_navigation_separation(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            turn = await _turn(client, sid, headers, "规划去云杉公园的行程")
            body = turn.json()
            assert body["status"] == "success", body
            runtime_session = next(s for key, s in runtime.sessions.items() if str(key) == sid)
            assert runtime_session.journey is not None
            assert runtime_session.journey.lifecycle_epoch == 0
            request_id = uuid4()
            first = await _turn(client, sid, headers, "规划去云杉公园的行程", request_id=request_id)
            again = await _turn(client, sid, headers, "规划去云杉公园的行程", request_id=request_id)
            assert first.json()["turn_id"] == again.json()["turn_id"]

            # A plain navigation request must remain ordinary navigation and must
            # not create or replace a comprehensive journey plan.
            runtime.planner.next = Plan(steps=())
            before_plan = runtime_session.journey.plan_id
            navigation = await _turn(client, sid, headers, "导航到云杉公园")
            assert navigation.status_code == 200
            assert runtime_session.journey.plan_id == before_plan
            assert navigation.json()["status"] in {"success", "clarify", "failed"}
    asyncio.run(run())


def test_journey_plan_and_edit_api_publish_stable_plan(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            now = datetime.now(UTC)
            planned = await client.post("/api/v4/journeys/plan", headers=headers, json={
                "session_id": sid, "destination_query": "云杉公园", "city": "上海",
                "depart_at": (now + timedelta(minutes=2)).isoformat(),
                "arrive_by": (now + timedelta(hours=2)).isoformat()})
            assert planned.status_code == 200, planned.text
            result = planned.json()
            assert result["status"] == "planned" and result["journey"]
            plan_id = result["journey"]["plan_id"]
            update = (await client.get(f"/api/v4/cockpit/sessions/{sid}/updates",
                                       headers=headers)).json()
            cursor = update["cursor"]
            changed = await client.post("/api/v4/journeys/change", headers=headers, json={
                "session_id": sid, "plan_id": plan_id, "request_id": str(uuid4()),
                "expected_cursor": cursor,
                "destination": {"longitude": 121.481, "latitude": 31.236, "crs": "gcj02"}})
            assert changed.status_code == 200, changed.text
            snapshot = changed.json()
            assert snapshot["journey"]["plan_id"] == plan_id
            assert snapshot.get("journey_edit") is None
            assert snapshot["journey_stale"] is False
    asyncio.run(run())


class BlockingRouteSource:
    """Deterministic route source whose async fetch can be held open."""

    def __init__(self):
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self._delegate = MockRouteSource()

    async def route(self, origin, destination):
        self.started.set()
        await self.release.wait()
        return await self._delegate.route(origin, destination)


async def _plan_once(client, sid, headers):
    now = datetime.now(UTC)
    response = await client.post("/api/v4/journeys/plan", headers=headers, json={
        "session_id": sid, "destination_query": "云杉公园", "city": "上海",
        "depart_at": (now + timedelta(minutes=2)).isoformat(),
        "arrive_by": (now + timedelta(hours=2)).isoformat()})
    assert response.status_code == 200, response.text
    assert response.json()["journey"] is not None
    return response.json()["journey"], now


def test_cancel_during_async_plan_does_not_publish_pre_cancel_plan(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            old, now = await _plan_once(client, sid, headers)
            session = next(s for key, s in runtime.sessions.items() if str(key) == sid)
            token = headers["X-Scenario-Token"]
            blocking = BlockingRouteSource()
            intent = JourneyIntent(
                session_id=session.session_id, origin_query=None, destination_query="云杉公园",
                city="上海", depart_at=now + timedelta(minutes=2),
                arrive_by=now + timedelta(hours=2))
            task = asyncio.create_task(plan_intent(
                runtime.scenarios, intent, resolver=FixturePlaceResolver(),
                route_source=blocking, publish=True))
            await asyncio.wait_for(blocking.started.wait(), timeout=5)
            cancelled = await runtime.scenarios.cancel_journey(JourneyCancelRequest(
                session_id=session.session_id, plan_id=old["plan_id"], request_id=uuid4()), token)
            assert cancelled.journey is None
            blocking.release.set()
            result = await asyncio.wait_for(task, timeout=5)
            assert result.status == "conflict"
            assert session.journey is None
    asyncio.run(run())


def test_cancel_during_async_change_and_natural_entry_keeps_cancel_authoritative(tmp_path, monkeypatch):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            old, now = await _plan_once(client, sid, headers)
            session = next(s for key, s in runtime.sessions.items() if str(key) == sid)
            token = headers["X-Scenario-Token"]

            # plan_edit (used by change/replan) must capture the epoch before its
            # asynchronous route fetch too.
            edit = JourneyEdit(
                session_id=session.session_id, plan_id=old["plan_id"], request_id=uuid4(),
                expected_cursor=session.cursor,
                arrive_by=now + timedelta(hours=3))
            await runtime.scenarios.change_journey(edit, token)
            blocking_change = BlockingRouteSource()
            change_task = asyncio.create_task(plan_edit(
                runtime.scenarios, edit, resolver=FixturePlaceResolver(),
                route_source=blocking_change))
            await asyncio.wait_for(blocking_change.started.wait(), timeout=5)
            await runtime.scenarios.cancel_journey(JourneyCancelRequest(
                session_id=session.session_id, plan_id=old["plan_id"], request_id=uuid4()), token)
            blocking_change.release.set()
            change_result = await asyncio.wait_for(change_task, timeout=5)
            assert change_result.status in {"conflict", "stale"}
            assert session.journey is None

            # Natural-language entry shares plan_intent; inject its blocking
            # route source and cancel while the old plan is in flight.
            old2, now2 = await _plan_once(client, sid, headers)
            blocking_natural = BlockingRouteSource()
            monkeypatch.setattr(journey_adapter, "route_source_for", lambda *_args, **_kwargs: blocking_natural)
            intent = JourneyIntent(
                session_id=session.session_id, origin_query=None, destination_query="云杉公园",
                city="上海", depart_at=now2 + timedelta(minutes=2),
                arrive_by=now2 + timedelta(hours=2))
            natural_task = asyncio.create_task(runtime.scenarios.journey_turn(
                TurnRequest(session_id=session.session_id, query="规划去云杉公园的行程"),
                intent, request_id=uuid4()))
            await asyncio.wait_for(blocking_natural.started.wait(), timeout=5)
            await runtime.scenarios.cancel_journey(JourneyCancelRequest(
                session_id=session.session_id, plan_id=old2["plan_id"], request_id=uuid4()), token)
            blocking_natural.release.set()
            natural = await asyncio.wait_for(natural_task, timeout=5)
            assert natural is not None and natural.status == "failed"
            assert session.journey is None
    asyncio.run(run())


def test_cancel_during_plan_route_reports_conflict_and_no_plan(tmp_path, monkeypatch):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            old, now = await _plan_once(client, sid, headers)
            session = next(s for key, s in runtime.sessions.items() if str(key) == sid)
            blocking = BlockingRouteSource()
            monkeypatch.setattr("drivemind.scenario_api._journey_sources",
                                lambda hub: (FixturePlaceResolver(), blocking))
            task = asyncio.create_task(client.post("/api/v4/journeys/plan", headers=headers, json={
                "session_id": sid, "destination_query": "云杉公园", "city": "上海",
                "depart_at": (now + timedelta(minutes=2)).isoformat(),
                "arrive_by": (now + timedelta(hours=2)).isoformat()}))
            await asyncio.wait_for(blocking.started.wait(), timeout=5)
            await runtime.scenarios.cancel_journey(JourneyCancelRequest(
                session_id=session.session_id, plan_id=old["plan_id"], request_id=uuid4()),
                headers["X-Scenario-Token"])
            blocking.release.set()
            response = await asyncio.wait_for(task, timeout=5)
            assert response.status_code == 200, response.text
            assert response.json()["status"] == "conflict"
            assert session.journey is None
    asyncio.run(run())


def test_cancel_during_change_route_returns_conflict_and_no_plan(tmp_path, monkeypatch):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            old, _ = await _plan_once(client, sid, headers)
            update = (await client.get(f"/api/v4/cockpit/sessions/{sid}/updates",
                                       headers=headers)).json()
            session = next(s for key, s in runtime.sessions.items() if str(key) == sid)
            blocking = BlockingRouteSource()
            monkeypatch.setattr("drivemind.scenario_api._journey_sources",
                                lambda hub: (FixturePlaceResolver(), blocking))
            task = asyncio.create_task(client.post("/api/v4/journeys/change", headers=headers, json={
                "session_id": sid, "plan_id": old["plan_id"], "request_id": str(uuid4()),
                "expected_cursor": update["cursor"],
                "destination": {"longitude": 121.481, "latitude": 31.236, "crs": "gcj02"}}))
            await asyncio.wait_for(blocking.started.wait(), timeout=5)
            await runtime.scenarios.cancel_journey(JourneyCancelRequest(
                session_id=session.session_id, plan_id=old["plan_id"], request_id=uuid4()),
                headers["X-Scenario-Token"])
            blocking.release.set()
            response = await asyncio.wait_for(task, timeout=5)
            assert response.status_code in {409, 422}, response.text
            assert response.json()["detail"]["status"] in {"conflict", "stale", "cancelled"}
            assert session.journey is None
    asyncio.run(run())


def test_cancel_during_replan_route_returns_conflict_and_no_plan(tmp_path, monkeypatch):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            old, _ = await _plan_once(client, sid, headers)
            update = (await client.get(f"/api/v4/cockpit/sessions/{sid}/updates",
                                       headers=headers)).json()
            session = next(s for key, s in runtime.sessions.items() if str(key) == sid)
            blocking = BlockingRouteSource()
            monkeypatch.setattr("drivemind.scenario_api._journey_sources",
                                lambda hub: (FixturePlaceResolver(), blocking))
            task = asyncio.create_task(client.post("/api/v4/journeys/replan", headers=headers, json={
                "session_id": sid, "plan_id": old["plan_id"], "request_id": str(uuid4()),
                "expected_cursor": update["cursor"]}))
            await asyncio.wait_for(blocking.started.wait(), timeout=5)
            await runtime.scenarios.cancel_journey(JourneyCancelRequest(
                session_id=session.session_id, plan_id=old["plan_id"], request_id=uuid4()),
                headers["X-Scenario-Token"])
            blocking.release.set()
            response = await asyncio.wait_for(task, timeout=5)
            assert response.status_code in {409, 422}, response.text
            detail = response.json()["detail"]
            assert detail["status"] in {"conflict", "stale", "cancelled"}
            assert session.journey is None
    asyncio.run(run())


def test_journey_failure_response_is_explicit_and_preserves_original(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            old, _ = await _plan_once(client, sid, headers)
            session = next(s for key, s in runtime.sessions.items() if str(key) == sid)
            update = (await client.get(f"/api/v4/cockpit/sessions/{sid}/updates",
                                       headers=headers)).json()
            failed = await client.post("/api/v4/journeys/change", headers=headers, json={
                "session_id": sid, "plan_id": old["plan_id"], "request_id": str(uuid4()),
                "expected_cursor": update["cursor"], "destination_query": "不存在的地点"})
            assert failed.status_code == 422, failed.text
            detail = failed.json()["detail"]
            assert detail["status"] == "unknown"
            assert detail["explanation"]
            assert session.journey is not None and str(session.journey.plan_id) == old["plan_id"]
            stale = await client.post("/api/v4/journeys/replan", headers=headers, json={
                "session_id": sid, "plan_id": old["plan_id"], "request_id": str(uuid4()),
                "expected_cursor": 0})
            assert stale.status_code == 409, stale.text
            assert stale.json()["detail"]["status"] in {"conflict", "stale"}
            assert session.journey is not None and str(session.journey.plan_id) == old["plan_id"]
    asyncio.run(run())


def test_journey_cancel_and_replan_api(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            now = datetime.now(UTC)
            planned = (await client.post("/api/v4/journeys/plan", headers=headers, json={
                "session_id": sid, "destination_query": "云杉公园", "city": "上海",
                "depart_at": (now + timedelta(minutes=2)).isoformat(),
                "arrive_by": (now + timedelta(hours=2)).isoformat()})).json()
            plan = planned["journey"]
            old_plan = runtime.sessions[next(key for key in runtime.sessions if str(key) == sid)].journey
            update = (await client.get(f"/api/v4/cockpit/sessions/{sid}/updates",
                                       headers=headers)).json()
            replanned = await client.post("/api/v4/journeys/replan", headers=headers, json={
                "session_id": sid, "plan_id": plan["plan_id"], "request_id": str(uuid4()),
                "expected_cursor": update["cursor"]})
            assert replanned.status_code == 200, replanned.text
            assert replanned.json()["journey"]["plan_id"] == plan["plan_id"]

            cancel_request = str(uuid4())
            first_cancel = await client.post("/api/v4/journeys/cancel", headers=headers, json={
                "session_id": sid, "plan_id": plan["plan_id"], "request_id": cancel_request})
            assert first_cancel.status_code == 200, first_cancel.text
            assert first_cancel.json()["journey"] is None
            again = await client.post("/api/v4/journeys/cancel", headers=headers, json={
                "session_id": sid, "plan_id": plan["plan_id"], "request_id": cancel_request})
            assert again.status_code == 200
            assert again.json()["session_id"] == first_cancel.json()["session_id"]
            different = await client.post("/api/v4/journeys/cancel", headers=headers, json={
                "session_id": sid, "plan_id": plan["plan_id"], "request_id": str(uuid4())})
            assert different.status_code == 409
            # Evicting the bounded tombstone must not reopen the pre-cancel plan;
            # the session lifecycle epoch still rejects it.
            runtime.sessions[next(key for key in runtime.sessions if str(key) == sid)].cancelled_journeys.clear()
            with pytest.raises(ScenarioError, match="journey_cancelled"):
                await runtime.scenarios.set_journey(old_plan)
            fresh = await client.post("/api/v4/journeys/plan", headers=headers, json={
                "session_id": sid, "destination_query": "云杉公园", "city": "上海",
                "depart_at": (now + timedelta(minutes=2)).isoformat(),
                "arrive_by": (now + timedelta(hours=2)).isoformat()})
            assert fresh.status_code == 200, fresh.text
            assert fresh.json()["journey"]["lifecycle_epoch"] == 1
    asyncio.run(run())


def test_simulation_drive_and_fault_are_source_labelled(tmp_path):
    async def run():
        runtime = create_runtime(Settings(ledger_path=tmp_path / "sim.jsonl", catalog="all10"))
        hub = runtime.scenarios
        access = hub.open_cockpit()
        sid = access.snapshot.session_id
        driven = await hub.simulate_drive(SimulationDriveRequest(
            session_id=sid, distance_km=100.0, duration_s=3600), access.token)
        telemetry = driven.snapshot.telemetry.telemetry
        assert telemetry.source == "simulator"
        assert telemetry.motion == "driving"
        assert telemetry.soc_pct == 61.25
        assert telemetry.provenance.kind == "simulated"
        faulted = await hub.simulate_fault(
            __import__("drivemind.contracts_v4", fromlist=["SimulationFaultRequest"]).SimulationFaultRequest(
                session_id=sid, action="inject", code="tire_pressure_low"), access.token)
        assert faulted.anomalies[0].code == "tire_pressure_low"
        assert faulted.anomalies[0].manual_id == "manual-007"
        cleared = await hub.simulate_fault(
            __import__("drivemind.contracts_v4", fromlist=["SimulationFaultRequest"]).SimulationFaultRequest(
                session_id=sid, action="clear", code="tire_pressure_low"), access.token)
        assert cleared.anomalies == ()
    asyncio.run(run())


def test_derived_facts_are_published_on_journey_and_telemetry(tmp_path):
    async def run():
        runtime, client = await _client(tmp_path)
        async with client:
            sid, headers, _ = await _session(client)
            preview = await client.post("/api/v4/rules/preview", headers=headers, json={
                "session_id": sid, "query": "当需要补能时提醒我寻找可用补能站"})
            assert preview.status_code == 200, preview.text
            assert (await client.post("/api/v4/rules", headers=headers,
                                      json=preview.json())).status_code == 200
            now = datetime.now(UTC)
            planned = (await client.post("/api/v4/journeys/plan", headers=headers, json={
                "session_id": sid, "destination_query": "云杉公园", "city": "上海",
                "depart_at": (now + timedelta(minutes=2)).isoformat(),
                "arrive_by": (now + timedelta(hours=2)).isoformat()})).json()
            assert planned["status"] == "planned"
            runtime_session = next(s for key, s in runtime.sessions.items() if str(key) == sid)
            assert "energy" in runtime_session.business_facts
            assert "navigation" in runtime_session.business_facts
            before = runtime_session.business_facts["energy"].telemetry_sequence
            driven = await client.post("/api/v4/simulation/drive", headers=headers, json={
                "session_id": sid, "distance_km": 5, "duration_s": 600})
            assert driven.status_code == 200
            # A changed telemetry sequence makes the old journey basis stale;
            # the derived fact must not be republished as if it were current.
            assert runtime_session.business_facts["energy"].telemetry_sequence == before
    asyncio.run(run())
