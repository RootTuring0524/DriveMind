"""Evaluation adapter: turn input -> reply, ordered real tool calls and usage.

This is the contest-facing adapter layer required by the scoring guide. It
drives exactly the same runtime as the product page (no parallel backend) and
can inject the three supported fault kinds: ``tool_failure``, ``model_timeout``
and ``model_error``. Injected faults are marked on the affected outcomes and in
the JSONL ledger, so they are distinguishable from real provider failures.

The result is a plain JSON-serialisable dict. Missing provider usage stays
``None``; a fast-path turn that really made no model attempt reports zero.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any
from uuid import UUID, uuid4

from drivemind.contracts import Fault, TurnRequest, TurnResult, ViewReference
from drivemind.core.runtime import Runtime

FAULT_KINDS = {"tool_failure", "model_timeout", "model_error"}


def make_fault(kind: str, tool: str | None = None) -> Fault:
    """Build a validated fault for the evaluation adapter."""
    if kind not in FAULT_KINDS:
        raise ValueError(f"Unknown fault kind: {kind}")
    return Fault(kind=kind, tool=tool)


def _ui(value: Mapping[str, Any] | ViewReference | None) -> ViewReference | None:
    if value is None or isinstance(value, ViewReference):
        return value
    return ViewReference.model_validate(dict(value))


def normalize(result: TurnResult) -> dict[str, Any]:
    """Convert one runtime turn into the stable adapter record."""
    view = None
    if result.view is not None:
        view = {
            "view_id": str(result.view.view_id),
            "revision": result.view.revision,
            "entries": [
                {"id": entry.id, "label": entry.label, "source": entry.source}
                for entry in result.view.entries().values()
            ],
        }
    return {
        **({"confirmation": result.confirmation.model_dump(mode="json")} if result.confirmation else {}),
        "turn_id": str(result.turn_id),
        "session_id": str(result.session_id),
        "mode": result.mode.value,
        "path": result.path,
        "status": result.status,
        "reply": result.reply,
        "speech": result.speech,
        "actual_calls": [
            {
                "step_id": item.step_id,
                "tool": item.tool,
                "arguments": dict(item.arguments),
                "status": item.status,
                "invoked": item.invoked,
                "injected": item.injected,
                "code": item.code,
                "source": item.result.source if item.result is not None else None,
                "degraded": item.result.degraded if item.result is not None else None,
            }
            for item in result.actual_calls
        ],
        "outcomes": [
            {"step_id": item.step_id, "tool": item.tool, "status": item.status,
             "injected": item.injected, "code": item.code}
            for item in result.outcomes
        ],
        "input_tokens": result.usage.input_tokens,
        "output_tokens": result.usage.output_tokens,
        "llm_calls": result.usage.llm_calls,
        "model_attempts": result.usage.model_attempts,
        "vehicle": result.vehicle.model_dump(mode="json"),
        "view": view,
        "ui_target": ({"id": result.ui_target.id, "label": result.ui_target.label,
                       "source": result.ui_target.source} if result.ui_target is not None else None),
        "error": result.error,
        "latency_ms": result.latency_ms,
        "injected": any(item.injected for item in result.outcomes),
    }


async def evaluate_turn(runtime: Runtime, query: str, *, session_id: UUID | None = None,
                        speaker: str = "driver", input_source: str = "text",
                        ui: Mapping[str, Any] | ViewReference | None = None,
                        fault: Fault | str | None = None,
                        tool: str | None = None) -> dict[str, Any]:
    """Run one evaluation turn on the product runtime and return the adapter record.

    ``fault`` accepts a validated :class:`Fault`, a fault kind string, or
    ``None``. For ``tool_failure`` pass the target tool as ``tool``.
    """
    if isinstance(fault, str):
        fault = make_fault(fault, tool)
    request = TurnRequest(query=query, session_id=session_id, speaker=speaker,
                          input_source=input_source, ui=_ui(ui))
    result = await runtime.turn(request, fault=fault)
    return normalize(result)


async def evaluate_rows(runtime: Runtime, rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Evaluate a batch of adapter rows sequentially on one shared session."""
    answers = []
    batch_session: UUID | None = None
    for row in rows:
        session_id = UUID(str(row["session_id"])) if row.get("session_id") else batch_session
        if session_id is None:
            session_id = batch_session = uuid4()
        answer = await evaluate_turn(
            runtime, str(row["query"]), session_id=session_id,
            speaker=str(row.get("speaker", "driver")),
            input_source=str(row.get("input_source", "text")),
            ui=row.get("ui"),
            fault=row.get("fault"),
        )
        answers.append(answer)
    return answers
