"""A+B acceptance probe. Run from the synchronized B branch with Python stdin."""
import asyncio
from base64 import b64encode
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from functools import partial
import json
import subprocess
from threading import Event
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.agent.planning_v2 import PLAN_FUNCTION
from backend.agent.runtime_v2 import Principal, RuntimePorts
from backend.agent.scheduling_v2 import ExecutionBindings
from backend.api.v2_ports import AccessScope, SandboxInstance, V2Ports
from backend.bootstrap_v2 import RuntimeConfigV2, initialize_v2
from backend.main import create_app
from backend.providers.config import ModelConfig
from backend.providers.v2 import GatewaySettings
from backend.security.secure_executor_v2 import DriveGuardV2
from backend.services.errors import ServiceError
from backend.services.maps import TravelServices
from backend.services.music import MusicService
from backend.services.music_catalog import SyntheticMusicProvider
from backend.simulator.state_store import HISTORY_CAPACITY, Simulator
from backend.tools.registry_v2 import Step2Registry
from contracts.v2.core import ErrorCode, ExecutionProfile
from contracts.v2.music import MusicSubscribe
from contracts.v2.schemas import ChatRequest
from contracts.v2.tools import AuthorizedCall, CATALOG, ExecutionPlan, Permission, SideEffect
from contracts.v2.vehicle import VehicleCursor, VehicleInitialState

HOST = "http://127.0.0.1"
LOOPBACK_PEER = ("127.0.0.1", 50000)
NONLOCAL_PEER = ("203.0.113.4", 50001)
ORIGIN = {"kind": "address", "text": "测试起点"}
DESTINATION = {"kind": "address", "text": "测试终点"}
FINDINGS = []


def profile(domain):
    return ExecutionProfile(
        mode="dev", domain_profile=domain, model_backend="mock", business_backend="fixture", map_tiles="synthetic",
    )


def plan(*calls):
    return ExecutionPlan.model_validate({"steps": [
        {"call": {"call_id": uuid4(), "name": name, "arguments": arguments}} for name, arguments in calls
    ]})


class RecordedGuard:
    def __init__(self, guard, harness, simulator):
        self.guard = guard
        self.harness = harness
        self.simulator = simulator

    async def execute(self, call, execution_profile):
        self.harness.submitted.append((self.simulator, call))
        if self.harness.before_submit is not None:
            await self.harness.before_submit(call)
        return await self.guard.execute(call, execution_profile)


class Harness:
    def __init__(self, domain="step2_extension", *, authorize=None, reader=True):
        self.profile = profile(domain)
        self.config = RuntimeConfigV2(self.profile, GatewaySettings("mock", "drivemind-v2-mock", retries=0))
        self.submitted = []
        self.before_submit = None
        self.authorize = authorize
        self.reader = reader
        self.bound = Event()
        self.registry, self.music = self._services()
        self.host = create_app(ModelConfig(), v2=self.config, v2_ports=self.ports)

    @staticmethod
    def _services():
        music = MusicService(SyntheticMusicProvider())
        return Step2Registry(travel=TravelServices(), fixture_music=music), music

    def _runtime_ports(self, simulator, registry, sandbox=None):
        def bind(session_id, location):
            guard = DriveGuardV2(
                simulator, registry, profile=self.profile, session_id=session_id, location=location, sandbox=sandbox,
            )
            return ExecutionBindings(
                RecordedGuard(guard, self, simulator), simulator if sandbox is not None or self.reader else None,
            )

        return RuntimePorts(registry, bind)

    @asynccontextmanager
    async def ports(self, legacy, execution_profile):
        assert execution_profile == self.profile
        self.vehicle = legacy.simulator

        async def allocate(sandbox, initial):
            simulator = Simulator(testing=True)
            if initial is not None:
                await simulator.reset_v2_for_test(initial)
            registry, _ = self._services()
            runtime_ports = self._runtime_ports(simulator, registry, sandbox)
            runtime = initialize_v2(self.config, None, ports=V2Ports(runtime=runtime_ports)).runtime
            return SandboxInstance(runtime=runtime, vehicle=simulator)

        async def bind_player(session_id, player_id):
            await self.music.bind_player(MusicSubscribe(type="music_subscribe", session_id=session_id, player_id=player_id))
            self.bound.set()

        async def asset(session_id, asset_id):
            try:
                clip = await self.music.asset(session_id, asset_id)
            except ServiceError as exc:
                if exc.code in {ErrorCode.PERMISSION_DENIED, ErrorCode.NOT_FOUND}:
                    return None
                raise
            return clip.asset.mime_type, clip.content

        yield V2Ports(
            runtime=self._runtime_ports(self.vehicle, self.registry), vehicle=self.vehicle,
            vehicle_updates=self.vehicle.subscribe_v2, music=self.music, bind_player=bind_player, music_asset=asset,
            sandbox_factory=allocate, authorize=self.authorize,
        )

    def client(self, peer=LOOPBACK_PEER, **options):
        # base_url sets the Host header. client sets the peer checked by A's loopback authorization.
        return TestClient(self.host, base_url=HOST, client=peer, **options)


