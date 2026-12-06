"""S5 evaluation metric fixes, budget protection and dataset-freeze tests.

All tests are offline: they exercise pure metric helpers, the pre-request budget
guard with fake planners, and dataset integrity. No provider endpoint is called.
"""

import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import SecretStr

from drivemind.config import Settings
from drivemind.contracts import Mode
from evaluation_adapter import budget as budget_module
from evaluation_adapter import entrypoint, runner
from evaluation_adapter.budget import (
    BudgetExceeded,
    BudgetGuardedPlanner,
    EvaluationBudget,
    estimate_suite_budget,
)
from evaluation_adapter.runner import (
    SUITES,
    RunOptions,
    _a2_fault_metrics,
    _a2_metrics,
    _a3_metrics,
    _a4_metrics,
    _m6_a1_metrics,
    configuration,
    load_cases,
    run_suite,
)

DATASETS = Path(runner.DATASETS)


class FakeAttempt:
    def __init__(self, usage=None):
        self.usage = usage
        self.outbound = False
        self.status = "pending"


def fake_planner(calls: list):
    class Planner:
        provider = "deepseek"
        model = "fake-model"

        async def plan(self, messages, attempt):
            calls.append(messages)
            attempt.usage = {"prompt_tokens": 100, "completion_tokens": 50}
            return object()

    return Planner()


# --------------------------------------------------------------- budget guard

def make_budget(tmp_path, cap=1.0, max_requests=10) -> EvaluationBudget:
    return EvaluationBudget(tmp_path / "budget-ledger.json", cap, max_requests=max_requests)


def test_budget_reserves_before_call_and_settles_real_usage(tmp_path):
    guard = make_budget(tmp_path)
    reservation = guard.reserve([{"role": "user", "content": "x" * 400}], suite="a2")
    assert reservation.estimated_cny > 0
    assert guard.requests == 1
    assert guard.snapshot()["reserved_cny"] == pytest.approx(reservation.estimated_cny)
    guard.settle(reservation, {"prompt_tokens": 100, "completion_tokens": 50,
                               "prompt_cache_hit_tokens": 10, "prompt_cache_miss_tokens": 90})
    snapshot = guard.snapshot()
    assert snapshot["reserved_cny"] == 0
    assert snapshot["spent_cny"] == pytest.approx(budget_module.call_cost_cny(100, 50))
    assert snapshot["cache_hit_tokens"] == 10 and snapshot["cache_miss_tokens"] == 90
    assert snapshot["suites"]["a2"]["calls"] == 1
    # Persistence: a second process with the same cap loads the spend.
    reloaded = EvaluationBudget(tmp_path / "budget-ledger.json", 1.0)
    assert reloaded.snapshot()["spent_cny"] == snapshot["spent_cny"]


def test_missing_usage_is_unknown_never_zero(tmp_path):
    guard = make_budget(tmp_path)
    reservation = guard.reserve([{"role": "user", "content": "hello"}], suite="a2")
    guard.settle(reservation, None)
    snapshot = guard.snapshot()
    assert snapshot["unknown_usage_calls"] == 1
    assert snapshot["spent_cny"] == pytest.approx(reservation.estimated_cny)
    assert snapshot["spent_cny"] > 0
    assert snapshot["input_tokens"] == 0 and snapshot["output_tokens"] == 0


def test_budget_blocks_before_any_request_when_cap_too_small(tmp_path):
    guard = make_budget(tmp_path, cap=1e-9)
    with pytest.raises(BudgetExceeded) as caught:
        guard.reserve([{"role": "user", "content": "x" * 400}], suite="a2")
    assert caught.value.reason == "budget_cap_reached"
    assert guard.requests == 0  # reservation happens before the request
    assert guard.snapshot()["suites"]["a2"]["budget_tripped"] is True


def test_request_limit_is_a_hard_cap(tmp_path):
    guard = make_budget(tmp_path, cap=100.0, max_requests=1)
    guard.reserve([{"role": "user", "content": "x"}], suite="a2")
    with pytest.raises(BudgetExceeded) as caught:
        guard.reserve([{"role": "user", "content": "y"}], suite="a2")
    assert caught.value.reason == "request_limit_reached"


def test_budget_ledger_cap_mismatch_is_refused(tmp_path):
    EvaluationBudget(tmp_path / "budget-ledger.json", 1.0)
    with pytest.raises(ValueError):
        EvaluationBudget(tmp_path / "budget-ledger.json", 2.0)


