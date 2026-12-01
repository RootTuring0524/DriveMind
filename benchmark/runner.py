"""Execute cases against isolated in-process DriveMind applications."""
from time import perf_counter
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.dependencies import local_simulator_permissions
from backend.main import create_app
from backend.providers.config import ModelConfig
from contracts.enums import Permission
from contracts.schemas import AgentResponse, TraceEvent, VehicleState

from benchmark.dataset_loader import Case, Turn
from benchmark.evaluator import evaluate


def snapshot(client: TestClient) -> VehicleState:
    response = client.get("/api/v1/vehicle/state")
    response.raise_for_status()
    return VehicleState.model_validate(response.json())


def describe_failure(stage: str, exc: Exception) -> str:
    return f"{stage}: {type(exc).__name__}: {exc}"


def run_turn(client: TestClient, turn: Turn, session_id: str) -> dict:
    started = perf_counter()
    request_id = str(uuid4())
    actual = {}
    failures = []
    response = before = after = traces = None

    try:
        before = snapshot(client)
        actual["before"] = before.model_dump(mode="json")
    except Exception as exc:
        failures.append(describe_failure("before snapshot", exc))

    if before is not None:
        try:
            request = {
                "request_id": request_id, "session_id": session_id, "message": turn.message,
                "ui_context": turn.ui_context.model_dump(mode="json") if turn.ui_context else None,
            }
            reply = client.post("/api/v1/chat", json=request)
            actual["http_status"] = reply.status_code
            reply.raise_for_status()
            response = AgentResponse.model_validate(reply.json())
            actual["response"] = response.model_dump(mode="json")
            if response.model != "mock" or str(response.request_id) != request_id or str(response.session_id) != session_id:
                failures.append("response has an unexpected mode or request/session identity")
        except Exception as exc:
            failures.append(describe_failure("chat response", exc))

        try:
            after = snapshot(client)
            actual["after"] = after.model_dump(mode="json")
        except Exception as exc:
            failures.append(describe_failure("after snapshot", exc))

        try:
            trace_response = client.get("/api/v1/traces", params={"session_id": session_id})
            trace_response.raise_for_status()
            traces = [TraceEvent.model_validate(event) for event in trace_response.json()
                      if event.get("request_id") == request_id]
            actual["traces"] = [trace.model_dump(mode="json") for trace in traces]
            if not any(trace.stage == "request" for trace in traces):
                failures.append("missing request trace")
        except Exception as exc:
            failures.append(describe_failure("trace observation", exc))

    if response is not None and before is not None and after is not None and traces is not None:
        try:
            assertions, mismatches = evaluate(turn.expect, response, before, after, traces)
            actual.update(assertions)
            failures.extend(mismatches)
        except Exception as exc:
            failures.append(describe_failure("evaluation", exc))

    return {"message": turn.message, "session": turn.session, "expected": turn.expect.model_dump(mode="json"),
            "actual": actual, "failures": failures, "passed": not failures,
            "elapsed_ms": round((perf_counter() - started) * 1000, 3)}


def case_result(case: Case, turns: list[dict], failures: list[str]) -> dict:
    return {"id": case.id, "category": case.category, "scenario": case.scenario,
            "test_mode": case.scenario == "read_only", "failures": failures,
            "passed": not failures and len(turns) == len(case.turns) and all(turn["passed"] for turn in turns),
            "turns": turns}


def run_case(case: Case) -> dict:
    test_mode = case.scenario == "read_only"
    turns = []
    sessions = {}
    failures = []
    stage = "case startup"
    try:
        app = create_app(ModelConfig(), testing=test_mode)
        if test_mode:
            app.dependency_overrides[local_simulator_permissions] = lambda: frozenset({Permission.READ})

        with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as client:
            for number, turn in enumerate(case.turns, 1):
                stage = f"case turn {number}"
                session_id = sessions.setdefault(turn.session, str(uuid4()))
                turns.append(run_turn(client, turn, session_id))
            stage = "case shutdown"
    except Exception as exc:
        failures.append(describe_failure(stage, exc))

    return case_result(case, turns, failures)
