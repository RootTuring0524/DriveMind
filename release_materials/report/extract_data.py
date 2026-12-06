"""Extract and verify the exact metrics cited by the S6 technical report.

Uses the frozen baseline/retest evidence in the repository; no network or paid
calls. Writes release_materials/report/data/report-data.json.
"""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
S5 = ROOT / "reports" / "evaluation" / "s5"
BASE = S5 / "baseline"
RETEST = S5 / "retest-20261206"
OUT = ROOT / "release_materials" / "report" / "data"
OUT.mkdir(parents=True, exist_ok=True)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


baseline_report = load(S5 / "baseline-summary" / "report.json")
retest_report = load(RETEST / "summary" / "report.json")
baseline_m6 = load(BASE / "m6_a1" / "metrics-m6_a1.json")
retest_m6 = load(RETEST / "m6_a1" / "metrics-m6_a1.json")
baseline_a2 = load(BASE / "a2" / "metrics-a2.json")
retest_a2 = load(RETEST / "a2" / "metrics-a2.json")
baseline_a2f = load(BASE / "a2_fault" / "metrics-a2_fault.json")
retest_a2f = load(RETEST / "a2_fault" / "metrics-a2_fault.json")
baseline_a3 = load(BASE / "a3" / "metrics-a3.json")
retest_a3 = load(RETEST / "a3" / "metrics-a3.json")
baseline_a4 = load(BASE / "a4" / "metrics-a4.json")
retest_a4 = load(RETEST / "a4" / "metrics-a4.json")
baseline_sem = load(BASE / "semantic" / "metrics-semantic.json")
retest_sem = load(RETEST / "semantic" / "metrics-semantic.json")
retest_ledger = load(RETEST / "budget-ledger.json")
baseline_ledger = load(S5 / "budget-ledger-baseline.json")
retest_balance = load(RETEST / "balance-observations.json")
frozen = load(ROOT / "evaluation_adapter" / "datasets" / "FROZEN.json")


def round_row(metrics, number):
    return next(row for row in metrics["rounds_detail"] if row["round"] == number)


def pct(numerator, denominator):
    return round(numerator / denominator * 100, 2)