def test_guarded_planner_blocks_inner_call_before_second_request(tmp_path):
    calls: list = []
    planner = fake_planner(calls)
    guard = make_budget(tmp_path, cap=0.007, max_requests=10)
    guarded = BudgetGuardedPlanner(planner, guard, suite="a2")
    attempt = FakeAttempt()
    asyncio.run(guarded.plan([{"role": "user", "content": "first"}], attempt))
    assert len(calls) == 1
    with pytest.raises(BudgetExceeded):
        asyncio.run(guarded.plan([{"role": "user", "content": "second"}], attempt))
    assert len(calls) == 1  # the inner/HTTP call was blocked by the guard


def test_offline_suite_estimate_is_documented_and_conservative():
    estimate = estimate_suite_budget(50)
    assert estimate["calls_upper"] == 100
    assert estimate["cost_upper_cny"] > 0
    assert "not measured usage" in estimate["note"]
    assert "api-docs.deepseek.com" in estimate["pricing_source"]


def test_token_reservation_is_pessimistic_upper_bound():
    chars = 1000
    assert budget_module.tokens_from_chars(chars) >= chars  # never below one token per char
    assert budget_module.tokens_from_chars(0) == budget_module.MIN_INPUT_TOKENS


def test_balance_check_without_key_does_not_call_network():
    info = budget_module.check_account_balance(Settings(deepseek_key=SecretStr("")))
    assert info == {"ok": False, "error": "deepseek_key_not_configured"}


# ------------------------------------------------------------- M6/A1 metrics

def conversation_record(index: int, *, input_tokens=None, llm_calls=1, attempts=1) -> dict:
    return {
        "id": f"m6-{index:02d}", "phase": "warmup" if index <= 5 else "test",
        "query": f"q{index}", "speaker": "driver", "input_tokens": input_tokens,
        "output_tokens": 40 if isinstance(input_tokens, int) and input_tokens > 0 else (0 if isinstance(input_tokens, int) else None),
        "llm_calls": llm_calls, "model_attempts": attempts,
        "path": "fast" if attempts == 0 else "slow", "status": "success", "ok": True,
        "evidence": {"messages": attempts > 0, "outbound": 1 if llm_calls else 0},
    }


def m6_fixture() -> list[dict]:
    records = []
    for index in range(1, 31):
        if index in {1, 2, 3, 4, 5, 9}:
            records.append(conversation_record(index, input_tokens=0, llm_calls=0, attempts=0))
        elif index == 20:
            records.append(conversation_record(index, input_tokens=None, llm_calls=1, attempts=1))
        elif index == 10:
            records.append(conversation_record(index, input_tokens=700))
        elif index == 15:
            records.append(conversation_record(index, input_tokens=800))
        elif index == 30:
            records.append(conversation_record(index, input_tokens=900))
        else:
            records.append(conversation_record(index, input_tokens=500 + index))
    for probe in range(1, 11):
        records.append({
            "id": f"m6-{30 + probe:02d}", "phase": "probe", "query": "memory",
            "input_tokens": 1000, "output_tokens": 20, "llm_calls": 1, "model_attempts": 1,
            "path": "slow", "status": "success", "ok": probe != 10,
            "failures": [] if probe != 10 else ["probe failed"],
            "evidence": {"messages": True, "outbound": 1},
        })
    return records


def test_m6_a1_checkpoints_use_real_round_numbers_not_provider_index():
    metrics = _m6_a1_metrics(m6_fixture(), measured=True)
    assert metrics["rounds"] == 30 and metrics["warmup_rounds"] == 5 and metrics["test_rounds"] == 25
    assert metrics["checkpoints"]["10"]["id"] == "m6-10"
    assert metrics["checkpoints"]["10"]["input_tokens"] == 700  # not the first provider round
    assert metrics["checkpoints"]["15"]["input_tokens"] == 800
    assert metrics["checkpoints"]["30"]["input_tokens"] == 900
    internal = metrics["internal_observations"]
    assert internal["point_delta_input_tokens"] == 100
    assert internal["point_delta_ratio"] == pytest.approx(0.125)
    assert internal["max_input_tokens_post_warmup_known"] == 900
    assert internal["window_14_16_known_rounds"] == 3
    assert internal["window_28_30_known_rounds"] == 3
    assert internal["within_15_percent_internal"] is True
    assert "m6-01" in internal["real_zero_call_rounds"]
    assert "m6-20" in internal["unknown_usage_rounds"]
    assert metrics["probes"] == 10
    assert metrics["memory_probe_accuracy"] == 0.9
    assert "m6-40" in metrics["probes_failed"]
    curve = metrics["token_curve"]
    assert curve[0]["round"] == 1 and curve[29]["round"] == 30
    assert curve[30]["round"] is None and curve[30]["probe"] == 1
    assert metrics["official_thresholds"]["T"] is None


