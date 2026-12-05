"""Restore prior simulated values by replaying committed, per-field changes."""

from typing import Literal

from drivemind.contracts import Domain, ToolResult, Wire
from .registry import Registry, Tool, ToolFailure
from .state import ToolContext

LABELS = {"temperature_c": "主驾温度", "volume": "音量", "climate": "空调模式", "playing": "模拟播放"}


class Recovery(Wire):
    action: Literal["undo", "redo"]
    field: Literal["temperature_c", "volume", "climate", "playing"] | None = None


async def recover(context: ToolContext, args: Recovery) -> ToolResult:
    operations = context.session.operations
    reversals = {(change.turn_id, change.step_id): (original, redo)
                 for change, original, redo in context.session.reversals}
    fields = (args.field,) if args.field is not None else LABELS
    active = {field: [] for field in fields}
    undone = {field: [] for field in fields}
    order = {(operation.turn_id, operation.step_id): index for index, operation in enumerate(operations)}

    last_undo = {}
    for index, change in enumerate(operations):
        reversal = reversals.get((change.turn_id, change.step_id))
        for field in fields:
            if getattr(change.before, field) == getattr(change.after, field):
                continue
            if reversal is None:
                active[field].append(change)
                undone[field].clear()
            else:
                original, redo = reversal
                if not redo:
                    last_undo[(original.turn_id, original.step_id)] = index
                source, destination = (undone, active) if redo else (active, undone)
                if source[field] and source[field][-1] == original:
                    source[field].pop()
                    destination[field].append(original)

    candidates = undone if args.action == "redo" else active
    heads = [stack[-1] for stack in candidates.values() if stack]
    if not heads:
        raise ToolFailure("no_recoverable_operation")
    rank = last_undo if args.action == "redo" else order
    target = max(heads, key=lambda change: rank[(change.turn_id, change.step_id)])
    if target.speaker != context.speaker:
        raise ToolFailure("recovery_speaker_mismatch")

    changes = {}
    for field, stack in candidates.items():
        if stack and stack[-1] == target:
            redo = args.action == "redo"
            expected, desired = (target.before, target.after) if redo else (target.after, target.before)
            if getattr(expected, field) != getattr(context.vehicle, field):
                raise ToolFailure("no_recoverable_operation")
            changes[field] = getattr(desired, field)
    context.restore_vehicle(target, args.action == "redo", **changes)
    label = "、".join(LABELS[field] for field in changes)
    return ToolResult(source="simulator", title="模拟车控恢复",
                      text=f"已{'重做' if args.action == 'redo' else '撤销'}{label}变更")


def register_recovery(registry: Registry) -> None:
    registry.register(Tool(
        "vehicle_recovery", Domain.VEHICLE,
        "Undo or redo a previous simulated change by the current speaker. Optional field restricts scope.",
        Recovery, recover,
    ))
