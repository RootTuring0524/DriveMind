import asyncio
import json
from datetime import timedelta
from uuid import uuid4

import pytest

from backend.agent.runtime_v2 import Principal
from backend.agent.scheduling_v2 import ExecutionBindings, schedule
from backend.providers.v2 import ProviderFailure, TurnEvidence
from contracts.v2.context import ActorRole
from contracts.v2.core import ErrorCode
from contracts.v2.tools import CATALOG, ExecutionBudget, ExecutionPlan, Permission, SideEffect
from tests.v2_support import ScriptedCompletion, VehicleDouble, assistant, chat, dev, fixture, make_runtime, now

FAN = ("set_fan_level", {"level": 3})
DRIVER_TEMP = ("set_driver_temperature", {"temperature_c": 25})
PASSENGER_TEMP = ("set_passenger_temperature", {"temperature_c": 24})


def plan_for(*calls):
    return ExecutionPlan.model_validate({"steps": [
        {"call": {"call_id": uuid4(), "name": name, "arguments": parameters}} for name, parameters in calls
    ]})


@pytest.mark.parametrize("tool", [name for name, spec in CATALOG.items() if spec.side_effect == SideEffect.VEHICLE_WRITE])
def test_each_vehicle_write_fails_closed_without_reader(tool):
    async def scenario():
        vehicle = VehicleDouble()
        before = vehicle.current
        session = uuid4()
        arguments = fixture("tool_arguments")[tool]
        evidence = TurnEvidence(uuid4())
        result = await schedule(
            plan_for((tool, arguments)), ExecutionBindings(vehicle), dev(), permissions=Principal().permissions,
            deadline=asyncio.get_running_loop().time() + 1, session_id=session, evidence=evidence,
        )
        assert result.outcomes[0].status == "denied" and not result.outcomes[0].attempted
        assert result.outcomes[0].error.code == ErrorCode.STATE_VERSION_CONFLICT
        assert vehicle.calls == vehicle.operations == []
        assert vehicle.current == before

    asyncio.run(scenario())


@pytest.mark.parametrize("problem", ["snapshot_failed", "invalid_version", "missing_snapshot"])
def test_unverified_reader_output_and_following_write_never_dispatch(problem):
    async def scenario():
        vehicle = VehicleDouble()
        before = vehicle.current
        reads = []

        async def read():
            reads.append(True)
            if problem == "snapshot_failed":
                raise OSError("synthetic read outage")
            if problem == "invalid_version":
                return before.model_copy(update={"version": -1})
            return None

        vehicle.snapshot = read
        runtime = make_runtime(ScriptedCompletion(assistant(FAN, DRIVER_TEMP), assistant()), vehicle,
                               ("set_fan_level", "set_driver_temperature"))
        response = await runtime.query(chat())
        assert [outcome.status for outcome in response.execution.outcomes] == ["denied", "dependency_failed"]
        assert all(not outcome.attempted for outcome in response.execution.outcomes)
        assert response.error.code == ErrorCode.STATE_VERSION_CONFLICT
        assert len(reads) == 1 and vehicle.calls == vehicle.operations == []
        assert vehicle.current == before

    asyncio.run(scenario())


@pytest.mark.parametrize("competition", ["version", "stream"])
def test_guard_rechecks_the_bound_snapshot_after_competing_change(competition):
    async def scenario():
        vehicle = VehicleDouble()
        previous = vehicle.current
        original = vehicle.execute

        async def competing_write(call, profile):
            assert call.expected_vehicle == previous.cursor
            change = {"version": previous.version + 1} if competition == "version" else {"stream_id": uuid4()}
            vehicle.current = vehicle.current.model_copy(update=change)
            return await original(call, profile)

        vehicle.execute = competing_write
        runtime = make_runtime(ScriptedCompletion(assistant(FAN, DRIVER_TEMP), assistant()), vehicle,
                               ("set_fan_level", "set_driver_temperature"))
        response = await runtime.query(chat())
        assert response.error.code == ErrorCode.STATE_VERSION_CONFLICT
        assert [item.status for item in response.execution.outcomes] == ["denied", "dependency_failed"]
        assert len(vehicle.calls) == 1 and not vehicle.operations
        assert vehicle.current.fan_level == previous.fan_level
        assert vehicle.current.driver_temperature_c == previous.driver_temperature_c

    asyncio.run(scenario())