def request(session, query):
    return ChatRequest(request_id=uuid4(), session_id=session, query=query, input_source="text")


def http_chat(web, session, text, **options):
    response = web.post("/api/v2/chat", json=request(session, text).model_dump(mode="json"), **options)
    response.raise_for_status()
    return response.json()


def submitted(web, session, *calls):
    runtime = web.app.state.v2.runtime
    return web.portal.call(partial(
        runtime.run, request(session, "受控业务计划"), Principal(), submitted_plan=plan(*calls),
    )).response


def check_vehicle_authority_and_history():
    app = Harness()
    with app.client() as web:
        session = uuid4()
        initial = web.get("/api/v2/vehicle/state").json()
        assert initial["version"] == 0
        before_temp = initial["driver_temperature_c"]
        absolute = http_chat(web, session, "将主驾驶空调调到25度")
        relative = http_chat(web, session, "再低两度")
        restore = http_chat(web, session, "恢复到刚才的温度")
        assert [turn["execution"]["outcomes"][0]["result"]["state"]["driver_temperature_c"]
                for turn in (absolute, relative, restore)] == [25, 23, 25]
        assert app.submitted[0][1].proposal.arguments.temperature_c == 25
        assert app.submitted[1][1].proposal.arguments.delta_c == -2
        assert app.submitted[2][1].proposal.arguments.temperature_c == 25
        assert http_chat(web, uuid4(), "恢复到刚才的温度")["status"] == "clarify"
        assert http_chat(web, uuid4(), "再低两度")["status"] == "clarify"
        assert len(app.submitted) == 3

        writes = (
            ("set_driver_temperature", {"temperature_c": 26}),
            ("set_passenger_temperature", {"temperature_c": 24}),
            ("set_media_playback", {"playing": True}),
            ("set_fan_level", {"level": 4}),
            ("set_driver_seat_heating", {"level": 2}),
            ("set_ambient_light", {"enabled": True}),
            ("set_media_volume", {"volume": 40}),
            ("set_air_conditioning", {"enabled": False}),
            ("set_dehumidification", {"enabled": True}),
            ("set_defog", {"enabled": True}),
        )
        assert {name for name, spec in CATALOG.items() if spec.side_effect == SideEffect.VEHICLE_WRITE
                and spec.availability != "future"} == {name for name, _ in writes}
        result = submitted(web, session, *writes)
        assert result.status == "success" and all(o.status == "succeeded" for o in result.execution.outcomes)

        switch_session = uuid4()
        switch = submitted(web, switch_session, ("set_defog", {"enabled": False}))
        assert not switch.execution.outcomes[0].result.state.defog_on
        restored = http_chat(web, switch_session, "改回之前的设置")
        assert restored["execution"]["outcomes"][0]["result"]["state"]["defog_on"]

        response = web.get("/api/v2/vehicle/history", params={"stream_id": initial["stream_id"], "after_version": 0})
        response.raise_for_status()
        history = response.json()
        assert len(history["operations"]) == len(app.submitted) == 15
        assert history["operations"][0]["before"]["driver_temperature_c"] == before_temp
        for (_, call), operation in zip(app.submitted, history["operations"], strict=True):
            assert str(call.proposal.call_id) == operation["call_id"]
            assert call.proposal.name == operation["tool_id"]
            assert call.expected_vehicle is not None
            assert str(call.expected_vehicle.stream_id) == operation["before"]["stream_id"] == initial["stream_id"]
            assert call.expected_vehicle.version == operation["before"]["version"]
            assert operation["after"]["version"] == call.expected_vehicle.version + 1
        v2 = history["state"]
        assert v2["driver_temperature_c"] == 26 and v2["passenger_temperature_c"] == 24
        assert (v2["air_conditioning_on"], v2["dehumidification_on"], v2["defog_on"]) == (False, True, True)
        v1 = web.get("/api/v1/vehicle/state").json()
        assert v1 == {key: v2[key] for key in v1}
        v1_response = web.post("/api/v1/chat", json={"session_id": str(uuid4()), "message": "将主驾驶空调调到28度"})
        v1_response.raise_for_status()
        assert v1_response.json()["success"]
        final = web.get("/api/v2/vehicle/state").json()
        assert final["driver_temperature_c"] == 28 and final["version"] == v2["version"] + 1
        assert final["defog_on"]
        wrong_stream = web.get("/api/v2/vehicle/history", params={"stream_id": str(uuid4()), "after_version": 0})
        assert wrong_stream.status_code == 409 and wrong_stream.json()["code"] == "vehicle_stream_changed"

    no_reader = Harness(reader=False)
    with no_reader.client() as web:
        denied = http_chat(web, uuid4(), "将主驾驶空调调到25度")["execution"]["outcomes"][0]
        assert denied["status"] == "denied" and denied["error"]["code"] == "state_version_conflict"
        assert not denied["attempted"] and not no_reader.submitted
        assert web.get("/api/v2/vehicle/state").json()["version"] == 0
    print("PASS 15 real v2 commits bind exact stream/version; restore, all D01 writes, no-reader denial, v1/v2 state/history.")