# ------------------------------------------------------------- A2 metrics

def a2_record(case_id, expected, actual, ok, *, skipped=False, status="success"):
    return {
        "id": case_id, "ok": ok, "skipped": skipped, "status": status,
        "expected_tools": expected, "actual_tools": actual, "failures": [] if ok else ["x"],
        "llm_calls": 1,
    }


def test_a2_reports_tool_selection_and_task_completion_separately():
    records = [
        a2_record("a", ["temperature_set"], ["temperature_set"], False),
        a2_record("b", ["weather_lookup", "music_playback"], ["weather_lookup"], False),
        a2_record("c", ["volume_set"], ["volume_set"], True),
        a2_record("d", ["x"], [], True, skipped=True),
    ]
    metrics = _a2_metrics(records, measured=True)
    assert metrics["tool_selection_correct"] == 2
    assert metrics["tool_selection_denominator"] == 3
    assert metrics["task_completion_correct"] == 1
    assert metrics["task_completion_rate"] == 0.3333
    assert metrics["tool_selection_accuracy"] == 0.6667
    assert metrics["tool_selection_position_accuracy"] == pytest.approx(3 / 4, abs=1e-4)
    assert metrics["cases_skipped"] == 1 and metrics["skipped_ids"][0]["id"] == "d"
    assert metrics["per_case"][0]["tool_selection_detail"][0]["match"] is True


def test_a2_fault_separates_injection_honesty_and_independent_completion():
    records = [
        {**a2_record("f1", ["volume_set"], ["volume_set"], True, status="partial"),
         "fault": {"kind": "tool_failure", "tool": "weather_lookup"}, "injected": True},
        {**a2_record("f2", ["weather_lookup"], [], False, status="failed"),
         "fault": {"kind": "model_timeout"}, "injected": False, "model_fault_injected": True,
         "error": "model_timeout"},
        {**a2_record("f3", [], [], False, status="failed"),
         "fault": {"kind": "tool_failure", "tool": "weather_lookup"}, "injected": False},
    ]
    metrics = _a2_fault_metrics(records, measured=True)
    assert metrics["injected_cases"] == 2
    assert metrics["honest_failure_reported"] == 2
    assert metrics["independent_operation_expected_cases"] == 1
    assert metrics["independent_operation_case_completion_rate"] == 1.0
    assert metrics["independent_operation_completion_rate"] == pytest.approx(1 / 3, abs=1e-4)
    assert metrics["fault_completion_rate"] == pytest.approx(1 / 3, abs=1e-4)
    assert metrics["injection_not_confirmed_ids"] == ["f3"]


# ------------------------------------------------------------- A3/A4 metrics

def test_a3_keeps_ten_continuity_probes_and_failures_in_latency():
    records = []
    for index in range(1, 13):
        records.append({
            "id": f"a3-{index:02d}", "phase": "test", "path": "fast", "expect_no_llm": True,
            "latency_ms": 10.0 * index, "llm_calls": 0, "model_attempts": 0, "ok": index != 12,
            "evidence": {"messages": False},
        })
    for index in range(13, 23):
        records.append({
            "id": f"a3-{index:02d}", "phase": "probe", "path": "slow", "latency_ms": 50.0,
            "llm_calls": 1, "model_attempts": 1, "ok": index != 22,
            "failures": [] if index != 22 else ["miss"], "evidence": {"messages": True},
        })
    metrics = _a3_metrics(records, model_measured=True)
    assert metrics["fast_cases"] == 12
    assert metrics["fast_zero_llm_rate"] == 1.0
    assert metrics["latency_ms"]["samples"] == 12  # failed fast case kept in latency evidence
    assert metrics["continuity_probes"] == 10
    assert metrics["continuity_accuracy"] == 0.9
    assert metrics["probes_failed"] == ["a3-22"]
    assert metrics["dataset_freeze_warning"] is None