@pytest.mark.parametrize("problem", ["returned_stream", "returned_version", "commit_then_disconnect"])
def test_unconfirmed_write_is_attempted_once_with_no_retry_or_history_entry(problem):
    async def scenario():
        vehicle = VehicleDouble()
        before = vehicle.current
        original = vehicle.execute

        async def unreliable(call, profile):
            result = await original(call, profile)
            if problem == "commit_then_disconnect":
                raise OSError("synthetic loss of commit response")
            state = result.result.state
            change = {"stream_id": uuid4()} if problem == "returned_stream" else {"version": state.version + 1}
            return result.model_copy(update={"result": result.result.model_copy(update={
                "state": state.model_copy(update=change),
            })})

        vehicle.execute = unreliable
        runtime = make_runtime(ScriptedCompletion(assistant(FAN, DRIVER_TEMP), assistant()), vehicle,
                               ("set_fan_level", "set_driver_temperature"))
        request = chat()
        response = await runtime.query(request)
        failed, skipped = response.execution.outcomes
        assert (failed.error.code, failed.attempted, failed.write_effect) == (ErrorCode.WRITE_OUTCOME_UNKNOWN, True, "unknown")
        assert not skipped.attempted and skipped.status == "dependency_failed"
        assert len(vehicle.calls) == len(vehicle.operations) == 1
        assert vehicle.current.version == before.version + 1
        assert vehicle.current.fan_level == 3 and vehicle.current.driver_temperature_c == before.driver_temperature_c
        assert (await runtime.context.read(request.session_id)).transitions == ()

    asyncio.run(scenario())


def test_permission_rejection_never_reads_state_or_calls_the_guard():
    async def scenario():
        vehicle = VehicleDouble()
        before = vehicle.current
        reads = []

        async def snapshot():
            reads.append(True)
            return before

        vehicle.snapshot = snapshot
        runtime = make_runtime(ScriptedCompletion(assistant(FAN, DRIVER_TEMP), assistant()), vehicle,
                               ("set_fan_level", "set_driver_temperature"))
        response = await runtime.query(chat(), principal=Principal(permissions=frozenset({Permission.VEHICLE_READ})))
        assert response.error.code == ErrorCode.PERMISSION_DENIED
        assert response.execution.outcomes[1].status == "dependency_failed"
        assert reads == vehicle.calls == vehicle.operations == []
        assert vehicle.current == before

    asyncio.run(scenario())


@pytest.mark.parametrize(("failure", "reason", "physical"), [
    ("deadline", ErrorCode.BUDGET_EXCEEDED, 1),
    ("plan_budget", ErrorCode.BUDGET_EXCEEDED, 2),
    ("provider_timeout", ErrorCode.MODEL_TIMEOUT, 2),
    ("provider_error", ErrorCode.MODEL_ERROR, 2),
    ("invalid_plan", ErrorCode.INVALID_PLAN, 2),
])
def test_interruption_keeps_committed_prefix_trace_and_incomplete_task(failure, reason, physical):
    async def scenario():
        vehicle = VehicleDouble()
        before = vehicle.current
        budget = None

        def provider_failed(_msgs, _tools):
            raise ProviderFailure(reason)

        if failure == "deadline":
            original = vehicle.snapshot

            async def wait_for_second_write():
                if vehicle.calls:
                    await asyncio.sleep(5)
                return await original()

            vehicle.snapshot = wait_for_second_write
            model = ScriptedCompletion(assistant(FAN, DRIVER_TEMP))
            budget = ExecutionBudget(max_steps=10, max_tool_calls=10, deadline_ms=250)
        elif failure == "plan_budget":
            model = ScriptedCompletion(assistant(FAN), assistant(DRIVER_TEMP))
            budget = ExecutionBudget(max_steps=1, max_tool_calls=1, deadline_ms=1000)
        elif failure == "invalid_plan":
            model = ScriptedCompletion(assistant(FAN), assistant(("set_window", {"open_percent": 1})))
        else:
            model = ScriptedCompletion(assistant(FAN), provider_failed)
        request = chat()
        runtime = make_runtime(model, vehicle, ("set_fan_level", "set_driver_temperature"), budget=budget)
        turn = await runtime.run(request, Principal())
        response = turn.response
        assert response.status == "success" and response.error is None  # Frozen 0.3.0 representation of a true prefix.
        assert "任务中断" in response.reply
        assert [step.call.name for step in response.execution.plan.steps] == ["set_fan_level"]
        assert [(outcome.status, outcome.attempted) for outcome in response.execution.outcomes] == [("succeeded", True)]
        assert len(vehicle.calls) == len(vehicle.operations) == 1
        assert vehicle.current.version == before.version + 1 and vehicle.current.fan_level == 3
        assert vehicle.current.driver_temperature_c == before.driver_temperature_c
        trace = turn.evidence.trace
        assert trace[-1].stage == "request" and trace[-1].error_code == reason
        assert [event.call_id for event in trace if event.stage == "tool"] == [vehicle.calls[0].proposal.call_id]
        assert turn.evidence.usage().llm_calls == physical
        assert (await runtime.ledger.read_turn(request.request_id)).llm_calls == physical
        assert (await runtime.context.read(request.session_id)).tasks[-1].status == "failed"

    asyncio.run(scenario())


