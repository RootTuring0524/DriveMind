import asyncio
from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from backend.security.secure_executor_v2 import DriveGuardV2
from backend.services.errors import ServiceError
from backend.services.maps import TravelServices
from backend.services.music import MusicService
from backend.services.music_catalog import SyntheticMusicProvider
from backend.simulator.state_store import Simulator
from backend.tools.registry_v2 import Step2Registry
from contracts.v2.core import ErrorCode, EvaluationSandbox, ExecutionProfile
from contracts.v2.music import MusicSubscribe
from contracts.v2.schemas import ToolFailureFault
from contracts.v2.tools import AuthorizedCall, CATALOG, ToolCall

pytestmark = [pytest.mark.anyio, pytest.mark.parametrize("anyio_backend", ["asyncio"])]
DEV = ExecutionProfile(mode="dev", domain_profile="base3", model_backend="mock",
                       business_backend="fixture", map_tiles="synthetic")
LIVE = ExecutionProfile(mode="live", domain_profile="base3", model_backend="real",
                        business_backend="authorized", map_tiles="authorized")
TOOL_CALL = TypeAdapter(ToolCall)


def proposal(name, **arguments):
    return TOOL_CALL.validate_python({"call_id": uuid4(), "name": name, "arguments": arguments})


def authorize(call, expected=None):
    return AuthorizedCall(
        proposal=call, permissions=frozenset({CATALOG[call.name].permission}), expected_vehicle=expected,
    )


async def test_v2_guard_enforces_permissions_modes_and_actual_registry():
    simulator = Simulator()
    session = uuid4()
    guard = DriveGuardV2(simulator, Step2Registry(), session_id=session, profile=DEV)
    valid = authorize(proposal("set_defog", enabled=True))
    forged = AuthorizedCall.model_construct(proposal=valid.proposal, permissions=frozenset())
    future = authorize(proposal("set_window", open_percent=20))
    before = await simulator.snapshot()
    with pytest.raises(ValueError):
        DriveGuardV2(simulator, Step2Registry(), session_id=session, profile=LIVE)
    for call, profile in ((valid, LIVE), (forged, DEV), (future, DEV)):
        outcome = await guard.execute(call, profile)
        assert outcome.status == "denied" and not outcome.attempted
        assert outcome.error.code == ErrorCode.PERMISSION_DENIED
    assert await simulator.snapshot() == before


async def test_strict_call_cannot_set_version_or_authority_and_guard_revalidates_constructed_arguments():
    with pytest.raises(ValidationError):
        proposal("set_defog", enabled="true")
    with pytest.raises(ValidationError):
        proposal("set_defog", enabled=True, permissions=["vehicle:control"])
    valid = authorize(proposal("set_defog", enabled=True))
    broken_arguments = valid.proposal.arguments.model_copy(update={"enabled": 1})
    invalid = valid.model_copy(update={"proposal": valid.proposal.model_copy(update={"arguments": broken_arguments})})
    simulator = Simulator()
    guard = DriveGuardV2(simulator, Step2Registry(), session_id=uuid4(), profile=DEV)
    outcome = await guard.execute(invalid, DEV)
    assert outcome.status == "denied" and not outcome.attempted
    assert (await simulator.snapshot()).version == 0


async def test_network_wait_is_not_under_the_vehicle_lock_and_external_error_is_sanitized(monkeypatch):
    entered, release = asyncio.Event(), asyncio.Event()

    async def fail_after_wait(*args, **kwargs):
        entered.set()
        await release.wait()
        raise RuntimeError("untrusted-provider-response-with-token")

    travel = TravelServices()
    monkeypatch.setattr(travel, "execute", fail_after_wait)
    simulator = Simulator()
    guard = DriveGuardV2(simulator, Step2Registry(travel=travel), session_id=uuid4(), profile=DEV)
    weather = authorize(proposal("get_weather", location={"kind": "manual_origin"}))
    task = asyncio.create_task(guard.execute(weather, DEV))
    try:
        await asyncio.wait_for(entered.wait(), 1)
        change = await asyncio.wait_for(guard.execute(authorize(proposal("set_defog", enabled=True)), DEV), 1)
        assert change.result.state.defog_on
    finally:
        release.set()
    failed = await task
    assert failed.status == "failed" and failed.write_effect == "none"
    assert "untrusted-provider-response" not in failed.model_dump_json()
    assert (await simulator.snapshot()).version == 1


