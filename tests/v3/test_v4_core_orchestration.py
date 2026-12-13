"""Offline behavior at cancellation, proactive execution and reference boundaries."""
import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import uuid4

import httpx
import pytest

from drivemind.api import create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import BusinessData, Mode, Outcome, PlaceItem, Plan, Step, ToolResult
from drivemind.contracts_v4 import ScenarioEvent
from drivemind.core.result_refs import resolve_item
from drivemind.core.scenarios import SESSION_IDLE_S


def setup_runtime(root, **kwargs):
    return create_runtime(Settings(ledger_path=root / "turns.jsonl", catalog="all10", **kwargs))


def client(runtime):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(runtime)), base_url="http://127.0.0.1")


async def new_session(conn):
    response = await conn.post("/api/v4/cockpit/sessions")
    access = response.json()
    return access["snapshot"]["session_id"], {"X-Scenario-Token": access["token"]}


async def send_turn(conn, sid, headers, request_id, query):
    return await conn.post("/api/v3/turn", headers=headers | {"X-Request-ID": str(request_id)},
                           json={"session_id": sid, "query": query})


@pytest.mark.parametrize("phase", ["lock", "model", "tool"])
def test_cancel_queued_model_and_tools(tmp_path, phase):
    async def run():
        runtime = setup_runtime(tmp_path)
        reached = asyncio.Event()
        halted = asyncio.Event()

        async def stop_here():
            reached.set()
            try:
                await asyncio.Event().wait()
            finally:
                halted.set()

        class Planner:
            provider = model = "offline-test"

            async def plan(self, messages, attempt):
                if phase == "model":
                    await stop_here()
                return Plan(steps=(Step(id="temp", tool="temperature_set", arguments={"value": 24}),
                                   Step(id="weather", tool="weather_lookup", arguments={"city": "杭州"}),
                                   Step(id="status", tool="vehicle_status", arguments={})))

        runtime.planner = Planner()
        if phase == "tool":
            async def weather(context, parameters):
                await stop_here()

            original = runtime.registry.get("weather_lookup")
            runtime.registry._tools["weather_lookup"] = replace(original, run=weather)
        async with client(runtime) as conn:
            sid, headers = await new_session(conn)
            _, foreign = await new_session(conn)
            session = next(session for key, session in runtime.sessions.items() if str(key) == sid)
            request_id = str(uuid4())
            if phase == "lock":
                await session.lock.acquire()
            body = {"session_id": sid, "request_id": request_id}
            query = "把温度调到24度，然后查杭州天气"
            in_flight = asyncio.create_task(send_turn(conn, sid, headers, request_id, query))
            if phase == "lock":
                for _ in range(100):
                    if runtime.active_turns:
                        break
                    await asyncio.sleep(.001)
                assert runtime.active_turns
            else:
                await asyncio.wait_for(reached.wait(), 1)
            assert (await conn.post("/api/v4/turns/cancel", headers=foreign, json=body)).status_code == 403
            accepted = await conn.post("/api/v4/turns/cancel", headers=headers, json=body)
            assert accepted.json()["state"] == "cancelling"
            original = (await asyncio.wait_for(in_flight, 1)).json()
            assert original["error"] == "turn_cancelled"
            if phase == "lock":
                assert session.lock.locked()
                session.lock.release()
            else:
                assert halted.is_set()
            final = (await conn.post("/api/v4/turns/cancel", headers=headers, json=body)).json()
            if phase == "tool":
                assert final["state"] == "partially_completed"
                assert len(final["operations"]) == 1 and session.vehicle.temperature_c == 24
                assert not any(outcome["tool"] == "vehicle_status" for outcome in original["actual_calls"])
            else:
                assert final["state"] == "cancelled" and not final["operations"]
                assert session.vehicle.temperature_c == 22
            retry = await send_turn(conn, sid, headers, request_id, query)
            assert retry.json()["turn_id"] == original["turn_id"]
    asyncio.run(run())


