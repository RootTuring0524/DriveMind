import asyncio
from dataclasses import dataclass
from operator import eq, ge, gt, le, lt, ne
from time import perf_counter
from uuid import UUID

from pydantic import TypeAdapter

from backend.context.v2 import RESTORABLE_SETTINGS
from backend.providers.v2 import TurnEvidence
from contracts.v2.core import ErrorCode, ErrorDetail, ExecutionProfile, RunMode
from contracts.v2.interfaces import SecureExecutor, VehicleStateReader
from contracts.v2.music import MusicDispatch, MusicStateResult
from contracts.v2.places import PlaceResolution
from contracts.v2.results import VehicleResult, WeatherCondition
from contracts.v2.tools import (
    CATALOG, AuthorizedCall, ExecutionPlan, ExecutionReport, Permission, PlanStep,
    SideEffect, ToolCall, ToolDenied, ToolFailed, ToolOutcome,
    ToolSkipped, ToolSucceeded, WeatherConditionPredicate,
)
from contracts.v2.vehicle import VehicleCursor, VehicleHistory, VehicleOperation, VehicleSnapshot

OUTCOME = TypeAdapter(ToolOutcome)
COMPARISONS = {"eq": eq, "ne": ne, "lt": lt, "lte": le, "gt": gt, "gte": ge}


@dataclass(frozen=True, slots=True)
class ExecutionBindings:
    executor: SecureExecutor
    vehicle: VehicleStateReader | None = None


@dataclass(frozen=True, slots=True)
class Scheduled:
    steps: tuple[PlanStep, ...]
    outcomes: tuple[ToolOutcome, ...]
    operations: tuple[VehicleOperation, ...]
    interruption: ErrorCode | None


def _dependency_unavailable(outcome: ToolOutcome) -> bool:
    return not isinstance(outcome, ToolSucceeded) or (
        isinstance(outcome.result, PlaceResolution) and outcome.result.status != "resolved"
    )


def _skip(step: PlanStep, prior: dict[UUID, ToolOutcome], stopped: bool) -> str | None:
    if stopped or any(_dependency_unavailable(prior[key]) for key in step.depends_on):
        return "dependency_failed"
    condition = step.condition
    if condition is None:
        return None
    source = prior[condition.source_call_id].result
    if isinstance(condition, WeatherConditionPredicate):
        if source.condition == WeatherCondition.UNKNOWN:
            return "dependency_failed"
        value = source.condition
    else:
        value = source.temperature_c
    return None if COMPARISONS[condition.operator](value, condition.value) else "condition_false"


def _verify_sources(result, mode: RunMode) -> None:
    # Source validation is defense in depth; the business adapter must enforce network policy before I/O.
    if isinstance(result, dict):
        if mode != RunMode.LIVE and result.get("source") == "live" and "provider" in result and "observed_at" in result:
            raise ValueError("Live business data is invalid in a fixture mode.")
        for child in result.values():
            _verify_sources(child, mode)
    elif isinstance(result, list):
        for child in result:
            _verify_sources(child, mode)


def _verified(
    call: ToolCall, outcome: ToolOutcome, cursor: VehicleCursor | None, profile: ExecutionProfile, session_id: UUID,
    restore_from: VehicleOperation | None,
) -> ToolOutcome:
    value = OUTCOME.validate_python(outcome.model_dump(mode="json", warnings="error"))
    if isinstance(value, ToolSkipped):
        raise ValueError("Only the runtime skips a frozen plan step.")
    ExecutionReport(plan=ExecutionPlan(steps=(PlanStep(call=call),)), outcomes=(value,))
    if isinstance(value, ToolSucceeded):
        result = value.result
        _verify_sources(result.model_dump(mode="json"), profile.mode)
        if cursor is not None and (
            not isinstance(result, VehicleResult) or result.state.stream_id != cursor.stream_id
            or result.state.version != cursor.version + 1
        ):
            raise ValueError("The write did not confirm the guarded vehicle version.")
        if restore_from is not None:
            field, _ = RESTORABLE_SETTINGS[call.name]
            if getattr(result.state, field) != getattr(restore_from.before, field):
                raise ValueError("The write did not confirm the requested historical value.")
        if isinstance(result, MusicDispatch) and result.session_id != session_id:
            raise ValueError("The music dispatch does not belong to this session.")
        if isinstance(result, MusicStateResult) and result.state.session_id != session_id:
            raise ValueError("The music state does not belong to this session.")
    return value


def _fault(call: ToolCall, code: ErrorCode, *, uncertain: bool = False) -> ToolFailed:
    return ToolFailed(status="failed", attempted=True, call_id=call.call_id, write_effect="unknown" if uncertain else "none",
                      error=ErrorDetail(code=code, message="工具结果未确认，后续相关操作已停止。"))


