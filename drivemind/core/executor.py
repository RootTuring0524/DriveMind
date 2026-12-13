"""Ordered execution with typed weather conditions and failure isolation."""

import asyncio
from copy import deepcopy
from uuid import UUID

import httpx
from pydantic import ValidationError

from drivemind.contracts import Fault, Outcome, Plan, ToolResult, ViewEntry
from .policy import write_signature
from .registry import Registry, ToolFailure
from .state import Session, ToolContext


class Executor:
    def __init__(self, registry: Registry, timeout_s: float):
        self.registry = registry
        self.timeout_s = timeout_s

    async def execute(self, plan: Plan, session: Session, turn_id: UUID, speaker: str,
                      fault: Fault | None, *, grant: Plan | None = None,
                      ui_target: ViewEntry | None = None) -> tuple[Outcome, ...]:
        # Preserve detached component simulations without publishing ungranted writes.
        if grant is None and not session.managed:
            session = session.draft()

        allowed = (write_signature(plan) == write_signature(grant) if grant is not None
                   else not session.managed)
        prior: dict[str, Outcome] = {}
        for step in plan.steps:
            values = {"step_id": step.id, "tool": step.tool, "arguments": step.arguments}
            reason = self.skip_reason(step, prior)
            if reason:
                outcome = Outcome(**values, status="skipped", code=reason)
            else:
                outcome = await self._dispatch(allowed, step, values, session, turn_id, speaker, fault, ui_target)
            prior[step.id] = outcome
        return tuple(prior.values())

    @staticmethod
    def skip_reason(step, prior: dict[str, Outcome]) -> str | None:
        if any(prior[key].status != "succeeded" for key in step.requires):
            return "dependency_failed"
        if step.condition is None:
            return None
        upstream = prior[step.condition.step_id]
        value = upstream.result
        if upstream.status != "succeeded" or value is None or value.degraded or value.weather in (None, "unknown"):
            return "condition_unknown"
        matches = value.weather == step.condition.is_weather
        return None if matches != step.condition.negate else "condition_false"

    async def _dispatch(self, allowed, step, values, session, turn_id, speaker, fault, ui_target) -> Outcome:
        tool = self.registry.get(step.tool)
        if tool is None:
            return Outcome(**values, status="failed", code="tool_unavailable")
        try:
            parameters = tool.parameters.model_validate(step.arguments)
        except ValidationError:
            return Outcome(**values, status="failed", code="invalid_arguments")
        if tool.policy.fields and not allowed:
            return Outcome(**values, status="failed", code="permission_denied")
        if fault and fault.kind == "tool_failure" and fault.tool == step.tool:
            return Outcome(**values, status="failed", injected=True, code="tool_failure")
        isolated = Session(vehicle=session.vehicle, operations=session.operations.copy(),
                           reversals=session.reversals.copy())
        context = ToolContext(isolated, turn_id, step.id, step.tool, speaker, deepcopy(ui_target))
        try:
            async with asyncio.timeout(self.timeout_s):
                result = ToolResult.model_validate(await tool.run(context, parameters))
            result = ToolResult.model_validate(result.model_dump())
            context.commit_to(session, tool.policy.fields)
        except (TimeoutError, httpx.TimeoutException):
            return Outcome(**values, status="failed", invoked=True, code="tool_timeout")
        except ToolFailure as exc:
            return Outcome(**values, status="failed", invoked=True, code=str(exc))
        except Exception:
            return Outcome(**values, status="failed", invoked=True, code="tool_error")
        return Outcome(**values, status="succeeded", invoked=True, result=result)