def check_lock_rechecks_and_uncertain_write():
    app = Harness()
    with app.client() as web:
        runtime = app.host.state.v2.runtime

        async def competing():
            both = asyncio.Event()
            arrived = 0

            async def barrier(call):
                nonlocal arrived
                assert call.expected_vehicle is not None
                arrived += 1
                if arrived == 2:
                    both.set()
                await asyncio.wait_for(both.wait(), 3)

            app.before_submit = barrier
            try:
                async def run(name, arguments):
                    return (await runtime.run(request(uuid4(), "竞争写入"), Principal(),
                                              submitted_plan=plan((name, arguments)))).response
                return await asyncio.gather(run("set_defog", {"enabled": True}), run("set_fan_level", {"level": 5}))
            finally:
                app.before_submit = None

        responses = web.portal.call(competing)
        outcomes = [item.execution.outcomes[0] for item in responses]
        assert {item.status for item in outcomes} == {"denied", "succeeded"}
        stale = next(item for item in outcomes if item.status == "denied")
        assert stale.error.code == ErrorCode.STATE_VERSION_CONFLICT and not stale.attempted
        assert app.submitted[0][1].expected_vehicle == app.submitted[1][1].expected_vehicle
        assert web.get("/api/v2/vehicle/state").json()["version"] == 1

        async def direct_denials():
            simulator = Simulator(testing=True)
            guard = DriveGuardV2(simulator, app.registry, profile=app.profile, session_id=uuid4())
            before = await simulator.snapshot()
            tool = plan(("set_defog", {"enabled": True})).steps[0].call
            permissions = frozenset({Permission.VEHICLE_CONTROL})
            wrong = AuthorizedCall(
                proposal=tool, permissions=permissions, expected_vehicle=VehicleCursor(stream_id=uuid4(), version=0),
            )
            denial = await guard.execute(wrong, app.profile)
            assert denial.error.code == ErrorCode.STATE_VERSION_CONFLICT and await simulator.snapshot() == before
            fabricated = AuthorizedCall.model_construct(
                proposal=tool, permissions=frozenset({Permission.VEHICLE_READ}), expected_vehicle=before.cursor,
            )
            denial = await guard.execute(fabricated, app.profile)
            assert denial.error.code == ErrorCode.PERMISSION_DENIED and await simulator.snapshot() == before
            initial = VehicleInitialState.model_validate(before.model_dump(include=set(VehicleInitialState.model_fields)))
            moving = await simulator.reset_v2_for_test(initial.model_copy(update={"speed_kph": 20.0}))
            denial = await guard.execute(
                AuthorizedCall(proposal=tool, permissions=permissions, expected_vehicle=moving.cursor), app.profile,
            )
            assert denial.error.code == ErrorCode.PERMISSION_DENIED and "静止" in denial.error.message
            assert await simulator.snapshot() == moving and not denial.attempted

        web.portal.call(direct_denials)

        attempts = len(app.submitted)

        def broken_publish(*_args):
            raise RuntimeError("synthetic post-commit notification failure")

        with patch.object(app.vehicle, "_publish_update", broken_publish):
            result = submitted(web, uuid4(), ("set_driver_temperature", {"temperature_c": 27}),
                               ("set_passenger_temperature", {"temperature_c": 29}))
        first, second = result.execution.outcomes
        assert first.status == "failed" and first.write_effect == "unknown"
        assert first.error.code == ErrorCode.WRITE_OUTCOME_UNKNOWN and second.status == "dependency_failed"
        assert len(app.submitted) == attempts + 1
        authoritative = web.get("/api/v2/vehicle/state").json()
        assert authoritative["version"] == 2 and authoritative["driver_temperature_c"] == 27
        assert authoritative["passenger_temperature_c"] != 29

    print("PASS competing Runtime writes, stale/foreign cursor, invalid permissions, motion refusal, unknown write no retry.")


