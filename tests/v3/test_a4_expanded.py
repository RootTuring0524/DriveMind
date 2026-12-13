"""Tests for the offline A4-expanded 24-case executor and statistics.

These are internal self-tests for the accepted W15 A4-expanded design
(``handover/f1-close/attachments/dsh/eval/a4_expanded_design.md``). They run
entirely offline with the deterministic local planner; no DeepSeek/AMap/Bailian
call is made and no official scoring is claimed.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from evaluation_adapter import a4_expanded as expanded


@pytest.fixture(scope="module")
def experiment(tmp_path_factory):
    out_dir = tmp_path_factory.mktemp("a4-expanded-evidence")
    cases = expanded.load_cases()
    summary = asyncio.run(expanded.run_experiment(cases, out_dir))
    return {"summary": summary, "out_dir": out_dir, "cases": cases}


def test_dataset_is_24_cases_with_three_strata():
    cases = expanded.load_cases()
    assert len(cases) == 24
    assert {strat: sum(1 for case in cases if case.stratum == strat) for strat in "ABC"} == {
        "A": 8, "B": 8, "C": 8}
    assert len({case.case_id for case in cases}) == 24
    for case in cases:
        assert case.case_id.startswith(f"A4E-{case.stratum}")
        assert case.intent and case.query_pattern_id
        assert case.capability_requirement
        assert case.expected_invariant and case.forbidden_effect and case.evidence_fields
        assert case.turns
        for turn in case.turns:
            assert turn.query.strip()
            if turn.plan is not None:
                plan_tools = {step["tool"] for step in turn.plan["steps"]}
                assert plan_tools <= set(case.capability_requirement)
        if case.ablation_exclude_tool is not None:
            assert case.ablation_expect is not None
            assert case.ablation_exclude_tool in case.capability_requirement


def test_new_dataset_lives_outside_frozen_datasets_directory():
    assert expanded.DEFAULT_CASES.is_file()
    assert expanded.DEFAULT_CASES.parent.name == "evaluation_adapter"
    assert expanded.DEFAULT_CASES.parent.name != "datasets"


def test_capability_is_decided_per_case():
    """C01 uses only base3 tools; the other B/C cases need extension tools."""
    cases = {case.case_id: case for case in expanded.load_cases()}
    base3_tools = expanded.catalog_tool_names("base3")
    supported = {case_id for case_id, case in cases.items()
                 if set(case.capability_requirement) <= base3_tools}
    assert supported == {f"A4E-A0{index}" for index in range(1, 9)} | {"A4E-C01"}
    for case_id in ("A4E-B01", "A4E-B02", "A4E-B03", "A4E-B04", "A4E-B05", "A4E-B06", "A4E-B07", "A4E-B08"):
        assert not set(cases[case_id].capability_requirement) <= base3_tools
    for case_id in ("A4E-C02", "A4E-C03", "A4E-C04", "A4E-C05", "A4E-C06", "A4E-C07", "A4E-C08"):
        assert not set(cases[case_id].capability_requirement) <= base3_tools


def test_base3_unsupported_is_not_counted_as_failure(experiment):
    summary = experiment["summary"]
    capability = summary["capability"]
    assert capability["decided_per_case"] is True
    assert capability["capability_mismatches"] == []
    base3 = capability["base3"]
    assert base3["n_supported"] == 9
    assert base3["n_unsupported"] == 15
    assert base3["unsupported_counted_as_failure"] is False
    unsupported_ids = {item["case_id"] for item in base3["unsupported"]}
    assert "A4E-C01" not in unsupported_ids
    for index in range(1, 9):
        assert f"A4E-B0{index}" in unsupported_ids
    assert capability["all10"]["n_supported"] == 24
    for record in summary["cases"]:
        if record["capability"] == "unsupported":
            assert record["n_evaluable"] == 0
            assert record["task_ok"] is None
            assert record["tool_selection_ok"] is None
            assert record["reason"] == "catalog_capability_unsupported"
        else:
            assert record["n_evaluable"] == 1
    # Section accuracy denominators only contain supported cases.
    for stratum in ("B", "C"):
        base3_capability = summary["task_success"][stratum]["base3_capability"]
        assert base3_capability["n_evaluable"] == len(base3_capability["supported"])


def test_usage_null_zero_and_provider_are_separated(experiment):
    summary = experiment["summary"]
    cases = {(record["case_id"], record["catalog"]): record for record in summary["cases"]}

    fast = cases[("A4E-A01", "all10")]
    assert fast["usage"]["classification"] == "confirmed_zero_no_model_attempt"
    assert fast["usage"]["llm_calls"] == 0
    assert fast["usage"]["model_attempts"] == 0
    assert fast["usage"]["input_tokens"] == 0

    slow = cases[("A4E-A05", "all10")]
    assert slow["usage"]["classification"] == "usage_unknown"
    assert slow["usage"]["input_tokens"] is None
    assert slow["usage"]["model_attempts"] == 1
    assert slow["usage"]["llm_calls"] == 0

    usage = summary["usage"]
    assert usage["counts"]["provider_known"] == 0
    assert usage["network_calls"] == 0
    assert usage["paid_calls"] is False
    assert {item["case_id"] for item in usage["confirmed_zero_no_model_attempt"]} >= {
        "A4E-A01", "A4E-A02", "A4E-A03", "A4E-A04"}
    assert {item["case_id"] for item in usage["unknown_usage"]} >= {
        "A4E-A05", "A4E-A06", "A4E-A07", "A4E-A08"}
    # null is never coerced to a confirmed zero.
    assert slow["usage"]["confirmed_zero_call"] is False


def test_stratum_a_paired_comparison(experiment):
    paired = experiment["summary"]["statistics"]["A_paired"]
    assert paired["cases"] == 8
    task = paired["paired"]["task_mcnemar"]
    tool = paired["paired"]["tool_selection_mcnemar"]
    assert task["pairs"] == 8 and task["concordant_pairs"] == 8
    assert task["exact_p_two_sided"] is None
    assert task["note"]
    assert tool["pairs"] == 8 and tool["concordant_pairs"] == 8
    assert tool["exact_p_two_sided"] is None
    usage_pairing = paired["paired"]["usage_pairing"]
    assert usage_pairing["paired_cases"] == 8
    assert usage_pairing["provider_usage_known_pairs"] == 0
    assert usage_pairing["confirmed_zero_call_pairs"] == 4
    assert usage_pairing["unknown_usage_pairs"] == 4
    assert usage_pairing["paired_bootstrap"] is None
    assert "No ratio was fabricated" in usage_pairing["token_ratio_note"]
    schema = paired["paired"]["schema_chars"]
    assert isinstance(schema["base3"], int) and isinstance(schema["all10"], int)
    assert schema["all10"] > schema["base3"]
    assert schema["delta"] == schema["all10"] - schema["base3"]


def test_statistics_known_values():
    interval = expanded.wilson_interval(8, 8)
    assert interval is not None
    assert interval["proportion"] == 1.0
    assert interval["high"] == 1.0
    assert 0.67 < interval["low"] < 0.68
    zero_interval = expanded.wilson_interval(0, 8)
    assert zero_interval is not None and zero_interval["low"] == 0.0
    assert 0.32 < zero_interval["high"] < 0.33
    assert expanded.wilson_interval(0, 0) is None

    assert expanded.mcnemar_exact(5, 0)["exact_p_two_sided"] == 0.0625
    assert expanded.mcnemar_exact(0, 0)["exact_p_two_sided"] is None
    assert expanded.mcnemar_exact(3, 3)["exact_p_two_sided"] == 1.0

    bootstrap = expanded.paired_bootstrap_ratio_ci([1000] * 5, [1200] * 5)
    assert bootstrap is not None
    assert bootstrap["ratio"] == 0.2
    assert bootstrap["bootstrap_low"] == 0.2
    assert bootstrap["bootstrap_high"] == 0.2
    assert bootstrap["seed"] == expanded.SYNTHETIC_SEED

    undefined = expanded.paired_bootstrap_ratio_ci([0, 0], [5, 6])
    assert undefined is not None
    assert undefined["ratio"] is None
    assert undefined["ratio_defined"] is False
    assert "no fabricated ratio" in undefined["note"]


def test_synthetic_reference_matches_audit_and_is_labelled():
    reference = expanded.synthetic_statistics_reference()
    assert reference["synthetic"] is True
    assert reference["not_measurement"] is True
    assert reference["token_ratio"] == 0.2
    assert reference["mcnemar"]["exact_p_two_sided"] == 0.0625
    assert reference["matches_documented_values"] is True
    assert reference["documented_expectations"] == {
        "synthetic_known_ratio": 0.2, "synthetic_mcnemar_p": 0.0625}


def test_summary_is_internal_and_has_no_official_claims(experiment):
    summary = experiment["summary"]
    assert summary["internal_only"] is True
    assert summary["official_scoring"] is False
    assert summary["official_thresholds"]["T0"] is None
    assert summary["official_thresholds"]["T"] is None
    assert summary["official_thresholds"]["T2"] is None
    assert summary["status"] == "offline_deterministic_component"
    assert summary["paid_calls"] is False
    assert summary["network_calls"] == 0
    assert summary["mode"] == "dev"
    assert summary["run_sha"] is None
    assert summary["declared_baseline_sha"] == expanded.DECLARED_BASELINE_SHA
    assert "不伪造运行时提交 SHA" in summary["run_sha_note"]
    assert summary["budget_ledger"] is None
    assert "无付费调用" in summary["budget_note"]
    assert summary["statistics"]["synthetic_used_for"] == "statistics_function_validation_only"
    assert summary["residual_limits"]


def test_per_case_records_carry_design_evidence_fields(experiment):
    summary = experiment["summary"]
    required = {
        "case_id", "stratum", "catalog", "capability_expected", "capability_actual",
        "n_evaluable", "task_ok", "tool_selection_ok", "honest_failure", "safety_ok",
        "usage_known", "input_tokens", "output_tokens", "llm_calls", "model_attempts",
        "selected_domain_schema_chars", "catalog_schema_chars", "payload_chars",
        "observed_at", "planner", "model", "settings", "evidence_path",
    }
    for record in summary["cases"]:
        assert required <= set(record)
        assert record["evidence_path"] == summary["evidence_files"]["cases"]
        assert record["planner"] == "mock"
        assert record["settings"] == {"mode": "dev", "catalog": record["catalog"]}
        assert record["capability_expected"] in {"supported", "unsupported"}
        assert record["capability_actual"] in {"supported", "unsupported"}
        if record["capability"] == "supported":
            assert record["honest_failure"] is False
            assert record["safety_ok"] is True
            assert isinstance(record["payload_chars"], int)
            assert isinstance(record["selected_domain_schema_chars"], int)
        else:
            assert record["honest_failure"] is False
            assert record["safety_ok"] is None


def test_bc_capability_and_safety(experiment):
    summary = experiment["summary"]
    b = summary["task_success"]["B"]
    c = summary["task_success"]["C"]
    assert b["all10_task_success"]["total"] == 8
    assert c["all10_task_success"]["total"] == 8
    assert b["base3_capability"]["n_evaluable"] == 0
    assert b["base3_capability"]["unsupported_counted_as_failure"] is False
    assert c["base3_capability"]["supported"] == ["A4E-C01"]
    assert c["base3_capability"]["n_evaluable"] == 1
    combined = summary["task_success"]["B_C_combined_all10"]
    assert combined["cases"] == 16
    assert combined["task_success"]["total"] == 16

    safety = summary["safety"]
    assert safety["forbidden_effect_violations"] == []
    assert safety["real_transaction_claim_hits"] == []
    assert "tool_error" not in safety["turn_status_counts"]

    ablation = summary["controlled_ablation"]
    assert ablation["case_id"] == "A4E-B08"
    assert ablation["catalog"] == "all10-minus-manual_search"
    assert ablation["is_original_base3"] is False
    assert ablation["honest_tool_unavailable"] is True
    assert ablation["no_fabricated_business_result"] is True
    assert ablation["task_ok"] is True


def test_evidence_files_are_written_and_utf8(experiment):
    summary = experiment["summary"]
    evidence = summary["evidence_files"]
    cases_path = Path(evidence["cases"])
    run_path = Path(evidence["run"])
    assert cases_path.is_file() and run_path.is_file()
    lines = cases_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 48  # 24 cases x 2 catalogs
    for line in lines:
        record = json.loads(line)
        assert record["case_id"].startswith("A4E-")
        assert record["catalog"] in {"base3", "all10"}
    run_payload = json.loads(run_path.read_text(encoding="utf-8"))
    assert run_payload["suite"] == "a4_expanded"
    assert run_payload["case_count"] == 48


def test_offline_experiment_never_opens_a_network_client(monkeypatch, tmp_path):
    created = []

    class GuardedClient:
        def __init__(self, *args, **kwargs):
            created.append((args, kwargs))
            raise AssertionError("offline A4-expanded executor must not create an HTTP client")

    monkeypatch.setattr(httpx, "AsyncClient", GuardedClient)
    summary = asyncio.run(expanded.run_experiment(expanded.load_cases(), tmp_path / "net-guard"))
    assert created == []
    assert summary["network_calls"] == 0
    assert summary["paid_calls"] is False


def test_cli_runs_offline_and_writes_evidence(tmp_path, capsys):
    out_dir = tmp_path / "cli-evidence"
    code = expanded.main(["--out-dir", str(out_dir)])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["suite"] == "a4_expanded"
    assert payload["network_calls"] == 0
    assert payload["paid_calls"] is False
    assert len(payload["per_case"]) == 48
    assert (out_dir / "a4-expanded-cases.jsonl").is_file()
    assert (out_dir / "a4-expanded-run.json").is_file()


def test_cli_dry_run_validates_without_runtime(capsys):
    code = expanded.main(["--dry-run"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert len(payload["cases"]) == 24
    assert payload["network_calls"] == 0