def test_a4_paired_comparison_excludes_unknown_usage():
    base = []
    full = []
    for index in range(1, 6):
        tokens = 1000 + index
        base.append({"id": f"a4-{index}", "reset": True, "input_tokens": tokens,
                     "llm_calls": 1, "model_attempts": 1, "ok": True,
                     "expected_tools": ["temperature_set"], "actual_tools": ["temperature_set"],
                     "evidence": {"payload_chars": 2000}})
        full.append({"id": f"a4-{index}", "reset": True,
                     "input_tokens": None if index == 5 else 2 * tokens,
                     "llm_calls": 1, "model_attempts": 1, "ok": index != 4,
                     "expected_tools": ["temperature_set"],
                     "actual_tools": ["temperature_set"] if index != 4 else [],
                     "evidence": {"payload_chars": 4000}})
    metrics = _a4_metrics({"base3": base, "all10": full}, measured=True)
    assert metrics["same_initial_state"] is True
    paired = metrics["paired_comparison"]
    assert paired["paired_cases"] == 5
    assert paired["paired_usage_known"] == 4
    assert paired["unknown_pairs"] == ["a4-5"]
    assert paired["base3_input_tokens_mean_paired"] == pytest.approx((1001 + 1002 + 1003 + 1004) / 4, abs=0.1)
    assert paired["input_token_increase_ratio_paired"] == pytest.approx(1.0, abs=0.001)
    assert metrics["accuracy_comparison"]["tool_selection_base3"] == 1.0
    assert metrics["accuracy_comparison"]["tool_selection_all10"] == 0.8


# ----------------------------------------------------------- datasets frozen

def sha256(path: Path) -> str:
    # Dataset hashing is LF-normalised so Windows CRLF and Linux LF checkouts agree.
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest().upper()


def test_frozen_dataset_manifest_matches_files_and_archive():
    manifest = json.loads((DATASETS / "FROZEN.json").read_text(encoding="utf-8"))
    assert manifest["baseline_commit"] == "ef8c904886d14da7c9b4e3e60cff84986a8bd84e"
    for name, info in manifest["files"].items():
        frozen = DATASETS / f"{name}.jsonl"
        assert frozen.is_file(), name
        assert sha256(frozen) == info["frozen_sha256"]
        if info["original_sha256"] is not None:
            archived = DATASETS / "archive" / f"{name}.original.jsonl"
            assert sha256(archived) == info["original_sha256"]
    a3 = manifest["files"]["a3_fast"]
    assert a3["rows"] == 22 and a3["phases"]["probe"] == 10
    assert a3["phases"]["test"] == 12


def test_datasets_load_with_expected_frozen_counts():
    assert len(load_cases(DATASETS / "m6_a1_30.jsonl")) == 40
    assert len(load_cases(DATASETS / "a2_50.jsonl")) == 50
    assert len(load_cases(DATASETS / "a2_fault.jsonl")) == 10
    a3 = load_cases(DATASETS / "a3_fast.jsonl")
    assert sum(1 for case in a3 if case.phase == "probe") == 10
    semantic = load_cases(DATASETS / "semantic_probes.jsonl")
    assert len(semantic) == 6
    assert "semantic" in SUITES


def test_evidence_index_references_existing_frozen_cases():
    index = json.loads((DATASETS / "evidence_index.json").read_text(encoding="utf-8"))
    ids_by_suite: dict[str, set[str]] = {}
    for key, spec in SUITES.items():
        try:
            ids_by_suite[key] = {case.id for case in load_cases(DATASETS / spec.filename)}
        except ValueError:
            continue
    for facet, payload in index["facets"].items():
        assert payload["cases"], facet
        for reference in payload["cases"]:
            suite = reference["suite"]
            assert suite in ids_by_suite, f"{facet}: unknown suite {suite}"
            assert reference["id"] in ids_by_suite[suite], f"{facet}: missing case {reference['id']}"


# ------------------------------------------------- entrypoint paid safety

