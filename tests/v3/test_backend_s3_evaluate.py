"""S3 backend evaluation CLI, adapter and internal self-evaluation suites."""

import asyncio
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import SecretStr

from drivemind.assembly import create_runtime
from drivemind.config import ROOT, Settings
from drivemind.contracts import Fault, Mode
from drivemind.core.registry import Tool
from evaluation_adapter.adapter import evaluate_rows, evaluate_turn, make_fault
from evaluation_adapter.report import aggregate, render_markdown, write_reports
from evaluation_adapter.runner import (
    SUITES, RunOptions, configuration, dataset_manifest, load_cases, run_suite, write_suite_evidence,
)


@pytest.fixture
def settings(tmp_path):
    return Settings(ledger_path=tmp_path / "ledger.jsonl")


def write_rows(path: Path, rows) -> Path:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    return path


# --- evaluate.py -----------------------------------------------------------

def test_evaluate_run_summary_tracks_known_and_unknown_usage(settings):
    from drivemind.evaluate import Summary, run

    rows = [
        {"query": "把温度调到24度"},
        {"query": "查上海天气，然后播放音乐"},
        {"query": "再高两度"},
    ]
    summary = Summary()
    sink = _StringSink()
    code = asyncio.run(run(create_runtime(settings), source=_StringSource(rows), sink=sink, summary=summary))
    assert code == 0
    payload = summary.payload()
    assert payload["turns"] == 3
    assert payload["status"]["success"] == 3
    assert payload["llm_calls"] == 0 and payload["model_attempts"] >= 1
    # Mock planner attempts are not outbound provider calls: provider token
    # values stay unknown instead of a fabricated zero.
    assert payload["input_tokens"] is None
    assert payload["output_tokens"] is None
    assert len(sink.lines) == 3
    assert all("turn_id" in json.loads(line) for line in sink.lines)


def test_evaluate_run_reports_injected_faults_and_invalid_rows(settings):
    from drivemind.evaluate import Summary, run

    rows = [
        {"query": "查上海天气，然后播放音乐", "fault": {"kind": "tool_failure", "tool": "weather_lookup"}},
        {"query": "查北京天气", "fault": {"kind": "model_timeout"}},
        {"broken": "row"},
    ]
    summary = Summary()
    code = asyncio.run(run(create_runtime(settings), source=_StringSource(rows), sink=_StringSink(), summary=summary))
    assert code == 1
    payload = summary.payload()
    assert payload["injected_fault_rows"] == 2
    assert payload["injected_turns"] == 2
    assert payload["invalid_rows"] == 1
    assert payload["status"]["partial"] == 1 and payload["status"]["failed"] == 1