def test_cancel_invalidates_pending_confirmation(tmp_path):
    async def run():
        runtime = setup_runtime(tmp_path)

        class Planner:
            provider = model = "offline-test"

            async def plan(self, messages, attempt):
                return Plan(steps=(Step(id="change", tool="temperature_set", arguments={"value": 25}),))

        runtime.planner = Planner()
        async with client(runtime) as conn:
            sid, headers = await new_session(conn)
            rid = str(uuid4())
            query = "请让车厢保持在25摄氏度"
            result = await send_turn(conn, sid, headers, rid, query)
            confirmation = result.json()["confirmation"]
            cancelled = await conn.post("/api/v4/turns/cancel", headers=headers,
                                        json={"session_id": sid, "request_id": rid})
            assert cancelled.json()["state"] == "cancelled"
            decision = await conn.post("/api/v4/confirmations/decision", headers=headers, json={
                "session_id": sid, "request_id": str(uuid4()), "decision": "confirm",
                "confirmation_id": confirmation["confirmation_id"]})
            assert decision.status_code == 404
            assert (await send_turn(conn, sid, headers, rid, query)).json().get("confirmation") is None
    asyncio.run(run())


def test_reminder_without_telemetry_and_read_cursor(tmp_path):
    async def run():
        runtime = setup_runtime(tmp_path)
        now = datetime.now(UTC)
        runtime.scenarios.clock = lambda: now
        async with client(runtime) as conn:
            sid, headers = await new_session(conn)
            for _ in range(2):
                preview = await conn.post("/api/v4/rules/preview", headers=headers, json={
                    "session_id": sid,
                    "query": f"当从 {now - timedelta(minutes=1):%Y-%m-%dT%H:%M:%S%z} 到 "
                             f"{now + timedelta(minutes=5):%Y-%m-%dT%H:%M:%S%z} 时提醒我准备出发"})
                assert preview.status_code == 200, preview.text
                assert (await conn.post("/api/v4/rules", headers=headers, json=preview.json())).status_code == 200
            session_id = next(iter(runtime.sessions))
            await runtime.scenarios.tick(session_id)
            url = f"/api/v4/cockpit/sessions/{sid}/updates"
            update = (await conn.get(url, headers=headers)).json()
            snapshot = update["snapshot"]
            assert len(snapshot["notifications"]) == 1
            assert [task["state"] for task in snapshot["tasks"]] == ["completed", "completed"]
            assert snapshot["notifications"][0]["priority"] == "low"
            notification_id = snapshot["notifications"][0]["notification_id"]
            assert (await conn.post("/api/v4/notifications/read", headers=headers, json={
                "session_id": sid, "notification_id": notification_id})).json()["read_at"]
            changes = (await conn.get(url, headers=headers, params={"after": update["cursor"]})).json()
            assert changes["snapshot"]["notifications"][0]["read_at"]
            result = await send_turn(conn, sid, headers, uuid4(), "查询任务 " + snapshot["tasks"][0]["task_id"])
            assert "已完成" in result.json()["reply"]
            assert not result.json()["actual_calls"]
    asyncio.run(run())


