import json
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI

from benchmark import runner
from benchmark.dataset_loader import load_dataset
from benchmark.evaluator import evaluate
from benchmark.report import write_report
from benchmark.runner import run_case
from contracts.schemas import AgentRequest, AgentResponse, TraceEvent, VehicleState
from scripts import evaluate as evaluate_cli

DATASET = Path("benchmark/datasets/step01.jsonl")
FIXTURES = Path("contracts/fixtures")


def test_empty_dataset_fails(tmp_path):
    dataset = tmp_path / "empty.jsonl"
    dataset.write_text("\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no evaluation cases"):
        load_dataset(dataset)


@pytest.mark.parametrize("row", ['{"id":', '{"id":"a","id":"b"}', '{"unrecognized":true}'])
def test_invalid_rows_report_line_number(tmp_path, row):
    dataset = tmp_path / "bad.jsonl"
    dataset.write_text("\n" + row, encoding="utf-8")
    with pytest.raises(ValueError, match=r"bad.jsonl:2:"):
        load_dataset(dataset)


def test_duplicate_cases_fail(tmp_path):
    line = DATASET.read_text(encoding="utf-8").splitlines()[0]
    dataset = tmp_path / "duplicates.jsonl"
    dataset.write_text(f"{line}\n{line}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate case ID"):
        load_dataset(dataset)


def test_partial_fixture_detects_wrong_trace_and_state():
    case = next(case for case in load_dataset(DATASET) if case.id == "partial")
    expectation = case.turns[0].expect
    response = AgentResponse.model_validate_json((FIXTURES / "agent_response_partial.json").read_text(encoding="utf-8"))
    unused_trace = TraceEvent.model_validate_json((FIXTURES / "trace_event.json").read_text(encoding="utf-8"))
    before = VehicleState()
    after = before.model_copy(update={"driver_temperature_c": 26, "media_playing": True, "version": 2})
    actual, failures = evaluate(expectation, response, before, after, [unused_trace])
    assert actual["outcomes"] == ["succeeded", "failed", "skipped"]
    assert any(failure.startswith("state:") for failure in failures)
    assert any(failure.startswith("version_delta:") for failure in failures)
    assert "tool traces do not match the attempted steps in execution order" in failures


def test_real_case_records_actual_state_and_traces():
    case = next(case for case in load_dataset(DATASET) if case.id == "driver")
    result = run_case(case)
    actual = result["turns"][0]["actual"]
    assert actual["http_status"] == 200
    assert actual["before"]["driver_temperature_c"] == 22
    assert actual["after"]["driver_temperature_c"] == 24
    assert actual["version_delta"] == 1
    assert actual["response"]["tool_result"]["decision"]["decision"] == "ALLOW"
    assert any(trace["stage"] == "tool" for trace in actual["traces"])
    assert result["passed"] is (actual["status"] == "success")
    json.dumps(result)


@pytest.mark.parametrize("code", ["tool_execution_uncertain", "tool_result_invalid"])
def test_failed_attempt_without_result_is_distinct_from_skipped(code):
    case = next(case for case in load_dataset(DATASET) if case.id == "partial")
    original = case.turns[0].expect
    data = json.loads((FIXTURES / "agent_response_partial.json").read_text(encoding="utf-8"))
    error = {"code": code, "message": "Execution cannot be confirmed."}
    data.update(tool_result=None, error=error)
    data["outcomes"][1].update(result=None, error=error)
    response = AgentResponse.model_validate(data)
    expectation = type(original).model_validate({
        **original.model_dump(), "decisions": ["ALLOW", None], "error_code": code,
    })
    before = VehicleState()
    after = before.model_copy(update={"driver_temperature_c": 26, "version": 1})
    traces = [
        TraceEvent(request_id=response.request_id, session_id=response.session_id, stage="tool",
                   model_name="fixture-mock", mode="mock", duration_ms=1, success=index == 0,
                   call_id=step.call_id, step_index=index, tool_name=step.tool_name,
                   decision=step.result.decision.decision if step.result else None,
                   error_code=step.error.code if step.error else None)
        for index, step in enumerate(response.outcomes[:2])
    ]

    actual, failures = evaluate(expectation, response, before, after, traces)
    assert failures == []
    assert actual["tools"] == ["set_driver_temperature", "set_passenger_temperature"]
    assert actual["decisions"] == ["ALLOW", None]
    assert [(step["attempted"], step["has_result"], step["error_code"])
            for step in actual["steps"]] == [(True, True, None), (True, False, code),
                                            (False, False, "prior_step_failed")]
    _, failures = evaluate(original, response, before, after, traces)
    assert any(failure.startswith("decisions:") for failure in failures)
    _, failures = evaluate(expectation, response, before, after, traces[:1])
    assert "tool traces do not match the attempted steps in execution order" in failures
    wrong_decision = traces[1].model_copy(update={"decision": "DENY"})
    _, failures = evaluate(expectation, response, before, after, [traces[0], wrong_decision])
    assert "tool traces do not match the attempted steps in execution order" in failures