def main():
    data = {
        "report_version": "2026-12-06",
        "s5_eval_product_sha": "9521a69d13a84f2edefe00e50ed43b4b27d6b7b7",
        "hd_video_candidate_sha": "5fa224b142e6539c0f91e9ec6cea9a34f199e850",
        "final_delivery_sha": "5ba0d6e48572ac3b92755ea581af09f814a56647",
        "product_sha": "9521a69d13a84f2edefe00e50ed43b4b27d6b7b7",
        "evidence_sha": "02e644f2591c3bb2d199efe055fa2877a3fd3c6e",
        "final_ci_run": "47628753655",
        "s5_evidence_archive_ci": "47606570291",
        "pytest_count": 590,
        "e2e_count": 27,
        "s5_evidence_archive_pytest": 583,
        "s5_evidence_archive_e2e": 22,
        "baseline_product_sha": "ef8c904886d14da7c9b4e3e60cff84986a8bd84e",
        "baseline_evidence_commit": "56f16e02966dcb0c6db378dacac72e409f508945",
        "in_evaluation": {
            "mode": "contest",
            "model": "deepseek-flash",
            "thinking": "disabled",
            "timeout_s": 8.0,
            "business": "Mock / self-authored fixtures",
            "official_thresholds": None,
            "disclaimer": "内部自测，不是赛事官方评分；官方 T0/T/T2 未知。",
        },
        "m6_a1": {
            "baseline_cases_passed": baseline_report["suites"]["m6_a1"]["cases_passed"],
            "baseline_cases": baseline_report["suites"]["m6_a1"]["cases"],
            "retest_cases_passed": retest_report["suites"]["m6_a1"]["cases_passed"],
            "retest_cases": retest_report["suites"]["m6_a1"]["cases"],
            "baseline_probe_accuracy": baseline_m6["memory_probe_accuracy"],
            "retest_probe_accuracy": retest_m6["memory_probe_accuracy"],
            "baseline_probes_failed": baseline_m6["probes_failed"],
            "retest_probes_failed": retest_m6["probes_failed"],
            "rounds": 30,
            "warmup": 5,
            "test": 25,
            "probes": 10,
            "baseline_checkpoints": {
                "10": round_row(baseline_m6, 10)["input_tokens"],
                "15": round_row(baseline_m6, 15)["input_tokens"],
                "29": round_row(baseline_m6, 29)["input_tokens"],
                "30": round_row(baseline_m6, 30)["input_tokens"],
            },
            "retest_checkpoints": {
                "10": round_row(retest_m6, 10)["input_tokens"],
                "15": round_row(retest_m6, 15)["input_tokens"],
                "29": round_row(retest_m6, 29)["input_tokens"],
                "30": round_row(retest_m6, 30)["input_tokens"],
            },
            "round29_reduction_pct": round((1 - round_row(retest_m6, 29)["input_tokens"]
                                            / round_row(baseline_m6, 29)["input_tokens"]) * 100, 2),
            "baseline_post25_max": baseline_m6["internal_observations"]["max_input_tokens_post_warmup_known"],
            "retest_post25_max": retest_m6["internal_observations"]["max_input_tokens_post_warmup_known"],
            "baseline_window": {
                "mean_14_16": baseline_m6["internal_observations"]["window_14_16_mean_input_tokens"],
                "mean_28_30": baseline_m6["internal_observations"]["window_28_30_mean_input_tokens"],
                "ratio": baseline_m6["internal_observations"]["window_delta_ratio"],
            },
            "retest_window": {
                "mean_14_16": retest_m6["internal_observations"]["window_14_16_mean_input_tokens"],
                "mean_28_30": retest_m6["internal_observations"]["window_28_30_mean_input_tokens"],
                "ratio": retest_m6["internal_observations"]["window_delta_ratio"],
            },
            "baseline_zero_call_rounds": baseline_m6["internal_observations"]["real_zero_call_rounds"],
            "retest_zero_call_rounds": retest_m6["internal_observations"]["real_zero_call_rounds"],
            "baseline_unknown_usage_rounds": baseline_m6["unknown_usage_rounds"],
            "retest_unknown_usage_rounds": retest_m6["unknown_usage_rounds"],
            "baseline_round29_payload": {
                "tools_count": 26, "tools_chars": 15070, "messages_chars": 18303,
                "source": "baseline ledger attempt analysis",
            },
            "retest_round29_payload": {
                "tools_count": 2, "tools_chars": 1021, "messages_chars": 3686,
                "source": "retest ledger attempt analysis",
            },
        },
        "a2": {
            "baseline_tool_correct": baseline_a2["tool_selection_correct"],
            "baseline_cases": baseline_a2["tool_selection_denominator"],
            "baseline_tool_accuracy": baseline_a2["tool_selection_accuracy"],
            "retest_tool_correct": retest_a2["tool_selection_correct"],
            "retest_cases": retest_a2["tool_selection_denominator"],
            "retest_tool_accuracy": retest_a2["tool_selection_accuracy"],
            "baseline_task_correct": baseline_a2["task_completion_correct"],
            "baseline_task_accuracy": baseline_a2["task_completion_rate"],
            "retest_task_correct": retest_a2["task_completion_correct"],
            "retest_task_accuracy": retest_a2["task_completion_rate"],
            "skipped": retest_a2["cases_skipped"],
            "position_accuracy": retest_a2["tool_selection_position_accuracy"],
            "failures": ["a2-13"],
        },
        "a2_fault": {
            "cases": 10,
            "baseline_injected": baseline_a2f["injected_cases"],
            "retest_injected": retest_a2f["injected_cases"],
            "retest_injected_rate": retest_a2f["injected_confirmation_rate"],
            "retest_honest_rate": retest_a2f["honest_failure_rate"],
            "retest_independent_cases": retest_a2f["independent_operation_completed_cases"],
            "retest_independent_cases_denominator": retest_a2f["independent_operation_expected_cases"],
            "retest_independent_steps": retest_a2f["independent_operation_completed_steps"],
            "retest_independent_steps_denominator": retest_a2f["independent_operation_expected_steps"],
            "retest_expectation_pass_rate": retest_a2f["fault_completion_rate"],
            "note": "如实告知/独立完成分别报告，不把故障预期全通过称为完整任务成功。",
        },
        "a3": {
            "fast_cases": 12,
            "retest_fast_zero_llm_rate": retest_a3["fast_zero_llm_rate"],
            "baseline_latency": baseline_a3["latency_ms"],
            "retest_latency": retest_a3["latency_ms"],
            "baseline_continuity": baseline_a3["continuity_accuracy"],
            "retest_continuity": retest_a3["continuity_accuracy"],
            "retest_probes": retest_a3["continuity_probes"],
            "retest_probes_failed": retest_a3["probes_failed"],
            "note": "内部 TurnResult.latency_ms，不是浏览器端到端响应耗时。",
        },
        "a4": {
            "paired_cases": retest_a4["paired_comparison"]["paired_cases"],
            "paired_usage_known": retest_a4["paired_comparison"]["paired_usage_known"],
            "baseline_paired_mean": baseline_a4["paired_comparison"]["base3_input_tokens_mean_paired"],
            "retest_paired_mean": retest_a4["paired_comparison"]["base3_input_tokens_mean_paired"],
            "retest_increase_ratio": retest_a4["paired_comparison"]["input_token_increase_ratio_paired"],
            "retest_tool_base3": retest_a4["accuracy_comparison"]["tool_selection_base3"],
            "retest_tool_all10": retest_a4["accuracy_comparison"]["tool_selection_all10"],
            "retest_task_base3": retest_a4["accuracy_comparison"]["task_completion_base3"],
            "retest_task_all10": retest_a4["accuracy_comparison"]["task_completion_all10"],
            "baseline_increase_ratio": baseline_a4["paired_comparison"]["input_token_increase_ratio_paired"],
            "note": "仅代表本组 10 条同组指令；含真实零调用配对。",
        },
        "semantic": {
            "baseline_cases_passed": baseline_report["suites"]["semantic"]["cases_passed"],
            "retest_cases_passed": retest_report["suites"]["semantic"]["cases_passed"],
            "cases": 6,
            "baseline_tool_accuracy": baseline_sem["tool_selection_accuracy"],
            "retest_tool_accuracy": retest_sem["tool_selection_accuracy"],
            "retest_task_accuracy": retest_sem["task_completion_rate"],
            "failures": ["sem-04", "sem-06"],
            "policy_notes": {
                "sem-04": "新 D-014 安全策略下无播放/音量语境时澄清；冻结旧期望仍按失败记录。",
                "sem-06": "实际工具顺序正确；冻结期望编码差异导致形状失败，未修改。",
            },
        },
        "a5": {
            "scripted_component": "10/10",
            "old_browser_evidence": "10/10（旧版本真实浏览器证据，含重跑；不是最终完整端到端）",
            "final_e2e": "not measured in this retest",
            "note": "scripted 组件不能冒充浏览器端到端成绩。",
        },
        "budget": {
            "retest_cap_cny": retest_ledger["cap_cny"],
            "retest_calls": retest_ledger["calls"],
            "retest_requests": retest_ledger["requests"],
            "retest_input_tokens": retest_ledger["input_tokens"],
            "retest_output_tokens": retest_ledger["output_tokens"],
            "retest_cache_hit": retest_ledger["cache_hit_tokens"],
            "retest_cache_miss": retest_ledger["cache_miss_tokens"],
            "retest_estimated_cny": retest_ledger["spent_cny"],
            "retest_unknown_usage_calls": retest_ledger["unknown_usage_calls"],
            "baseline_estimated_cny": baseline_ledger["spent_cny"],
            "balance_observations": retest_balance["observations"],
            "balance_note": "余额为共享账户只读观察，含其他切片/计费时点；实际账单以供应商控制台为准。",
            "preflight_requests": 2,
        },
        "datasets": {
            "manifest": frozen["baseline_commit"],
            "files": {
                name: {"frozen_sha256": info["frozen_sha256"], "rows": info["rows"],
                       "phases": info["phases"]}
                for name, info in frozen["files"].items()
            },
        },
        "real_vs_mock": {
            "real": [
                "最终复测真实 DeepSeek Flash（thinking disabled）规划请求与真实 usage",
                "S4 Windows 历史实测：真实高德地图/POI、云 Paraformer ASR、CosyVoice TTS",
                "S5 前端历史浏览器验收：真实模型生成列表与浏览器 TTS（M5 试听）",
            ],
            "mock": [
                "contest 业务数据为自造 Mock（餐厅/加油站/充电站/停车/电影/行程/手册等）",
                "音乐、车辆、票务/座位均为模拟，无真实交易",
                "A5 scripted 组件为离线 seed 视图，不是浏览器端到端",
            ],
        },
        "failures": [
            "a2-13：显式城市 + 地标 near 的 Mock 组合仍无结构化加油站；工具选择正确（已接受为非阻塞）",
            "sem-04：旧冻结期望 vs 新 D-014 安全策略，产品正确澄清；保留失败并单列策略差异",
            "sem-06：冻结期望工具形状编码差异；实际工具顺序正确",
        ],
    }

    # required-value assertions (fail loudly rather than write wrong numbers)
    assert data["m6_a1"]["baseline_cases_passed"] == 38
    assert data["m6_a1"]["retest_cases_passed"] == 40
    assert data["m6_a1"]["baseline_probe_accuracy"] == 0.9
    assert data["m6_a1"]["retest_probe_accuracy"] == 1.0
    assert data["m6_a1"]["baseline_checkpoints"]["29"] == 4521
    assert data["m6_a1"]["retest_checkpoints"]["29"] == 1289
    assert data["m6_a1"]["round29_reduction_pct"] == 71.49
    assert data["m6_a1"]["baseline_post25_max"] == 4521
    assert data["m6_a1"]["retest_post25_max"] == 2219
    assert data["m6_a1"]["retest_checkpoints"] == {"10": 1647, "15": 1962, "29": 1289, "30": 0}
    assert data["a2"]["baseline_tool_correct"] == 47 and data["a2"]["baseline_cases"] == 50
    assert data["a2"]["retest_tool_correct"] == 50 and data["a2"]["retest_cases"] == 50
    assert data["a2"]["baseline_task_correct"] == 46 and data["a2"]["retest_task_correct"] == 49
    assert data["a2_fault"]["retest_injected"] == 10
    assert data["a2_fault"]["retest_honest_rate"] == 1.0
    assert data["a2_fault"]["retest_independent_cases"] == 5
    assert data["a3"]["fast_cases"] == 12 and data["a3"]["retest_fast_zero_llm_rate"] == 1.0
    assert data["a3"]["retest_latency"]["mean"] == 0.301
    assert abs(data["a3"]["retest_latency"]["p95"] - 0.69115) < 1e-6
    assert data["a3"]["retest_latency"]["max"] == 0.783
    assert data["a3"]["retest_continuity"] == 1.0
    assert data["a4"]["paired_cases"] == 10 and data["a4"]["retest_increase_ratio"] == 0.0
    assert data["a4"]["retest_tool_base3"] == 1.0 and data["a4"]["retest_tool_all10"] == 1.0
    assert data["budget"]["retest_calls"] == 100
    assert data["budget"]["retest_input_tokens"] == 130657
    assert data["budget"]["retest_output_tokens"] == 4088
    assert abs(data["budget"]["retest_estimated_cny"] - 0.32635998) < 1e-9
    assert data["pytest_count"] == 590 and data["e2e_count"] == 27
    assert data["s5_evidence_archive_pytest"] == 583 and data["s5_evidence_archive_e2e"] == 22
    assert data["s5_evidence_archive_ci"] == "47606570291"
    assert data["final_ci_run"] == "47628753655"
    assert data["final_delivery_sha"] == "5ba0d6e48572ac3b92755ea581af09f814a56647"
    assert data["hd_video_candidate_sha"] == "5fa224b142e6539c0f91e9ec6cea9a34f199e850"
    assert data["s5_eval_product_sha"] == "9521a69d13a84f2edefe00e50ed43b4b27d6b7b7"

    (OUT / "report-data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
    print("report-data.json written and required values verified")
    print("round29 reduction:", data["m6_a1"]["round29_reduction_pct"])
    print("retest cost:", data["budget"]["retest_estimated_cny"])
    print("dataset files:", len(data["datasets"]["files"]))


if __name__ == "__main__":
    main()