async def test_fault_is_scoped_to_provisioned_sandbox_and_only_the_selected_tool():
    session = uuid4()
    sandbox = EvaluationSandbox(sandbox_id=uuid4(), session_id=session)
    fault = ToolFailureFault(kind="tool_failure", tool_id="set_defog")
    registry = Step2Registry()
    for simulator, profile, selected_session in (
        (Simulator(), DEV, session),
        (Simulator(testing=True), DEV, uuid4()),
        (Simulator(testing=True), LIVE, session),
    ):
        with pytest.raises(ValueError):
            DriveGuardV2(simulator, registry, session_id=selected_session, profile=profile, sandbox=sandbox, fault=fault)

    normal = Simulator()
    isolated = Simulator(testing=True)
    guard = DriveGuardV2(isolated, registry, session_id=session, profile=DEV, sandbox=sandbox, fault=fault)
    succeeded = await guard.execute(authorize(proposal("set_air_conditioning", enabled=False)), DEV)
    rejected = await guard.execute(authorize(proposal("set_defog", enabled=True)), DEV)
    assert succeeded.status == "succeeded"
    assert rejected.status == "failed" and rejected.error.code == ErrorCode.TOOL_FAILURE
    assert rejected.write_effect == "none" and await isolated.snapshot() == succeeded.result.state
    assert (await normal.snapshot()).version == 0


async def test_media_control_dispatch_pending_no_cross_session_and_no_retry_on_unknown(monkeypatch):
    music = MusicService(SyntheticMusicProvider())
    registry = Step2Registry(fixture_music=music)
    simulator = Simulator()
    session = uuid4()
    guard = DriveGuardV2(simulator, registry, session_id=session, profile=DEV)
    await music.bind_player(MusicSubscribe(type="music_subscribe", session_id=session, player_id=uuid4()))
    call = authorize(proposal("control_music", action="select", track_id="song_demo"))
    result = await guard.execute(call, DEV)
    assert result.status == "succeeded" and result.result.status == "pending"
    assert result.result.session_id == session
    state = await guard.execute(authorize(proposal("get_music_state")), DEV)
    assert state.result.state.status == "idle"
    assert (await simulator.snapshot()).version == 0

    attempts = 0

    async def uncertain(request):
        nonlocal attempts
        attempts += 1
        raise ServiceError(ErrorCode.WRITE_OUTCOME_UNKNOWN)

    monkeypatch.setattr(music, "dispatch", uncertain)
    outcome = await guard.execute(authorize(proposal("control_music", action="play")), DEV)
    assert outcome.status == "failed" and outcome.write_effect == "unknown"
    assert outcome.error.code == ErrorCode.WRITE_OUTCOME_UNKNOWN and attempts == 1


async def test_expected_vehicle_is_rechecked_under_lock_and_only_one_competing_write_commits():
    simulator = Simulator()
    guard = DriveGuardV2(simulator, Step2Registry(), session_id=uuid4(), profile=DEV)
    before = await simulator.snapshot()
    calls = (
        authorize(proposal("set_driver_temperature", delta_c=2), before.cursor),
        authorize(proposal("set_defog", enabled=True), before.cursor),
    )
    outcomes = await asyncio.gather(*(guard.execute(call, DEV) for call in calls))
    assert sorted(result.status for result in outcomes) == ["denied", "succeeded"]
    rejected = next(result for result in outcomes if result.status == "denied")
    assert rejected.error.code == ErrorCode.STATE_VERSION_CONFLICT and not rejected.attempted
    page = await simulator.history(before.cursor, 10)
    assert page.state.version == before.version + 1 and len(page.operations) == 1


async def test_travel_guard_keeps_fixture_results_and_live_provenance_distinct(monkeypatch):
    from contracts.v2.core import ServiceGrant

    travel = TravelServices()
    weather = authorize(proposal("get_weather", location={"kind": "address", "text": "测试起点"}))
    guard = DriveGuardV2(Simulator(), Step2Registry(travel=travel), session_id=uuid4(), profile=DEV)
    fixture = await guard.execute(weather, DEV)
    assert fixture.status == "succeeded" and fixture.result.provenance.source == "fixture"
    assert fixture.result.provenance.fixture_id == "step2_travel_v1"

    live_travel = TravelServices(transport=object(), api_key="configured-for-isolated-test")
    grant = ServiceGrant(provider="amap", https_hosts=("restapi.amap.com",))
    live_registry = Step2Registry(travel=live_travel, amap_grant=grant)
    live_guard = DriveGuardV2(Simulator(), live_registry, session_id=uuid4(), profile=LIVE)

    async def wrong_source(*args, **kwargs):
        return fixture.result

    monkeypatch.setattr(live_travel, "execute", wrong_source)
    outcome = await live_guard.execute(weather, LIVE)
    assert outcome.status == "failed" and outcome.error.code == ErrorCode.TOOL_FAILURE