def test_invalid_chat_response_keeps_independent_observations(monkeypatch):
    case = next(case for case in load_dataset(DATASET) if case.id == "driver")
    app = FastAPI()
    events = []

    @app.get("/api/v1/vehicle/state")
    def mock_state():
        return VehicleState()

    @app.post("/api/v1/chat")
    def bad_chat(request: AgentRequest):
        response = json.loads((FIXTURES / "agent_response_partial.json").read_text(encoding="utf-8"))
        events.append(TraceEvent(
            request_id=request.request_id, session_id=request.session_id, stage="request",
            model_name="fixture-mock", mode="mock", duration_ms=1, success=False,
        ))
        response["outcomes"][1]["result"]["decision"] = None
        return response

    @app.get("/api/v1/traces")
    def mock_traces():
        return events

    monkeypatch.setattr(runner, "create_app", lambda *_args, **_kwargs: app)
    result = run_case(case)
    turn = result["turns"][0]
    assert not result["passed"]
    assert turn["actual"]["http_status"] == 200
    assert "after" in turn["actual"]
    assert [trace["stage"] for trace in turn["actual"]["traces"]] == ["request"]
    assert "response" not in turn["actual"]
    assert any(failure.startswith("chat response: ValidationError:") for failure in turn["failures"])


def test_case_shutdown_failure_preserves_completed_turn(monkeypatch):
    case = next(case for case in load_dataset(DATASET) if case.id == "driver")
    original_client = runner.TestClient

    @contextmanager
    def failing_client(*args, **kwargs):
        with original_client(*args, **kwargs) as client:
            yield client
        raise RuntimeError("test shutdown failure")

    monkeypatch.setattr(runner, "TestClient", failing_client)
    result = run_case(case)
    assert not result["passed"]
    assert result["failures"] == ["case shutdown: RuntimeError: test shutdown failure"]
    assert result["turns"][0]["actual"]["after"]["driver_temperature_c"] == 24


def test_cli_persists_cases_before_and_after_runner_exception(monkeypatch, tmp_path):
    dataset = tmp_path / "subset.jsonl"
    dataset.write_text("\n".join(DATASET.read_text(encoding="utf-8").splitlines()[:3]), encoding="utf-8")
    output = tmp_path / "report.json"

    def run_or_fail(case):
        if case.id == "driver":
            raise RuntimeError("test case exception")
        return run_case(case)

    monkeypatch.setattr(evaluate_cli, "run_case", run_or_fail)
    monkeypatch.setattr(sys, "argv", ["evaluate", "--dataset", str(dataset), "--output", str(output)])
    assert evaluate_cli.main() == 1
    report = json.loads(output.read_text(encoding="utf-8"))
    first, failed, last = report["cases"]
    assert (first["id"], failed["id"], last["id"]) == ("read", "driver", "passenger")
    assert report["summary"]["total"] == 3
    assert first["turns"][0]["actual"]["http_status"] == last["turns"][0]["actual"]["http_status"] == 200
    assert failed["failures"] == ["case runner: RuntimeError: test case exception"]
    assert failed["turns"] == []
    assert failed["passed"] is False


def test_report_persists_results_without_git(monkeypatch, tmp_path):
    case = next(case for case in load_dataset(DATASET) if case.id == "read")
    actual = run_case(case)
    output = tmp_path / "report.json"

    def missing_git(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr("benchmark.report.subprocess.run", missing_git)
    write_report(output, DATASET, [actual])
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["commit"] is None
    assert report["working_tree_dirty"] is None
    assert report["cases"] == [actual]