def test_proactive_plan_validates_policy_and_commits_once(tmp_path):
    async def run():
        runtime = setup_runtime(tmp_path)
        now = datetime.now(UTC)
        async with client(runtime) as conn:
            sid, headers = await new_session(conn)
            rule = {"session_id": sid, "rule_id": str(uuid4()), "owner": "driver",
                    "expires_at": (now + timedelta(hours=1)).isoformat(),
                    "all_of": [{"kind": "motion", "equals": "parked"}]}
            bad = {"kind": "steps", "steps": [{"id": "shell", "tool": "not_allowed", "arguments": {}}]}
            assert (await conn.post("/api/v4/rules", headers=headers, json=rule | {"action": bad})).status_code == 422
            accepted = {"kind": "steps", "steps": [
                {"id": "read", "tool": "vehicle_status", "arguments": {}},
                {"id": "play", "tool": "music_playback", "requires": ["read"], "arguments": {"action": "play"}},
            ]}
            assert (await conn.post("/api/v4/rules", headers=headers, json=rule | {"action": accepted})).status_code == 200
            event = {"kind": "telemetry", "event_id": str(uuid4()), "session_id": sid, "vehicle_revision": 0,
                     "sequence": 1, "telemetry": {"source": "simulator", "observed_at": now.isoformat(),
                                                   "motion": "parked", "speed_kmh": 0}}
            snapshot = (await conn.post("/api/v4/events", headers=headers, json=event)).json()
            task = snapshot["tasks"][0]
            assert task["state"] == "pending" and not snapshot["vehicle"]["playing"]
            command = {"session_id": sid, "task_id": task["task_id"], "version": task["version"],
                       "request_id": str(uuid4()), "decision": "confirm",
                       "confirmation_id": task["confirmation"]["confirmation_id"]}
            results = await asyncio.gather(*(conn.post("/api/v4/commands", headers=headers, json=command)
                                             for _ in range(2)))
            for response in results:
                after = response.json()
                assert after["tasks"][0]["state"] == "completed"
                assert after["vehicle"]["revision"] == 1 and after["vehicle"]["playing"]
                assert len(after["traces"][-1]["operations"]) == 1
    asyncio.run(run())


@pytest.mark.parametrize("metadata", ["missing", "expired", "fresh"])
def test_real_place_reference_requires_dated_matching_provenance(metadata):
    now = datetime.now(UTC)
    provenance = None
    if metadata != "missing":
        provenance = {"kind": "real", "provider": "fixture", "observed_at": now - timedelta(seconds=10),
                      "valid_until": now + timedelta(seconds=20 if metadata == "fresh" else -5)}
    item = PlaceItem(kind="poi", id="foo", label="目标", source="real", provider="fixture",
                     location={"latitude": 30.0, "longitude": 120.0, "crs": "wgs84"}, provenance=provenance)
    result = ToolResult(source="real", title="地点", text="地点", provenance=provenance,
                        data=BusinessData(items=(item,)))
    prior = {"lookup": Outcome(step_id="lookup", tool="nav_lookup", status="succeeded",
                               arguments={}, result=result, invoked=True)}
    step = Step(id="route", tool="navigation_route", requires=("lookup",),
                arguments={"item_id": {"$result": {"step_id": "lookup", "field": "item_id"}}})
    assert bool(resolve_item(step, prior)) == (metadata == "fresh")


def test_clock_failure_isolation_and_idle_session_reaping(tmp_path, monkeypatch):
    async def run():
        runtime = setup_runtime(tmp_path, mode=Mode.LIVE)
        hub = runtime.scenarios
        first = hub.open_cockpit()
        second = hub.open_cockpit()
        checked = []

        async def faulty_tick(sid):
            if sid == first.snapshot.session_id:
                raise ValueError("fixture scheduler failure")
            checked.append(sid)

        monkeypatch.setattr(hub, "tick", faulty_tick)
        await asyncio.gather(*(hub._safe_tick(sid) for sid in hub.books))
        assert checked == [second.snapshot.session_id]
        runtime.sessions[first.snapshot.session_id].last_activity -= SESSION_IDLE_S
        hub.reap_idle(monotonic())
        assert first.snapshot.session_id not in runtime.sessions
        assert second.snapshot.session_id in hub.books
        now = datetime.now(UTC)
        fake = ScenarioEvent(event_id=uuid4(), session_id=second.snapshot.session_id, kind="telemetry",
                             vehicle_revision=0, sequence=1, telemetry={"observed_at": now, "source": "simulator"})
        async with client(runtime) as conn:
            response = await conn.post("/api/v4/events", json=fake.model_dump(mode="json"),
                                       headers={"X-Scenario-Token": second.token})
            assert response.status_code == 403 and response.json()["detail"] == "simulation_disabled"
    asyncio.run(run())