def check_access_scope_and_model_catalog():
    with Harness().client(NONLOCAL_PEER) as web:
        assert web.get("/api/v2/vehicle/state").status_code == 403
        spoof = web.post("/api/v2/chat", json=request(uuid4(), "将主驾驶空调调到25度").model_dump(mode="json"),
                         headers={"x-forwarded-for": "127.0.0.1"})
        assert spoof.status_code == 403

    session = uuid4()
    scopes = []
    read_only = Principal(permissions=frozenset({Permission.VEHICLE_READ}))

    async def authorize(connection, scope):
        scopes.append(scope)
        if connection.headers.get("x-smoke-principal") == "read" and scope.session_id == session:
            return read_only
        return None

    scoped = Harness(authorize=authorize)
    with scoped.client() as web:
        body = request(session, "将主驾驶空调调到25度").model_dump(mode="json")
        assert web.post("/api/v2/chat", json=body).status_code == 403
        granted = http_chat(web, session, "将主驾驶空调调到25度", headers={"x-smoke-principal": "read"})
        step = granted["execution"]["outcomes"][0]
        assert step["status"] == "denied" and step["error"]["code"] == "permission_denied"
        assert not scoped.submitted and scopes[-1] == AccessScope("chat", session)

    for domain, count in (("base3", 17), ("step2_extension", 20)):
        app = Harness(domain)
        with app.client() as web:
            inquiry = request(uuid4(), "你好")
            response = web.post("/api/v2/chat", json=inquiry.model_dump(mode="json"))
            response.raise_for_status()
            ledger = web.portal.call(app.host.state.v2.runtime.ledger.read_turn, inquiry.request_id)
            physical = ledger.attempts[0].tools
            registry = {tool.tool_id for tool in app.registry.list(app.profile)}
            assert registry - {"preview_song"} == {tool.tool_id for tool in physical} - {PLAN_FUNCTION}
            assert len(physical) == count + 1
            planned_tool = next(tool for tool in physical if tool.tool_id == PLAN_FUNCTION)
            names = planned_tool.parameters_schema["$defs"]["PlanStep"]["properties"]["call"]["discriminator"]["mapping"]
            assert set(names) == registry - {"preview_song"}
            assert "set_window" not in names and "find_parking" not in names
            print(f"PASS model catalog {domain}: {count} business tools + plan carrier; preview remains catalog fixture-only.")

    print("PASS nonloopback and spoofed forwarded address denied; AccessScope read grant reaches real Runtime.")


