import json
from pathlib import Path

import pytest

from benchmark.dataset_loader import load_dataset
from benchmark.evaluator import evaluate
from benchmark.runner import run_case
from contracts.schemas import AgentResponse, TraceEvent, VehicleState

DATASET = Path("benchmark/datasets/step01.jsonl")
FIXTURES = Path("contracts/fixtures")


def test_empty_dataset_fails(tmp_path):
    dataset = tmp_path / "empty.jsonl"
    dataset.write_text("\n")
    with pytest.raises(ValueError, match="no evaluation cases"):
        load_dataset(dataset)


@pytest.mark.parametrize("row", ['{"id":', '{"id":"a","id":"b"}', '{"unrecognized":true}'])
def test_invalid_rows_report_line_number(tmp_path, row):
    dataset = tmp_path / "bad.jsonl"
    dataset.write_text("\n" + row)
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
    response = AgentResponse.model_validate_json((FIXTURES / "agent_response_partial.json").read_text())
    unused_trace = TraceEvent.model_validate_json((FIXTURES / "trace_event.json").read_text())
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