def test_business_facts_require_current_basis_and_drive_reminders(tmp_path):
    from drivemind.contracts_v4 import BusinessFact
    from drivemind.core.scenarios import FRESH, ScenarioError

    async def run():
        runtime = setup_runtime(tmp_path)
        hub = runtime.scenarios
        now = datetime.now(UTC)
        hub.clock = lambda: now
        access = hub.open()
        sid = access.snapshot.session_id
        base = ScenarioEvent(event_id=uuid4(), session_id=sid, kind="telemetry", vehicle_revision=0,
                             sequence=1, telemetry={"observed_at": now, "source": "simulator",
                                                    "motion": "driving", "speed_kmh": 40})
        rule = hub.preview(sid, access.token, "当需要补能时提醒我寻找可用补能站", "driver")
        await hub.dispatch(sid, access.token, rule)
        await hub.dispatch(sid, access.token, base)
        evidence = {"kind": "estimated", "provider": "engine", "observed_at": now,
                    "valid_until": now + timedelta(seconds=5)}
        fact = BusinessFact(session_id=sid, fact_id=uuid4(), sequence=1, kind="energy", state="charge_required",
                            provenance=evidence, vehicle_revision=0, telemetry_sequence=1)
        with pytest.raises(ScenarioError, match="stale_state"):
            await hub.publish_fact(fact.model_copy(update={"telemetry_sequence": 2}))
        await hub.publish_fact(fact)
        await hub.publish_fact(fact)
        await hub.tick(sid)
        assert hub.books[sid].notifications[0].priority == "low"
        with pytest.raises(ScenarioError, match="out_of_order"):
            await hub.publish_fact(fact.model_copy(update={"fact_id": uuid4()}))
        now += FRESH
        assert hub.assess(rule, base, now, runtime.sessions[sid], hub.books[sid]) == "fact_unknown"
    asyncio.run(run())


def test_journey_change_keeps_stable_plan_and_needs_fresh_evidence(tmp_path):
    from drivemind.contracts import Location
    from drivemind.contracts_v4 import JourneyPlan
    from drivemind.core.scenarios import ScenarioError

    async def run():
        runtime = setup_runtime(tmp_path)
        now = datetime.now(UTC)
        runtime.scenarios.clock = lambda: now
        hub = runtime.scenarios
        async with client(runtime) as conn:
            sid, headers = await new_session(conn)
            authoritative = next(iter(runtime.sessions))
            event = ScenarioEvent(event_id=uuid4(), session_id=authoritative, kind="telemetry", vehicle_revision=0,
                                  sequence=1, telemetry={"observed_at": now, "source": "simulator"})
            await hub.dispatch(authoritative, headers["X-Scenario-Token"], event)
            route = dict(kind="route", id="route", label="路线", source="mock", provider="test",
                         distance_m=100, duration_s=30, geometry=dict(crs="wgs84", points=[
                             {"latitude": 30.0, "longitude": 120.0}, {"latitude": 30.1, "longitude": 120.1}]))
            plan = JourneyPlan(plan_id=uuid4(), session_id=authoritative, vehicle_revision=0, telemetry_sequence=1,
                               depart_at=now, arrive_by=now + timedelta(hours=1), reserve_pct=20.0, required_stops=(),
                               candidates=(dict(route=route, via=(), violations=(), unknowns=()),))
            await hub.set_journey(plan)
            turn = await send_turn(conn, sid, headers, uuid4(), "把刚才行程的目的地改成城市展馆")
            assert turn.json()["status"] == "success" and not turn.json()["actual_calls"]
            pending = runtime.sessions[authoritative].journey_edit
            assert pending.destination_query == "城市展馆" and pending.plan_id == plan.plan_id
            with pytest.raises(ScenarioError, match="journey_edit_conflict"):
                await hub.set_journey(plan, edit_id=pending.request_id)
            resolved = Location(latitude=30.1, longitude=120.1, crs="wgs84")
            with pytest.raises(ScenarioError, match="stale_state"):
                await hub.set_journey(plan.model_copy(update={"telemetry_sequence": 2}),
                                      edit_id=pending.request_id, resolved=resolved)
            await hub.set_journey(plan, edit_id=pending.request_id, resolved=resolved)
            assert runtime.sessions[authoritative].journey_edit is None
            assert runtime.sessions[authoritative].journey.plan_id == plan.plan_id
    asyncio.run(run())


