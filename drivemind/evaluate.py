"""JSONL evaluation on stdin/stdout with an isolated instance of the product runtime.

One JSON object per line is read, one ``TurnResult`` JSON object is written.
Rows may inject a tool or model fault; injected faults are recorded in the
ledger and are never treated as real provider calls. Usage values that a
provider did not return stay ``null`` (never zero) and fast-path turns that
really made no model attempt report zero calls.
"""

import argparse
import asyncio
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Literal, TextIO
from uuid import UUID, uuid4

from pydantic import Field, ValidationError

from .assembly import create_runtime
from .config import Settings
from .contracts import Fault, Mode, TurnRequest, ViewReference, ViewSelection, Wire
from .core.runtime import Runtime


class LatestView(ViewSelection):
    view: Literal["latest"]


class EvaluationRow(Wire):
    action: str = "query"
    session_id: UUID | None = None
    query: str | None = Field(default=None, min_length=1, max_length=1000)
    fault: Fault | None = None
    speaker: Literal["driver", "passenger"] = "driver"
    input_source: Literal["text", "transcript"] = "text"
    ui: ViewReference | LatestView | None = None


class Summary:
    """Accumulate honest batch statistics; unknown token values stay unknown."""

    def __init__(self) -> None:
        self.turns = 0
        self.status = {"success": 0, "partial": 0, "failed": 0, "clarify": 0}
        self.paths = {"fast": 0, "slow": 0, "fallback": 0, "ui": 0}
        self.llm_calls = 0
        self.model_attempts = 0
        self.injected_faults = 0
        self.injected_turns = 0
        self.invalid_rows = 0
        self._input_known = True
        self._output_known = True
        self._input_total = 0
        self._output_total = 0

    def add(self, answer, fault: Fault | None) -> None:
        self.turns += 1
        self.status[answer.status] += 1
        self.paths[answer.path] += 1
        self.llm_calls += answer.usage.llm_calls
        self.model_attempts += answer.usage.model_attempts
        if fault is not None:
            self.injected_faults += 1
            injected = any(item.injected for item in answer.outcomes)
            if fault.kind.startswith("model_"):
                injected = injected or answer.error == fault.kind
            if injected:
                self.injected_turns += 1
        for value, known_field, total_field in (
            (answer.usage.input_tokens, "_input_known", "_input_total"),
            (answer.usage.output_tokens, "_output_known", "_output_total"),
        ):
            if value is None:
                setattr(self, known_field, False)
            else:
                setattr(self, total_field, getattr(self, total_field) + value)

    def payload(self) -> dict:
        return {
            "turns": self.turns,
            "status": dict(self.status),
            "paths": dict(self.paths),
            "llm_calls": self.llm_calls,
            "model_attempts": self.model_attempts,
            "input_tokens": self._input_total if self._input_known and self.turns else None,
            "output_tokens": self._output_total if self._output_known and self.turns else None,
            "injected_fault_rows": self.injected_faults,
            "injected_turns": self.injected_turns,
            "invalid_rows": self.invalid_rows,
        }


async def run(runtime: Runtime, source: TextIO | None = None, sink: TextIO | None = None,
              summary: Summary | None = None) -> int:
    """Read evaluation rows from ``source`` (default stdin) and emit answers."""
    source = source if source is not None else sys.stdin
    sink = sink if sink is not None else sys.stdout
    stats = summary if summary is not None else Summary()
    sessions: dict[UUID | None, UUID] = {}
    failed = False
    count = 0
    for number, line in enumerate(source, start=1):
        if not line.strip():
            continue
        count += 1
        try:
            row = EvaluationRow.model_validate_json(line)
            if row.action == "reset" and row.query is None and row.fault is None and row.ui is None:
                previous = sessions.pop(row.session_id, None)
                if previous:
                    runtime.sessions.pop(previous, None)
                session_id = uuid4()
                sessions[row.session_id] = session_id
                print(json.dumps({"action": "reset", "session_id": str(session_id)}), file=sink, flush=True)
                continue
            if row.action != "query":
                raise ValueError("Unknown evaluation action.")
            if row.session_id in sessions.values():
                session_id = row.session_id
            else:
                session_id = sessions.setdefault(row.session_id, uuid4())
            ui = row.ui
            if isinstance(ui, LatestView):
                session = runtime.sessions.get(session_id)
                if session is None or session.view is None:
                    raise ValueError("No result view exists in this evaluation session.")
                ui = ViewReference(view_id=session.view.view_id, revision=session.view.revision,
                                   visible_ids=ui.visible_ids, selected_id=ui.selected_id)
            request = TurnRequest(query=row.query, session_id=session_id, speaker=row.speaker,
                                  input_source=row.input_source, ui=ui)
            answer = await runtime.turn(request, fault=row.fault)
            stats.add(answer, row.fault)
            print(answer.model_dump_json(), file=sink, flush=True)
            failed |= answer.status in {"failed", "partial"}
        except (ValidationError, ValueError):
            stats.invalid_rows += 1
            print(json.dumps({"line": number, "error": "invalid_evaluation_input"}), file=sink, flush=True)
            failed = True
    return int(failed or count == 0)


def _output(path: Path | None) -> TextIO:
    if path is None:
        return sys.stdout
    path.parent.mkdir(parents=True, exist_ok=True)
    return path.open("w", encoding="utf-8", newline="\n")


def main() -> int:
    sys.stdin.reconfigure(encoding="utf-8-sig")
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=[item.value for item in Mode], default="dev")
    parser.add_argument("--catalog", choices=["base3", "all10"], help="Override DRIVEMIND_CATALOG.")
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--input", type=Path, help="Read JSONL rows from a file instead of stdin.")
    parser.add_argument("--output", type=Path, help="Write TurnResult JSONL to a file instead of stdout.")
    parser.add_argument("--summary", type=Path, help="Write batch statistics JSON to a file.")
    args = parser.parse_args()
    settings = Settings.from_env(Mode(args.mode))
    if args.catalog is not None:
        settings = replace(settings, catalog=args.catalog)
    if args.ledger is not None:
        settings = replace(settings, ledger_path=args.ledger)
    source = (args.input.open("r", encoding="utf-8-sig") if args.input is not None else sys.stdin)
    sink = _output(args.output)
    stats = Summary()
    try:
        code = asyncio.run(run(create_runtime(settings), source=source, sink=sink, summary=stats))
    finally:
        if args.input is not None:
            source.close()
        if args.output is not None:
            sink.close()
    if args.summary is not None:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(stats.payload(), ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