async def _operation(
    bindings: ExecutionBindings, call: ToolCall, outcome: ToolSucceeded, deadline: float,
) -> VehicleOperation | None:
    result = outcome.result
    if bindings.vehicle is None or not isinstance(result, VehicleResult) or result.state.version == 0:
        return None
    after = result.state
    try:
        async with asyncio.timeout_at(deadline):
            previous = VehicleCursor(stream_id=after.stream_id, version=after.version - 1)
            answer = await bindings.vehicle.history(previous, 1)
            history = VehicleHistory.model_validate(answer.model_dump(warnings="error"))
        if history.after == previous and len(history.operations) == 1:
            operation = history.operations[0]
            if operation.call_id == call.call_id and operation.tool_id == call.name and operation.after == after:
                return operation
    except Exception:
        return None
    return None


def _denied(call: ToolCall, code: ErrorCode, message: str) -> ToolDenied:
    return ToolDenied(status="denied", attempted=False, call_id=call.call_id,
                      error=ErrorDetail(code=code, message=message))


async def _snapshot(reader: VehicleStateReader | None) -> VehicleSnapshot | None:
    if reader is None:
        return None
    snapshot = await reader.snapshot()
    return VehicleSnapshot.model_validate(snapshot.model_dump(warnings="error"))


def _matches_restore(snapshot: VehicleSnapshot, operation: VehicleOperation) -> bool:
    field, _ = RESTORABLE_SETTINGS[operation.tool_id]
    return (
        snapshot.stream_id == operation.after.stream_id and snapshot.version >= operation.after.version
        and getattr(snapshot, field) == getattr(operation.after, field)
    )


async def schedule(
    plan: ExecutionPlan, bindings: ExecutionBindings, profile: ExecutionProfile, *, permissions: frozenset[Permission],
    deadline: float, session_id: UUID, evidence: TurnEvidence, fault_tool: str | None = None,
    restore_from: VehicleOperation | None = None,
) -> Scheduled:
    prior = {}
    reported = []
    operations = []
    stopped = False
    interruption = None
    loop = asyncio.get_running_loop()
    for step in plan.steps:
        call = step.call
        skip = _skip(step, prior, stopped)
        if skip is not None:
            outcome = ToolSkipped(status=skip, attempted=False, call_id=call.call_id)
        else:
            if loop.time() >= deadline:
                interruption = ErrorCode.BUDGET_EXCEEDED
                break
            started = perf_counter()
            definition = CATALOG[call.name]
            if definition.permission not in permissions:
                outcome = _denied(call, ErrorCode.PERMISSION_DENIED, "该操作未获授权。")
            else:
                state = None
                vehicle_write = definition.side_effect == SideEffect.VEHICLE_WRITE
                if vehicle_write:
                    try:
                        async with asyncio.timeout_at(deadline):
                            state = await _snapshot(bindings.vehicle)
                    except TimeoutError:
                        interruption = ErrorCode.BUDGET_EXCEEDED
                        break
                    except Exception:
                        # No submission took place. The frozen denial describes the missing version binding.
                        pass
                if vehicle_write and state is None:
                    outcome = _denied(call, ErrorCode.STATE_VERSION_CONFLICT, "无法确认权威车辆版本，车辆写入未执行。")
                elif restore_from is not None and (state is None or not _matches_restore(state, restore_from)):
                    outcome = _denied(call, ErrorCode.STATE_VERSION_CONFLICT, "车辆状态已变化，请确认要恢复的设置。")
                else:
                    if loop.time() >= deadline:
                        interruption = ErrorCode.BUDGET_EXCEEDED
                        break
                    cursor = state.cursor if state is not None else None
                    guarded = AuthorizedCall(proposal=call, permissions=permissions, expected_vehicle=cursor)
                    try:
                        async with asyncio.timeout_at(deadline):
                            if call.name == fault_tool:
                                outcome = _fault(call, ErrorCode.TOOL_FAILURE)
                            else:
                                outcome = _verified(call, await bindings.executor.execute(guarded, profile),
                                                    cursor, profile, session_id, restore_from)
                    except Exception:
                        uncertain = definition.side_effect in {SideEffect.VEHICLE_WRITE, SideEffect.MEDIA_CONTROL}
                        outcome = _fault(call, ErrorCode.WRITE_OUTCOME_UNKNOWN if uncertain else ErrorCode.TOOL_FAILURE,
                                         uncertain=uncertain)
            evidence.add_trace("tool", started, call_id=call.call_id,
                               error_code=outcome.error.code if isinstance(outcome, (ToolDenied, ToolFailed)) else None)
            if isinstance(outcome, ToolSucceeded) and definition.side_effect == SideEffect.VEHICLE_WRITE:
                if operation := await _operation(bindings, call, outcome, deadline):
                    operations.append(operation)
        prior[call.call_id] = outcome
        reported.append(step)
        stopped = stopped or isinstance(outcome, (ToolDenied, ToolFailed))
    return Scheduled(tuple(reported), tuple(prior.values()), tuple(operations), interruption)