def test_cancel_during_confirmation_retains_committed_subset(tmp_path):
    async def run():
        runtime = setup_runtime(tmp_path)
        entered = asyncio.Event()

        class Planner:
            provider = model = "offline-test"

            async def plan(self, messages, attempt):
                return Plan(steps=(Step(id="warm", tool="temperature_set", arguments={"value": 25}),
                                   Step(id="read", tool="vehicle_status", arguments={}, requires=("warm",))))

        async def reading(context, parameters):
            entered.set()
            await asyncio.Future()

        runtime.planner = Planner()
        runtime.registry._tools["vehicle_status"] = replace(runtime.registry.get("vehicle_status"), run=reading)
        async with client(runtime) as conn:
            sid, headers = await new_session(conn)
            rid = str(uuid4())
            first = await send_turn(conn, sid, headers, rid, "请让车厢保持在25摄氏度")
            review = first.json()["confirmation"]
            waiting = asyncio.create_task(conn.post("/api/v4/confirmations/decision", headers=headers, json={
                "session_id": sid, "request_id": str(uuid4()), "confirmation_id": review["confirmation_id"],
                "decision": "confirm"}))
            await asyncio.wait_for(entered.wait(), 1)
            command = {"session_id": sid, "request_id": rid}
            assert (await conn.post("/api/v4/turns/cancel", headers=headers, json=command)).json()["state"] == "cancelling"
            decision = (await asyncio.wait_for(waiting, 1)).json()
            assert decision["status"] == "cancelled" and decision["vehicle"]["temperature_c"] == 25
            final = (await conn.post("/api/v4/turns/cancel", headers=headers, json=command)).json()
            assert final["state"] == "partially_completed"
            assert final["completed_steps"] == ["warm"] and len(final["operations"]) == 1
    asyncio.run(run())


def test_revoking_profile_clears_state_and_rejects_old_key(tmp_path):
    async def run():
        runtime = setup_runtime(tmp_path)
        async with client(runtime) as conn:
            sid, headers = await new_session(conn)
            capability = await conn.post("/api/v4/profiles/enroll", headers=headers,
                                         json={"session_id": sid, "speaker": "passenger"})
            assert capability.json()["identity"] == "local_simulated"
            response = await conn.post("/api/v4/preferences", headers=headers, json={
                "session_id": sid, "speaker": "passenger", "operation": "save",
                "values": {"music_genre": "secret-private-genre"}})
            assert response.status_code == 200
            assert (await conn.delete(f"/api/v4/profiles/{sid}", headers=headers)).status_code == 204
            assert (await conn.get(f"/api/v4/profiles/{sid}/history", headers=headers)).status_code == 403
            restored = await conn.post("/api/v4/profiles/restore", json={
                "recovery_key": capability.json()["recovery_key"]})
            assert restored.status_code == 403
            journal, = (tmp_path / "turns.jsonl.profiles").glob("*.jsonl")
            assert b"secret-private-genre" not in journal.read_bytes()
    asyncio.run(run())


