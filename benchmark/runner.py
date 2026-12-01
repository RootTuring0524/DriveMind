"""Execute cases against isolated in-process DriveMind applications."""
from time import perf_counter
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.dependencies import local_simulator_permissions
from backend.main import create_app
from backend.providers.config import ModelConfig
from contracts.enums import Permission
from contracts.schemas import AgentResponse, TraceEvent, VehicleState

from benchmark.dataset_loader import Case
from benchmark.evaluator import evaluate


def snapshot(client: TestClient) -> VehicleState:
    response = client.get("/api/v1/vehicle/state")
    response.raise_for_status()
    return VehicleState.model_validate(response.json())


def run_case(case: Case) -> dict:
    test_mode = case.scenario == "read_only"
    app = create_app(ModelConfig(), testing=test_mode)
    if test_mode:
        app.dependency_overrides[local_simulator_permissions] = lambda: frozenset({Permission.READ})

    turns = []
    sessions = {}
    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as client:
        for turn in case.turns:
            started = perf_counter()
            request_id = str(uuid4())
            session_id = sessions.setdefault(turn.session, str(uuid4()))
            record = {"message": turn.message, "session": turn.session,
                      "expected": turn.expect.model_dump(mode="json"), "actual": {}}
            actual = record["actual"]
            try:
                before = snapshot(client)
                actual["before"] = before.model_dump(mode="json")
                request = {
                    "request_id": request_id, "session_id": session_id, "message": turn.message,
                    "ui_context": turn.ui_context.model_dump(mode="json") if turn.ui_context else None,
                }
                reply = client.post("/api/v1/chat", json=request)
                actual["http_status"] = reply.status_code
                after = snapshot(client)
                actual["after"] = after.model_dump(mode="json")
                reply.raise_for_status()
                response = AgentResponse.model_validate(reply.json())
                actual["response"] = response.model_dump(mode="json")
                trace_response = client.get("/api/v1/traces", params={"session_id": session_id})
                trace_response.raise_for_status()
                traces = [TraceEvent.model_validate(event) for event in trace_response.json()
                          if event.get("request_id") == request_id]
                actual["traces"] = [trace.model_dump(mode="json") for trace in traces]
                assertions, failures = evaluate(turn.expect, response, before, after, traces)
                actual.update(assertions)
                if response.model != "mock" or str(response.request_id) != request_id or str(response.session_id) != session_id:
                    failures.append("response has an unexpected mode or request/session identity")
                if not any(trace.stage == "request" for trace in traces):
                    failures.append("missing request trace")
            except (ValueError, RuntimeError) as exc:
                failures = [f"Invalid application result: {exc}"]
            except Exception as exc:
                failures = [f"Application request failed: {type(exc).__name__}: {exc}"]
            turns.append({**record, "failures": failures, "passed": not failures,
                          "elapsed_ms": round((perf_counter() - started) * 1000, 3)})
    return {"id": case.id, "category": case.category, "scenario": case.scenario, "test_mode": test_mode,
            "passed": all(turn["passed"] for turn in turns), "turns": turns}