def check_travel_and_sandbox_isolation():
    app = Harness()
    with app.client() as web:
        session = uuid4()
        calls = (
            ("get_weather", {"location": ORIGIN}),
            ("plan_route", {"origin": ORIGIN, "destination": DESTINATION}),
            ("find_places", {"location": ORIGIN, "category": "food"}),
            ("find_energy_stations", {"location": ORIGIN, "category": "charging", "sort": "eta"}),
        )
        turn = submitted(web, session, *calls)
        assert turn.status == "success"
        weather, routes, nearby, energy = (outcome.result for outcome in turn.execution.outcomes)
        route = routes.routes[0]
        assert route.geometry and route.distance_m > 0 and route.duration_s > 0
        assert all(item.provenance.source == "fixture" for item in (weather, route, nearby, energy))
        assert nearby.items and all(item.category == "food" for item in nearby.items)
        assert len(energy.items) == 2 and all(item.category == "charging" for item in energy.items)
        assert energy.items[0].eta_s < energy.items[1].eta_s
        assert all(item.price_minor is None and item.available_spaces is None for item in energy.items)
        ref = ("resolve_place", {"query": {"kind": "place_ref", "entity_id": nearby.items[0].entity_id}})
        assert submitted(web, session, ref).execution.outcomes[0].result.status == "resolved"
        assert submitted(web, uuid4(), ref).execution.outcomes[0].result.status == "not_found"
        initial = web.get("/api/v2/vehicle/state").json()

        evaluation = app.host.state.v2.evaluation
        scope_a = web.portal.call(evaluation.provision, session)
        other = uuid4()
        scope_b = web.portal.call(evaluation.provision, other)

        def query(scope, **fields):
            return {
                **request(scope.session_id, "将主驾驶空调调到27度").model_dump(mode="json"),
                "action": "query", "profile": "dev", "domain_profile": "step2_extension",
                "sandbox": scope.model_dump(mode="json"), **fields,
            }

        fault_count = len(app.submitted)
        fault = web.post("/api/v2/evaluation", json=query(
            scope_a, fault={"kind": "tool_failure", "tool_id": "set_driver_temperature"},
        ))
        fault.raise_for_status()
        assert fault.json()["error"]["code"] == "tool_failure"
        assert len(app.submitted) == fault_count

        original = web.post("/api/v2/evaluation", json=query(scope_a))
        independent = web.post("/api/v2/evaluation", json=query(scope_b))
        for successful in (original, independent):
            successful.raise_for_status()
            assert successful.json()["status"] == "success"
        assert len(app.submitted) == fault_count + 2
        assert app.submitted[-1][0] is not app.submitted[-2][0]
        assert all(sim is not app.vehicle for sim, _ in app.submitted[fault_count:])

        def written_state(response):
            return response.json()["actual_calls"][0]["outcome"]["result"]["state"]

        a_state, b_state = (written_state(response) for response in (original, independent))
        assert a_state["stream_id"] != b_state["stream_id"] != initial["stream_id"]
        assert a_state["version"] == b_state["version"] == 1
        initial_state = VehicleInitialState.model_validate({
            key: value for key, value in a_state.items() if key in VehicleInitialState.model_fields
        })
        reset = web.post("/api/v2/evaluation", json={
            "action": "reset", "request_id": str(uuid4()), "profile": "dev", "domain_profile": "step2_extension",
            "sandbox": scope_a.model_dump(mode="json"), "initial_state": initial_state.model_dump(mode="json"),
        })
        reset.raise_for_status()
        assert reset.json()["state"]["stream_id"] != a_state["stream_id"] and reset.json()["state"]["version"] == 0
        assert web.get("/api/v2/vehicle/state").json() == initial
        forged = web.post("/api/v2/evaluation", json=query(scope_a.model_copy(update={"sandbox_id": uuid4()})))
        assert forged.status_code == 403
    print("PASS weather/route/POI/energy fixtures, session-scoped references, authenticated evaluation fault/reset isolation.")


def media_event(socket):
    for _ in range(5):
        item = socket.receive_json()
        if item["type"] == "media_playback":
            return item
    raise AssertionError("No media playback event")


def receipt(dispatch, status, sequence, **additional):
    return {
        "type": "music_player_receipt", "session_id": dispatch["session_id"], "command_id": dispatch["command_id"],
        "target": dispatch["target"], "sequence": sequence, "timestamp": datetime.now(timezone.utc).isoformat(),
        "status": status, **additional,
    }