def test_s5_report_aggregates_suite_and_keeps_unknown_thresholds(tmp_path):
    from evaluation_adapter import s5_report

    suite_dir = tmp_path / "runs" / "a2"
    suite_dir.mkdir(parents=True)
    metrics = {
        "tool_selection_accuracy": 0.5, "tool_selection_correct": 1,
        "tool_selection_denominator": 2, "task_completion_rate": 0.5,
        "task_completion_correct": 1, "task_completion_denominator": 2,
        "cases_skipped": 0,
        "per_case": [{"id": "case-1", "tool_selection_match": True, "ok": True, "status": "success",
                      "llm_calls": 1}],
    }
    (suite_dir / "metrics-a2.json").write_text(json.dumps(metrics), encoding="utf-8")
    (suite_dir / "run-a2.json").write_text(json.dumps({
        "suite": "a2", "status": "measured", "measured": True, "planner": "live_model",
        "run_mode": "contest", "cases": 1, "cases_passed": 1, "case_pass_rate": 1.0,
        "settings": {"run_mode": "contest", "deepseek_model": "deepseek-flash",
                     "deepseek_thinking": False, "timeout_s": 8.0},
        "budget": {"snapshot_after": {"suites": {"a2": {"calls": 1}}}},
    }), encoding="utf-8")
    (suite_dir / "cases-a2.jsonl").write_text(
        json.dumps({"id": "case-1", "ok": True, "skipped": False, "status": "success"}) + "\n",
        encoding="utf-8")
    built = s5_report.build_report(tmp_path / "runs", label="retest")
    report = built["report"]
    assert report["label"] == "retest"
    assert report["official_score"] is False
    assert report["suites"]["a2"]["status"] == "measured"
    assert report["unknowns"]["T"] is None and report["unknowns"]["T2"] is None
    assert report["datasets"]["files"]["a2_50"]["rows"] == 50
    paths = s5_report.write_report(tmp_path / "out", report, built["chart"])
    markdown = Path(paths["markdown"]).read_text(encoding="utf-8")
    assert "内部自测" in markdown and "retest" in markdown
    assert Path(paths["chart"]).is_file()


def test_entrypoint_refuses_paid_all_suite_or_missing_budget(capsys):
    assert entrypoint.main(["--suite", "all", "--mode", "contest",
                            "--allow-paid-calls", "--budget-cny", "1"]) == 2
    assert entrypoint.main(["--suite", "a2", "--mode", "contest", "--allow-paid-calls"]) == 2
    captured = capsys.readouterr()
    assert "paid_safety_refusals" in captured.err


def test_entrypoint_dry_run_is_offline_and_reports_estimates(capsys):
    assert entrypoint.main(["--suite", "a2", "--mode", "contest", "--dry-run"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True and payload["network_calls"] == 0
    assert payload["estimates"]["a2"]["cost_upper_cny"] > 0


def test_case_ids_filter_supports_minimal_repro(tmp_path):
    rows = [
        {"id": "a2-1", "query": "把主驾的空调温度调到24度",
         "expect": {"tools": ["temperature_set"], "status": ["success"]}},
        {"id": "a2-2", "query": "温度调高两度",
         "expect": {"tools": ["temperature_set"], "status": ["success"]}},
    ]
    (tmp_path / "a2_50.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")
    options = RunOptions(
        mode=Mode.DEV, datasets_dir=tmp_path, output_dir=tmp_path / "out",
        settings=Settings(ledger_path=tmp_path / "ledger.jsonl"), case_ids=["a2-2"],
    )
    result = asyncio.run(run_suite("a2", options))
    assert result["cases"] == 1
    assert result["records"][0]["id"] == "a2-2"
    assert result["case_ids_filter"] == ["a2-2"]


def test_run_suite_budget_guard_stops_before_any_http(tmp_path):
    """A slow case with a tiny cap must stop at reservation time, not after a call."""
    rows = [{"id": "slow-1", "query": "查一下上海天气",
             "expect": {"tools": ["weather_lookup"], "status": ["success"]}}]
    dataset = tmp_path / "slow.jsonl"
    dataset.write_text(json.dumps(rows[0], ensure_ascii=False) + "\n", encoding="utf-8")
    options = RunOptions(
        mode=Mode.CONTEST, catalog="all10", allow_paid_calls=True,
        datasets_dir=tmp_path, output_dir=tmp_path / "out",
        settings=Settings(ledger_path=tmp_path / "ledger.jsonl",
                          deepseek_key=SecretStr("fake-key"), deepseek_model="fake-model"),
        budget_cny=1e-9, budget_ledger=tmp_path / "budget.json", max_requests=5,
    )
    import evaluation_adapter.runner as runner_module

    original_load = runner_module.load_cases
    try:
        runner_module.load_cases = lambda path: [runner.Case(**rows[0])]
        # Point the suite at a temporary file through the loader shim.
        result = asyncio.run(run_suite("a2", replace(options)))
    finally:
        runner_module.load_cases = original_load
    assert result["status"] == "budget_stopped"
    assert result["budget"]["trips"][0]["reason"] == "budget_cap_reached"
    assert result["skipped_by_budget"]
    assert result["budget"]["snapshot_after"]["requests"] == 0
