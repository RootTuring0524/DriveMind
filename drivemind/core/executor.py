"""Ordered execution with typed weather conditions and failure isolation."""

import asyncio
from uuid import UUID

import httpx
from pydantic import ValidationError

from drivemind.contracts import Fault, Outcome, Plan, ToolResult, ViewEntry
from .registry import Registry, ToolFailure
from .state import Session, ToolContext


class Executor:
    def __init__(self, registry: Registry, timeout_s: float):
        self.registry = registry
        self.timeout_s = timeout_s

    async def execute(self, plan: Plan, session: Session, turn_id: UUID, speaker: str,
                      fault: Fault | None, *, ui_target: ViewEntry | None = None) -> tuple[Outcome, ...]:
        prior: dict[str, Outcome] = {}
        for step in plan.steps:
            values = {"step_id": step.id, "tool": step.tool, "arguments": step.arguments}
            reason = self.skip_reason(step, prior)
            if reason:
                outcome = Outcome(**values, status="skipped", code=reason)
            else:
                outcome = await self.dispatch(step, values, session, turn_id, speaker, fault, ui_target)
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

    async def dispatch(self, step, values, session, turn_id, speaker, fault, ui_target) -> Outcome:
        tool = self.registry.get(step.tool)
        if tool is None:
            return Outcome(**values, status="failed", code="tool_unavailable")
        try:
            parameters = tool.parameters.model_validate(step.arguments)
        except ValidationError:
            return Outcome(**values, status="failed", code="invalid_arguments")
        if fault and fault.kind == "tool_failure" and fault.tool == step.tool:
            return Outcome(**values, status="failed", injected=True, code="tool_failure")
        context = ToolContext(session, turn_id, step.id, step.tool, speaker, ui_target)
        try:
            async with asyncio.timeout(self.timeout_s):
                result = ToolResult.model_validate(await tool.run(context, parameters))
            context.commit()
        except (TimeoutError, httpx.TimeoutException):
            return Outcome(**values, status="failed", invoked=True, code="tool_timeout")
        except ToolFailure as exc:
            return Outcome(**values, status="failed", invoked=True, code=str(exc))
        except Exception:
            return Outcome(**values, status="failed", invoked=True, code="tool_error")
        return Outcome(**values, status="succeeded", invoked=True, result=result)