def test_extension_fast_path_uses_registered_actor_and_telemetry_policy(tmp_path):
    from drivemind.contracts import Domain, Wire
    from drivemind.contracts_v4 import ActionPolicy
    from drivemind.core.registry import Tool, WriteAccess

    class SeatLevel(Wire):
        level: int

    async def change(context, params):
        patch = {"cabin.passenger_heat_level": params.level}
        context.update_vehicle(**context.vehicle.control_patch(patch))
        return ToolResult(source="simulator", title="座椅加热", text="已调节")

    async def run():
        runtime = setup_runtime(tmp_path)
        name = "test_passenger_heat"
        policy = ActionPolicy(tool=name, risk="simulated_write", permission="explicit_request",
                              fields=("cabin.passenger_heat_level",))
        runtime.registry.register(Tool(name, Domain.VEHICLE, "fixture", SeatLevel, change,
                                       WriteAccess(policy, frozenset({"passenger"})),
                                       fast_match=lambda q: SeatLevel(level=1) if q == "副驾座椅加热一档" else None))
        async with client(runtime) as conn:
            sid, headers = await new_session(conn)
            auth_id = next(iter(runtime.sessions))
            event = ScenarioEvent(event_id=uuid4(), session_id=auth_id, kind="telemetry", vehicle_revision=0,
                                  sequence=1, telemetry={"observed_at": datetime.now(UTC), "source": "simulator",
                                                         "motion": "parked", "speed_kmh": 0})
            await runtime.scenarios.dispatch(auth_id, headers["X-Scenario-Token"], event)
            response = await send_turn(conn, sid, headers, uuid4(), "副驾座椅加热一档")
            assert response.json()["outcomes"][0]["code"] == "permission_denied"
            response = await conn.post("/api/v3/turn", headers=headers, json={
                "session_id": sid, "speaker": "passenger", "query": "副驾座椅加热一档"})
            body = response.json()
            assert body["path"] == "fast" and body["usage"]["model_attempts"] == 0
            assert body["vehicle"]["cabin"]["passenger_heat_level"] == 1
    asyncio.run(run())


def test_faulty_task_does_not_block_follow_on_in_same_session(tmp_path, monkeypatch):
    async def run():
        runtime = setup_runtime(tmp_path)
        hub = runtime.scenarios
        now = datetime.now(UTC)
        hub.clock = lambda: now
        access = hub.open()
        sid = access.snapshot.session_id
        window = {"kind": "time_window", "start": now - timedelta(seconds=30), "end": now + timedelta(minutes=1)}
        from drivemind.contracts_v4 import ScenarioRule
        seed = ScenarioRule(rule_id=uuid4(), session_id=sid, owner="driver", all_of=(window,),
                            action={"kind": "remind", "text": "等待任务"}, expires_at=now + timedelta(minutes=2))
        chained = ScenarioRule.model_validate(seed.model_dump() | {
            "rule_id": uuid4(), "action": {"kind": "follow_on", "all_of": (window,),
                                          "action": {"kind": "set_temperature", "value_c": 25},
                                          "expires_at": now + timedelta(minutes=2)}})
        await hub.dispatch(sid, access.token, seed)
        await hub.dispatch(sid, access.token, chained)
        original = hub.assess

        def assess(rule, *args):
            if rule.rule_id == seed.rule_id:
                raise ValueError("fixture bad condition")
            return original(rule, *args)

        monkeypatch.setattr(hub, "assess", assess)
        await hub.tick(sid)
        first, second, child = hub.books[sid].tasks.values()
        assert first.state == "failed" and first.reason == "scheduler_error"
        assert second.state == "completed" and second.reason == "follow_on_paused"
        assert child.state == "paused" and child.confirmation is None
        assert runtime.sessions[sid].vehicle.revision == 0
    asyncio.run(run())


def test_fast_match_respects_active_catalog():
    from drivemind.contracts import Domain, Wire
    from drivemind.contracts_v4 import ActionPolicy
    from drivemind.core.registry import Registry, Tool, WriteAccess

    async def run(context, params):
        raise AssertionError("Inactive tool must not run")

    registry = Registry("base3")
    policy = ActionPolicy(tool="extension_write", risk="simulated_write", permission="explicit_request",
                          fields=("volume",))
    registry.register(Tool("extension_write", Domain.NAVIGATION, "extension", Wire, run,
                           WriteAccess(policy, frozenset({"driver"})), fast_match=lambda text: Wire()))
    assert list(registry.fast_matches("anything")) == []
