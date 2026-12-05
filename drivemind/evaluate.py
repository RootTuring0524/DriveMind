"""JSONL evaluation on stdin/stdout with an isolated instance of the product runtime."""

import argparse
import asyncio
import sys
from dataclasses import replace
from pathlib import Path
from typing import Literal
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


async def run(runtime: Runtime) -> int:
    sessions: dict[UUID | None, UUID] = {}
    failed = False
    count = 0
    for number, line in enumerate(sys.stdin, start=1):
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
                print(f'{{"action":"reset","session_id":"{session_id}"}}', flush=True)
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
            print(answer.model_dump_json(), flush=True)
            failed |= answer.status in {"failed", "partial"}
        except (ValidationError, ValueError):
            print(f'{{"line":{number},"error":"invalid_evaluation_input"}}', flush=True)
            failed = True
    return int(failed or count == 0)


def main() -> int:
    sys.stdin.reconfigure(encoding="utf-8-sig")
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=[item.value for item in Mode], default="dev")
    parser.add_argument("--ledger", type=Path)
    args = parser.parse_args()
    settings = Settings.from_env(Mode(args.mode))
    if args.ledger is not None:
        settings = replace(settings, ledger_path=args.ledger)
    return asyncio.run(run(create_runtime(settings)))


if __name__ == "__main__":
    raise SystemExit(main())