def test_history_exposes_only_verified_same_role_values_and_restores_each_seat():
    async def scenario():
        vehicle = VehicleDouble()

        def inspect_history(messages, _tools):
            history = json.loads(messages[-1].content)["context"]["operations"]
            assert len(history) == 1
            item = history[0]
            assert item["source"] == "vehicle_history" and item["field"] == "passenger_temperature_c"
            assert item["before"]["value"] == 22 and item["after"]["value"] == 24
            assert item["stream_id"] == str(vehicle.current.stream_id) and item["recorded_at"]
            return assistant()

        model = ScriptedCompletion(assistant(DRIVER_TEMP), assistant(), assistant(PASSENGER_TEMP), assistant(), inspect_history)
        runtime = make_runtime(model, vehicle, ("set_driver_temperature", "set_passenger_temperature"))
        session = uuid4()
        driver = Principal()
        passenger = Principal(role=ActorRole.PASSENGER)
        await runtime.run(chat("主驾调整", session), driver)
        await runtime.run(chat("副驾调整", session), passenger)
        await runtime.run(chat("现在这个设置是什么", session), passenger)
        other = await runtime.run(chat("恢复到刚才的温度"), driver)
        assert other.response.status == "clarify" and other.evidence.usage().llm_calls == 0
        assert len(vehicle.calls) == 2
        restored = await runtime.run(chat("恢复到刚才的温度", session), driver)
        assert restored.response.status == "success" and restored.evidence.usage().llm_calls == 0
        assert (vehicle.current.driver_temperature_c, vehicle.current.passenger_temperature_c) == (22, 24)
        assert vehicle.calls[-1].expected_vehicle.version == 2
        passenger_restore = await runtime.run(chat("改回之前的设置", session), passenger)
        assert passenger_restore.response.status == "success" and passenger_restore.evidence.usage().llm_calls == 0
        assert (vehicle.current.driver_temperature_c, vehicle.current.passenger_temperature_c) == (22, 22)
        assert [call.proposal.name for call in vehicle.calls[-2:]] == ["set_driver_temperature", "set_passenger_temperature"]

    asyncio.run(scenario())


@pytest.mark.parametrize("condition", ["new_stream", "changed_value", "expired", "unverified_history", "ambiguous"])
def test_history_restore_does_not_guess_or_submit_a_stale_value(condition):
    async def scenario():
        vehicle = VehicleDouble()
        calls = (DRIVER_TEMP, PASSENGER_TEMP) if condition == "ambiguous" else (DRIVER_TEMP,)
        model = ScriptedCompletion(assistant(*calls), assistant())
        runtime = make_runtime(model, vehicle, ("set_driver_temperature", "set_passenger_temperature"))
        session = uuid4()
        if condition == "unverified_history":
            async def broken_history(_after, _limit):
                raise OSError("synthetic absent journal")
            vehicle.history = broken_history
        await runtime.query(chat("调整空调", session))
        if condition == "new_stream":
            vehicle.current = vehicle.current.model_copy(update={"stream_id": uuid4()})
        elif condition == "changed_value":
            vehicle.current = vehicle.current.model_copy(update={"driver_temperature_c": 26, "version": 2})
        elif condition == "expired":
            async with runtime.context.access(session) as window:
                role, transition = window.transitions[0]
                window.transitions[:] = [(role, transition.model_copy(update={"recorded_at": now() - timedelta(hours=1)}))]
        before = vehicle.current
        turn = await runtime.run(chat("恢复到刚才的温度", session), Principal())
        assert len(vehicle.calls) == len(vehicle.operations) == len(calls)
        assert vehicle.current == before and turn.evidence.usage().llm_calls == 0
        expected = ErrorCode.STATE_VERSION_CONFLICT if condition in {"new_stream", "changed_value"} else ErrorCode.CLARIFICATION_REQUIRED
        assert turn.response.error.code == expected

    asyncio.run(scenario())


def test_missing_weather_location_keeps_committed_temperature_and_global_stop():
    from contracts.v2.core import ErrorDetail
    from contracts.v2.tools import ToolFailed

    async def scenario():
        vehicle = VehicleDouble()
        original = vehicle.execute

        async def unavailable_weather(call, profile):
            if call.proposal.name == "get_weather":
                return ToolFailed(
                    status="failed", call_id=call.proposal.call_id, attempted=True, write_effect="none",
                    error=ErrorDetail(code=ErrorCode.LOCATION_UNAVAILABLE, message="No device position"),
                )
            return await original(call, profile)

        vehicle.execute = unavailable_weather
        weather = ("get_weather", {"location": {"kind": "current_location"}})
        runtime = make_runtime(
            ScriptedCompletion(assistant(DRIVER_TEMP, weather, FAN), assistant()), vehicle,
            ("set_driver_temperature", "get_weather", "set_fan_level"),
        )
        response = await runtime.query(chat())
        assert [result.status for result in response.execution.outcomes] == ["succeeded", "failed", "dependency_failed"]
        assert response.status == "partial"
        assert response.error.code == ErrorCode.LOCATION_UNAVAILABLE
        assert "温度已调至 25°C" in response.reply and "指定查询城市" in response.reply
        assert vehicle.current.driver_temperature_c == 25 and len(vehicle.operations) == 1

    asyncio.run(scenario())
