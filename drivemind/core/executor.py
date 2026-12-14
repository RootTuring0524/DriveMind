"""Ordered execution with typed weather conditions and failure isolation."""

import asyncio
from collections.abc import Callable
from copy import deepcopy
from datetime import UTC, datetime
from uuid import UUID

import httpx
from pydantic import ValidationError

from drivemind.contracts import Fault, Outcome, Plan, Step, ToolResult, ViewEntry
from .policy import write_signature
from .registry import Registry, ToolFailure
from .result_refs import ITEM_TARGETS, resolve_item
from .state import Session, ToolContext
from .turn_control import TurnCancelled, until_cancelled


class Executor:
    def __init__(self, registry: Registry, timeout_s: float,
                 parked: Callable[[Session], bool] | None = None):
        self.registry = registry
        self.timeout_s = timeout_s
        self.parked = parked

    def is_write(self, name: str) -> bool:
        tool = self.registry.get(name)
        return bool(tool and tool.policy.fields)

    async def execute(self, plan: Plan, session: Session, turn_id: UUID, speaker: str,
                      fault: Fault | None, *, grant: Plan | None = None,
                      ui_target: ViewEntry | None = None,
                      saved: dict[str, Outcome] | None = None,
                      confirmed: str | None = None,
                      deadline: float | None = None,
                      cancel: asyncio.Event | None = None,
                      propose: Callable[[Step, dict[str, Outcome]], str] | None = None) -> tuple[Outcome, ...]:
        # Preserve detached component simulations without publishing ungranted writes.
        if grant is None and not session.managed:
            session = session.draft()

        allowed = (write_signature(plan, self.is_write) == write_signature(grant, self.is_write) if grant is not None
                   else not session.managed)
        prior: dict[str, Outcome] = {}
        waiting = False
        for step in plan.steps:
            if saved and step.id in saved:
                prior[step.id] = saved[step.id]
                continue
            values = {"step_id": step.id, "tool": step.tool, "arguments": step.arguments}
            reason = "turn_cancelled" if cancel and cancel.is_set() else self.skip_reason(step, prior)
            if reason:
                outcome = Outcome(**values, status="skipped", code=reason)
            else:
                outcome = await self._dispatch(
                    allowed or step.id == confirmed, step, values, session, turn_id,
                    speaker, fault, ui_target, prior, propose, waiting, deadline, cancel,
                )
            waiting |= outcome.code in {"confirmation_required", "awaiting_confirmation"}
            prior[step.id] = outcome
        return tuple(prior.values())

    @staticmethod
    def skip_reason(step, prior: dict[str, Outcome]) -> str | None:
        dependencies = [prior[key] for key in step.requires]
        if any(item.status != "succeeded" and item.code not in {"confirmation_required", "awaiting_confirmation"}
               for item in dependencies):
            return "dependency_failed"
        if any(item.code in {"confirmation_required", "awaiting_confirmation"} for item in dependencies):
            return "awaiting_confirmation"
        if step.condition is None:
            return None
        upstream = prior[step.condition.step_id]
        value = upstream.result
        if (upstream.status != "succeeded" or value is None or value.degraded
                or value.source == "cache" or value.weather in (None, "unknown")):
            return "condition_unknown"
        provenance = value.provenance
        if provenance:
            now = datetime.now(UTC)
            if ((provenance.observed_at and provenance.observed_at > now)
                    or (provenance.valid_until and provenance.valid_until <= now)):
                return "condition_unknown"
        matches = value.weather == step.condition.is_weather
        return None if matches != step.condition.negate else "condition_false"

    async def _dispatch(self, allowed, step, values, session, turn_id, speaker, fault, ui_target, prior, propose, waiting, deadline, cancel) -> Outcome:
        remaining = self.timeout_s
        if deadline is not None:
            remaining = min(remaining, deadline - asyncio.get_running_loop().time())
        if remaining <= 0:
            return Outcome(**values, status="skipped", code="turn_timeout")
        tool = self.registry.get(step.tool)
        if tool is None:
            return Outcome(**values, status="failed", code="tool_unavailable")
        arguments = step.arguments
        ref_argument = ITEM_TARGETS.get(step.tool, "item_id")
        if isinstance(arguments.get(ref_argument), dict):
            resolved = None if tool.policy.fields else resolve_item(step, prior)
            if resolved is None:
                return Outcome(**values, status="skipped", code="result_reference_unavailable")
            arguments = {**arguments, ref_argument: resolved.item.id}
            values = {**values, "arguments": arguments}
            ui_target = resolved
        try:
            parameters = tool.parameters.model_validate(arguments)
        except ValidationError:
            return Outcome(**values, status="failed", code="invalid_arguments")
        if tool.policy.fields:
            if access := tool.write_access:
                if speaker not in access.speakers:
                    return Outcome(**values, status="failed", code="permission_denied")
                if access.parked_only and (not self.parked or not self.parked(session)):
                    return Outcome(**values, status="failed", code="parked_state_required")
            if waiting:
                return Outcome(**values, status="skipped", code="awaiting_confirmation")
            if not allowed:
                code = propose(step, prior) if propose else "permission_denied"
                status = "skipped" if code == "confirmation_required" else "failed"
                return Outcome(**values, status=status, code=code)
        if fault and fault.kind == "tool_failure" and fault.tool == step.tool:
            return Outcome(**values, status="failed", injected=True, code="tool_failure")
        isolated = Session(vehicle=session.vehicle, operations=session.operations.copy(),
                           reversals=session.reversals.copy(), navigation=session.navigation)
        context = ToolContext(isolated, turn_id, step.id, step.tool, speaker, deepcopy(ui_target))
        try:
            async with asyncio.timeout(remaining):
                result = ToolResult.model_validate(await until_cancelled(tool.run(context, parameters), cancel))
            if cancel and cancel.is_set():
                raise TurnCancelled
            if deadline is not None and asyncio.get_running_loop().time() >= deadline:
                return Outcome(**values, status="failed", invoked=True, code="turn_timeout")
            result = ToolResult.model_validate(result.model_dump())
            if tool.write_access and tool.write_access.parked_only and not self.parked(session):
                return Outcome(**values, status="failed", invoked=True, code="parked_state_required")
            context.commit_to(session, tool.policy.fields)
        except TurnCancelled:
            return Outcome(**values, status="failed", invoked=True, code="turn_cancelled")
        except (TimeoutError, httpx.TimeoutException):
            return Outcome(**values, status="failed", invoked=True, code="tool_timeout")
        except ToolFailure as exc:
            return Outcome(**values, status="failed", invoked=True, code=str(exc))
        except Exception:
            return Outcome(**values, status="failed", invoked=True, code="tool_error")
        return Outcome(**values, status="succeeded", invoked=True, result=result)