@contextmanager
def observe_browser_audio():
    helper = "reports/tests/B/step02/baseline-sync/browser-observer.mjs"
    with subprocess.Popen(
        ["node", helper], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as browser:
        def observe(action, **arguments):
            browser.stdin.write(json.dumps({"action": action, **arguments}) + "\n")
            browser.stdin.flush()
            observation = json.loads(browser.stdout.readline())
            event = observation.pop("event")
            assert observation.pop("trusted") is True
            assert event == {"load": "loadeddata", "play": "playing"}[action]
            return observation

        try:
            yield observe
        finally:
            browser.stdin.close()
            assert browser.wait(timeout=10) == 0


def check_music_boundary_and_receipts():
    session, player = uuid4(), uuid4()
    scopes = []

    async def authorize(connection, scope):
        scopes.append(scope)
        if (connection.headers.get("x-smoke-principal") == "player" and scope.session_id == session
                and scope.player_id in {None, player}):
            return Principal()
        return None

    app = Harness(authorize=authorize)
    with app.client() as web:
        headers = {"x-smoke-principal": "player"}
        params = {"session_id": str(session)}
        ws = f"ws://127.0.0.1/ws/v2/events?session_id={session}"
        with web.websocket_connect(ws, headers=headers) as socket, observe_browser_audio() as observe:
            socket.send_json({"type": "music_subscribe", "session_id": str(session), "player_id": str(player)})
            assert app.bound.wait(2) and AccessScope("music_subscribe", session, player_id=player) in scopes

            def dispatch(command):
                result = web.post("/api/v2/music/control", headers=headers, json={
                    "request_id": str(uuid4()), "session_id": str(session), "command": command,
                })
                assert result.status_code == 202, result.text
                assert result.json()["status"] == "pending"
                return result.json()

            selected = dispatch({"action": "select", "track_id": "song_demo"})
            assert web.get("/api/v2/music/state", params=params, headers=headers).json()["status"] == "idle"
            asset_path = "/api/v2/music/assets/" + selected["track"]["asset"]["asset_id"]
            asset = web.get(asset_path, params=params, headers=headers)
            assert asset.status_code == 200 and asset.content.startswith(b"RIFF")
            assert web.get(asset_path, params={"session_id": str(uuid4())}, headers=headers).status_code == 403

            loaded = observe("load", clip=b64encode(asset.content).decode("ascii"))
            socket.send_json(receipt(selected, "loaded", 0, **loaded))
            assert media_event(socket)["status"] == "ready"
            playing = dispatch({"action": "play"})
            started = observe("play")
            socket.send_json(receipt(playing, "started", 1, **started))
            active = media_event(socket)
            assert active["revision"] == 2 and active["status"] == "playing"
            playback_id = UUID(selected["target"]["playback_id"])
            assert AccessScope("music_receipt", session, playback_id, player) in scopes

            pause = dispatch({"action": "pause"})
            socket.send_json(receipt(pause, "error", 2, error={
                "code": "playback_error", "message": "synthetic player detail",
            }))
            try:
                error_event = media_event(socket)
            except WebSocketDisconnect as exc:
                assert exc.code == 1008
                FINDINGS.append("A music WebSocket closed 1008 after B accepted and sanitized an error receipt.")
            else:
                assert error_event["status"] == "error"
            error = web.get("/api/v2/music/state", params=params, headers=headers).json()
            assert error["status"] == "error" and error["revision"] == 3
            assert "synthetic player detail" not in str(error)

    print("PASS AccessScope player binding, authorized WAV, pending then trusted Chromium loaded/started via A WebSocket.")


def check_expired_history_transport():
    app = Harness()
    with app.client(raise_server_exceptions=False) as web:
        before = web.get("/api/v2/vehicle/state").json()

        async def fill_history():
            guard = DriveGuardV2(app.vehicle, app.registry, profile=app.profile, session_id=uuid4())
            for _ in range(HISTORY_CAPACITY + 1):
                write = plan(("set_defog", {"enabled": True})).steps[0].call
                result = await guard.execute(AuthorizedCall(
                    proposal=write, permissions=frozenset({Permission.VEHICLE_CONTROL}),
                    expected_vehicle=(await app.vehicle.snapshot()).cursor,
                ), app.profile)
                assert result.status == "succeeded"
            expired = VehicleCursor(stream_id=before["stream_id"], version=0)
            try:
                await app.vehicle.history(expired, 1)
            except ServiceError as exc:
                assert exc.code == ErrorCode.HISTORY_CURSOR_EXPIRED
            else:
                raise AssertionError("Expected the bounded history to expire the initial cursor")

        web.portal.call(fill_history)
        response = web.get("/api/v2/vehicle/history", params={"stream_id": before["stream_id"], "after_version": 0})
        if response.status_code == 500:
            FINDINGS.append("A history endpoint returned HTTP 500 for a cursor rejected by B as history_cursor_expired.")
        else:
            assert response.status_code == 409 and response.json()["code"] == "history_cursor_expired"
        print(f"PASS bounded history eviction; A API response for expired cursor observed as HTTP {response.status_code}.")


if __name__ == "__main__":
    check_vehicle_authority_and_history()
    check_lock_rechecks_and_uncertain_write()
    check_access_scope_and_model_catalog()
    check_travel_and_sandbox_isolation()
    check_music_boundary_and_receipts()
    check_expired_history_transport()
    for finding in FINDINGS:
        print("FINDING", finding)
    print(f"RESULT 6 A+B scenario groups executed; {len(FINDINGS)} separate A integration findings.")