def test_evaluate_cli_reads_and_writes_files(tmp_path):
    rows = write_rows(tmp_path / "turns.jsonl", [
        {"query": "把主驾温度调到24度"},
        {"query": "再高两度"},
        {"query": "查上海天气"},
    ])
    output = tmp_path / "answers.jsonl"
    summary = tmp_path / "summary.json"
    ledger = tmp_path / "cli-ledger.jsonl"
    completed = subprocess.run(
        [sys.executable, "-m", "drivemind.evaluate", "--mode", "dev", "--input", str(rows),
         "--output", str(output), "--summary", str(summary), "--ledger", str(ledger)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    answers = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert [answer["vehicle"]["temperature_c"] for answer in answers] == [24, 26, 26]
    assert answers[0]["path"] == "fast"
    stats = json.loads(summary.read_text(encoding="utf-8"))
    assert stats["turns"] == 3 and stats["status"]["success"] == 3
    assert stats["input_tokens"] is None  # slow turn used mock planner, no provider usage
    assert ledger.is_file() and len(ledger.read_text(encoding="utf-8").splitlines()) == 3


def test_evaluate_cli_fault_batch_exits_nonzero(tmp_path):
    rows = write_rows(tmp_path / "faults.jsonl", [
        {"query": "查上海天气，然后播放音乐", "fault": {"kind": "tool_failure", "tool": "weather_lookup"}},
        {"query": "查北京天气", "fault": {"kind": "model_error"}},
    ])
    output = tmp_path / "out.jsonl"
    completed = subprocess.run(
        [sys.executable, "-m", "drivemind.evaluate", "--mode", "dev", "--input", str(rows),
         "--output", str(output), "--ledger", str(tmp_path / "ledger.jsonl")],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    assert completed.returncode == 1
    answers = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert answers[0]["outcomes"][0]["injected"] is True
    assert answers[0]["usage"]["llm_calls"] == 0
    assert answers[1]["error"] == "model_error"


class _StringSource:
    def __init__(self, rows):
        self._lines = [json.dumps(row, ensure_ascii=False) + "\n" for row in rows]

    def __iter__(self):
        return iter(self._lines)


class _StringSink:
    def __init__(self):
        self.lines = []

    def write(self, text):
        self.lines.extend(line for line in text.splitlines() if line.strip())

    def flush(self):
        pass


# --- Python-function evaluation adapter ------------------------------------

def test_adapter_fast_turn_shape_and_vehicle_state(settings):
    async def go():
        runtime = create_runtime(settings)
        record = await evaluate_turn(runtime, "把主驾温度调到24度")
        assert record["path"] == "fast"
        assert record["status"] == "success"
        assert record["input_tokens"] == 0 and record["llm_calls"] == 0
        assert record["actual_calls"][0]["tool"] == "temperature_set"
        assert record["vehicle"]["temperature_c"] == 24
        assert record["injected"] is False
        assert "reply" in record and "speech" in record
        return record

    asyncio.run(go())


def test_adapter_injects_tool_and_model_faults_without_paid_calls(settings):
    async def go():
        runtime = create_runtime(settings)
        failed = await evaluate_turn(runtime, "查询上海天气", fault=make_fault("tool_failure", "weather_lookup"))
        assert failed["injected"] is True
        assert failed["actual_calls"] == []
        assert failed["input_tokens"] is None  # no provider call happened
        timeout = await evaluate_turn(runtime, "先把温度调到24度", fault="model_timeout")
        assert timeout["error"] == "model_timeout"
        assert timeout["llm_calls"] == 0
        assert timeout["input_tokens"] is None
        return failed, timeout

    asyncio.run(go())


def test_adapter_batch_keeps_session_state(settings):
    async def go():
        runtime = create_runtime(settings)
        rows = [{"query": "把温度调到24度"}, {"query": "再高两度"}, {"query": "查上海天气"}]
        answers = await evaluate_rows(runtime, rows)
        assert [answer["vehicle"]["temperature_c"] for answer in answers] == [24, 26, 26]
        assert len({answer["session_id"] for answer in answers}) == 1
        return answers

    asyncio.run(go())


# --- dataset validation ----------------------------------------------------

CASE = {"id": "case-1", "query": "把温度调到24度",
        "expect": {"tools": ["temperature_set"], "status": ["success"], "path": ["fast"], "no_llm": True}}


def test_load_cases_validates_schema(tmp_path):
    path = write_rows(tmp_path / "suite.jsonl", [CASE])
    cases = load_cases(path)
    assert cases[0].id == "case-1" and cases[0].phase == "test"

    with pytest.raises(ValueError):
        load_cases(write_rows(tmp_path / "unknown.jsonl", [CASE | {"surprise": 1}]))
    with pytest.raises(ValueError):
        load_cases(write_rows(tmp_path / "dup.jsonl", [CASE, CASE]))
    with pytest.raises(ValueError):
        load_cases(write_rows(tmp_path / "bad-expect.jsonl", [CASE | {"expect": {"bogus": 1}}]))
    with pytest.raises(ValueError):
        load_cases(write_rows(tmp_path / "bad-fault.jsonl", [CASE | {"fault": {"kind": "tool_failure"}}]))


def test_dataset_manifest_reports_missing_files(tmp_path):
    manifest = dataset_manifest(tmp_path)
    assert set(manifest) == set(SUITES)
    assert all("error" in entry for entry in manifest.values())


# --- runner ----------------------------------------------------------------

def run_options(tmp_path, **overrides):
    options = RunOptions(
        mode=Mode.DEV, catalog="all10", datasets_dir=tmp_path, output_dir=tmp_path / "out",
        settings=Settings(ledger_path=tmp_path / "base-ledger.jsonl"),
    )
    return replace(options, **overrides)


def test_runner_blocks_model_suites_without_paid_authorisation(tmp_path):
    write_rows(tmp_path / SUITES["a2"].filename, [CASE])
    result = asyncio.run(run_suite("a2", run_options(tmp_path)))
    assert result["status"] == "blocked"
    assert result["measured"] is False
    assert result["planner"] == "mock"
    assert result["metrics"]["tool_selection_accuracy"] is None
    assert result["case_pass_rate"] is None
    assert result["mock_mode_case_pass_rate"] is not None
    assert result["records"][0]["ok"] is True  # fast path really works in mock mode
    assert result["records"][0]["evidence"]["messages"] is False


def test_runner_configuration_never_authorises_paid_calls_implicitly(tmp_path):
    base = Settings(ledger_path=tmp_path / "l.jsonl")
    no_credentials = configuration(RunOptions(mode=Mode.CONTEST, allow_paid_calls=True, settings=base))
    assert no_credentials["paid"] is False and no_credentials["planner"] == "mock"
    dev = configuration(RunOptions(mode=Mode.DEV, allow_paid_calls=True, settings=base))
    assert dev["paid"] is False
    configured = replace(base, deepseek_key=SecretStr("fake-key"), deepseek_model="fake-model")
    # S5: paid calls also require an explicit budget guard.
    no_budget = configuration(RunOptions(mode=Mode.CONTEST, allow_paid_calls=True, settings=configured))
    assert no_budget["paid"] is False
    assert "budget guard" in no_budget["reason"]
    guard = {"budget_cny": 1.0, "budget_ledger": tmp_path / "budget.json"}
    paid = configuration(RunOptions(mode=Mode.CONTEST, allow_paid_calls=True, settings=configured, **guard))
    assert paid["paid"] is True and paid["run_mode"] == Mode.CONTEST
    scripted = configuration(RunOptions(mode=Mode.CONTEST, planner="scripted",
                                        allow_paid_calls=True, settings=configured, **guard))
    assert scripted["paid"] is False and scripted["planner"] == "scripted"


def test_runner_a5_component_ui_resolution(tmp_path):
    rows = [
        {"id": "a5-1", "query": "第一个",
         "seed": {"query": "查上海天气", "plan": {"steps": [
             {"id": "s1", "tool": "weather_lookup", "arguments": {"city": "上海"}}]}},
         "ui": {"view": "latest", "visible_ids": ["s1"]},
         "expect": {"ui_target": "s1", "no_llm": True, "status": ["success"], "path": ["ui"]}},
    ]
    write_rows(tmp_path / SUITES["a5"].filename, rows)
    options = run_options(tmp_path, planner="scripted")
    result = asyncio.run(run_suite("a5", options))
    assert result["status"] == "component"
    assert result["metrics"]["component_mode"] is True
    assert result["metrics"]["ui_resolution_accuracy"] == 1.0
    assert result["metrics"]["zero_llm_cases"] == 1
    assert result["records"][0]["ok"] is True
    assert result["records"][0]["seed_used"] is True


def test_runner_a3_measures_fast_path_latency_and_zero_calls(tmp_path):
    rows = [
        {"id": "a3-1", "query": "把温度调到24度",
         "expect": {"path": ["fast"], "no_llm": True, "vehicle": {"temperature_c": 24}, "status": ["success"]}},
        {"id": "a3-2", "query": "再高两度",
         "expect": {"path": ["fast"], "no_llm": True, "vehicle": {"temperature_c": 25}, "status": ["success"]}},
        {"id": "a3-3", "phase": "probe", "query": "查上海天气", "expect": {"status": ["success"]}},
    ]
    write_rows(tmp_path / SUITES["a3"].filename, rows)
    result = asyncio.run(run_suite("a3", run_options(tmp_path)))
    assert result["status"] == "partial"
    metrics = result["metrics"]
    assert metrics["fast_cases"] == 2
    assert metrics["fast_zero_llm_rate"] == 1.0
    assert metrics["latency_ms"]["samples"] == 2
    assert metrics["latency_ms"]["p50"] is not None
    assert metrics["continuity_accuracy"] is None  # needs a real model
    assert metrics["continuity_measured"] is False


def test_runner_a4_reports_payload_proxy_not_real_tokens(tmp_path):
    rows = [
        {"id": "a4-1", "reset": True, "query": "查上海天气",
         "expect": {"tools": ["weather_lookup"], "status": ["success"]}},
        {"id": "a4-2", "reset": True, "query": "查北京天气，然后播放音乐",
         "expect": {"tools": ["weather_lookup", "music_playback"], "status": ["success"]}},
    ]
    write_rows(tmp_path / SUITES["a4"].filename, rows)
    result = asyncio.run(run_suite("a4", run_options(tmp_path)))
    assert result["status"] == "blocked"
    metrics = result["metrics"]
    assert "base3" in metrics and "all10" in metrics
    assert metrics["base3"]["payload_token_estimate"] is not None
    assert metrics["measured"] is False
    assert "input_token_increase_ratio" not in metrics  # never derived from substitute values


def test_runner_writes_evidence_files(tmp_path):
    rows = [CASE]
    write_rows(tmp_path / SUITES["a2"].filename, rows)
    options = run_options(tmp_path)
    result = asyncio.run(run_suite("a2", options))
    written = write_suite_evidence(result, options.output_dir)
    cases_file = Path(written["cases"])
    assert cases_file.is_file()
    assert json.loads(cases_file.read_text(encoding="utf-8").splitlines()[0])["id"] == "case-1"
    assert options.output_dir.joinpath("ledger-a2-all10.jsonl").is_file()


# --- CLI entry point ------------------------------------------------------

def test_entrypoint_lists_datasets_and_runs_a5_component(tmp_path):
    from evaluation_adapter.entrypoint import main

    assert main(["--suite", "list"]) == 0
    out_dir = tmp_path / "suite-out"
    assert main(["--suite", "a5", "--mode", "dev", "--out-dir", str(out_dir)]) == 0
    payload = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
    suite = payload["suites"]["a5"]
    assert suite["status"] == "component"
    assert suite["metrics"]["component_mode"] is True
    assert suite["case_pass_rate"] == 1.0
    assert payload["internal_only"] is True and payload["unknowns"]["T0"] is None
    assert (out_dir / "cases-a5.jsonl").is_file()
    assert (out_dir / "metrics-a5.json").is_file()


# --- report ----------------------------------------------------------------

def test_report_marks_internal_only_and_unknown_thresholds(tmp_path):
    write_rows(tmp_path / SUITES["a2"].filename, [CASE])
    result = asyncio.run(run_suite("a2", run_options(tmp_path)))
    payload = aggregate({"a2": result}, configuration(run_options(tmp_path)), dataset_manifest(tmp_path))
    assert payload["internal_only"] is True and payload["official_scoring"] is False
    assert payload["unknowns"]["T0"] is None and payload["unknowns"]["T"] is None
    markdown = render_markdown(payload)
    assert "内部自测" in markdown and "unknown" in markdown
    paths = write_reports(payload, tmp_path / "reports")
    assert Path(paths["json"]).is_file() and Path(paths["markdown"]).is_file()
    assert json.loads(Path(paths["json"]).read_text(encoding="utf-8"))["totals"]["paid_calls_authorised"] is False


# --- registry interaction --------------------------------------------------

def test_registered_domain_tool_is_visible_to_evaluation(settings):
    from drivemind.contracts import Domain
    from evaluation_adapter.runner import registry_tool_names

    runtime = create_runtime(replace(settings, catalog="all10"))
    weather = runtime.registry.get("weather_lookup")
    runtime.registry.register(Tool("fixture_probe", Domain.DINING,
                                   "Fixture probe for evaluation wiring.", weather.parameters, weather.run))
    assert "fixture_probe" in registry_tool_names(runtime.registry)
    assert any(schema["name"] == "fixture_probe" for schema in runtime.registry.schemas())
