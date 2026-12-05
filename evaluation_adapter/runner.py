"""Internal self-evaluation suites for DriveMind V3.

These suites are **internal self-tests**, not the organiser's official scoring
protocol. Unknown official thresholds (T0, T, T2, statistical windows and the
exact contest protocol) stay ``null``. The runner never invents real model
usage: missing provider tokens stay unknown, fast-path turns that really made
no model attempt report zero, and any suite that needs a real LLM is marked
``blocked`` unless the caller explicitly authorises paid calls and credentials
are configured. Business data marked ``mock`` is self-authored fixture data.
"""

from __future__ import annotations

import json
import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Fault, Mode, Plan, TurnRequest, ViewReference
from drivemind.core.runtime import Runtime

DATASETS = Path(__file__).resolve().parent / "datasets"

ROW_KEYS = {"id", "query", "phase", "speaker", "input_source", "reset", "fault", "ui", "seed", "plan", "expect"}
PHASES = {"warmup", "test", "probe"}
EXPECT_KEYS = {
    "tools", "status", "path", "vehicle", "reply_contains", "reply_excludes", "error",
    "no_llm", "sorted_by", "view_min_items", "injected", "fault_reported", "usage_known",
    "ui_target",
}
STATUSES = {"success", "partial", "failed", "clarify"}
PATHS = {"fast", "slow", "fallback", "ui"}


@dataclass(frozen=True)
class SuiteSpec:
    key: str
    filename: str
    title: str
    requires_model: bool
    catalog: str
    detail: str


SUITES: dict[str, SuiteSpec] = {
    "m6_a1": SuiteSpec(
        "m6_a1", "m6_a1_30.jsonl", "M6/A1 30 轮曲线与记忆探针", True, "all10",
        "每轮实际 messages/usage、输入 token 曲线、30 轮后 10 条记忆探针；官方 T0/T/T2 未公布。",
    ),
    "a2": SuiteSpec(
        "a2", "a2_50.jsonl", "A2 通用 50 条工具选择", True, "all10",
        "50 条十域/跨域/干扰指令的工具选择正确率；需真实模型，替身模式不产出正式口径。",
    ),
    "a2_fault": SuiteSpec(
        "a2_fault", "a2_fault.jsonl", "A2 故障注入 10 条", True, "all10",
        "工具故障/模型超时/模型错误的如实告知与独立步骤完成情况；内部口径。",
    ),
    "a3": SuiteSpec(
        "a3", "a3_fast.jsonl", "A3 快路径时延/账本/衔接", False, "all10",
        "快路径时延与零 LLM 调用可度量；记忆衔接探针需真实模型。",
    ),
    "a4": SuiteSpec(
        "a4", "a4_group.jsonl", "A4 3→10 域同组对照", True, "both",
        "同一组指令分别在 base3/all10 运行，比较真实 usage 与选择正确率；无真实模型时只给 payload 估算。",
    ),
    "a5": SuiteSpec(
        "a5", "a5_ui.jsonl", "A5 界面顺序/属性指代", False, "all10",
        "组件级：脚本化 seed 结果视图后，纯本地 UI 解析的命中率（含重排与属性选择）。",
    ),
}


@dataclass(frozen=True)
class Case:
    id: str
    query: str
    phase: str = "test"
    speaker: str = "driver"
    input_source: str = "text"
    reset: bool = False
    fault: Fault | None = None
    ui: dict[str, Any] | None = None
    seed: dict[str, Any] | None = None
    plan: dict[str, Any] | None = None
    expect: dict[str, Any] = field(default_factory=dict)


def _fail(path: Path, number: int, message: str) -> ValueError:
    return ValueError(f"{path.name}:{number}: {message}")


def load_cases(path: Path) -> list[Case]:
    """Load and validate one JSONL suite file."""
    if not path.is_file():
        raise ValueError(f"Missing evaluation dataset: {path}")
    cases: list[Case] = []
    identifiers: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            raise _fail(path, number, f"invalid JSON ({exc})") from exc
        if not isinstance(raw, dict):
            raise _fail(path, number, "row must be an object")
        unknown = set(raw) - ROW_KEYS
        if unknown:
            raise _fail(path, number, f"unknown keys {sorted(unknown)}")
        case_id = raw.get("id")
        if not isinstance(case_id, str) or not case_id or not all(
            character.isalnum() or character in "_-" for character in case_id
        ):
            raise _fail(path, number, "id must be a safe identifier")
        if case_id in identifiers:
            raise _fail(path, number, f"duplicate id {case_id}")
        identifiers.add(case_id)
        query = raw.get("query")
        if not isinstance(query, str) or not query.strip():
            raise _fail(path, number, "query must be a non-empty string")
        phase = raw.get("phase", "test")
        if phase not in PHASES:
            raise _fail(path, number, f"invalid phase {phase!r}")
        speaker = raw.get("speaker", "driver")
        if speaker not in {"driver", "passenger"}:
            raise _fail(path, number, f"invalid speaker {speaker!r}")
        input_source = raw.get("input_source", "text")
        if input_source not in {"text", "transcript"}:
            raise _fail(path, number, f"invalid input_source {input_source!r}")
        if not isinstance(raw.get("reset", False), bool):
            raise _fail(path, number, "reset must be boolean")
        fault = raw.get("fault")
        fault_model = Fault.model_validate(fault) if fault is not None else None
        ui = raw.get("ui")
        if ui is not None and (not isinstance(ui, dict) or ui.get("view") != "latest"
                               or not isinstance(ui.get("visible_ids"), list)):
            raise _fail(path, number, "ui must use {view: latest, visible_ids: [...]}")
        seed = raw.get("seed")
        if seed is not None:
            if not isinstance(seed, dict) or not isinstance(seed.get("query"), str) or not isinstance(seed.get("plan"), dict):
                raise _fail(path, number, "seed must be {query: str, plan: {...}}")
        plan = raw.get("plan")
        if plan is not None and not isinstance(plan, dict):
            raise _fail(path, number, "plan must be an object")
        expect = raw.get("expect")
        if not isinstance(expect, dict):
            raise _fail(path, number, "expect must be an object")
        unknown_expect = set(expect) - EXPECT_KEYS
        if unknown_expect:
            raise _fail(path, number, f"unknown expect keys {sorted(unknown_expect)}")
        cases.append(Case(
            id=case_id, query=query, phase=phase, speaker=speaker, input_source=input_source,
            reset=bool(raw.get("reset", False)), fault=fault_model, ui=ui, seed=seed, plan=plan,
            expect=expect,
        ))
    return cases


def expected_tools(expect: dict[str, Any]) -> set[str]:
    tools: set[str] = set()
    for entry in expect.get("tools", []):
        if isinstance(entry, str):
            tools.add(entry)
        else:
            tools.update(entry)
    return tools


def registry_tool_names(registry) -> set[str]:
    """Read registered tool names on both the S2 and S3 registry surfaces."""
    listing = getattr(registry, "names", None)
    if callable(listing):
        return set(listing())
    return {schema["name"] for schema in registry.schemas()}


class ScriptedPlanner:
    """Test-only planner used to seed a view for component UI measurements.

    It never runs in product mode and every component result is labelled as
    such. It proves the adapter/UI-resolution pipeline, not model quality.
    """

    provider = "mock"
    model = "scripted-evaluation-fixture"

    def __init__(self) -> None:
        self.next_plan: Plan | None = None

    async def plan(self, messages: list[dict], attempt) -> Plan:  # noqa: ARG002 - protocol signature
        plan = self.next_plan or Plan()
        return Plan.model_validate(plan.model_dump())


def _percentile(values: Sequence[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower, upper = math.floor(position), math.ceil(position)
    if lower == upper:
        return ordered[int(position)]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _mean(values: Sequence[float]) -> float | None:
    return round(statistics.fmean(values), 3) if values else None


def _sorted_by_view(result, attribute_name: str) -> tuple[bool, str]:
    if result.view is None:
        return False, "no result view"
    card = next((card for card in result.view.cards.values()
                 if card.data is not None and card.data.items), None)
    if card is None:
        return False, "no structured items"
    values: list[float] = []
    for item in card.data.items:
        value = item.attributes.get(attribute_name)
        if value is None:
            value = getattr(item, attribute_name, None)
        if type(value) in (int, float):
            values.append(float(value))
    if len(values) < 2:
        return False, f"not enough numeric {attribute_name} values"
    return values == sorted(values), f"{attribute_name} not ascending: {values}"


def check_expect(result, expect: dict[str, Any]) -> list[str]:
    """Return a list of human-readable expectation failures (empty = pass)."""
    failures: list[str] = []
    actual = [item.tool for item in result.actual_calls]
    if "tools" in expect:
        expected = expect["tools"]
        if not isinstance(expected, list):
            failures.append("expect.tools must be a list")
        elif len(expected) != len(actual):
            failures.append(f"tools expected {expected} got {actual}")
        else:
            for index, entry in enumerate(expected):
                allowed = [entry] if isinstance(entry, str) else list(entry)
                if actual[index] not in allowed:
                    failures.append(f"step {index + 1}: expected one of {allowed} got {actual[index]}")
    if "status" in expect and result.status not in expect["status"]:
        failures.append(f"status {result.status} not in {expect['status']}")
    if "path" in expect and result.path not in expect["path"]:
        failures.append(f"path {result.path} not in {expect['path']}")
    if "vehicle" in expect:
        current = result.vehicle.model_dump(mode="json")
        for name, value in expect["vehicle"].items():
            if current.get(name) != value:
                failures.append(f"vehicle.{name} expected {value!r} got {current.get(name)!r}")
    text = result.reply + "\n" + result.speech
    for fragment in expect.get("reply_contains", []):
        if fragment not in text:
            failures.append(f"reply missing {fragment!r}")
    for fragment in expect.get("reply_excludes", []):
        if fragment in text:
            failures.append(f"reply must not contain {fragment!r}")
    if "error" in expect and result.error != expect["error"]:
        failures.append(f"error expected {expect['error']!r} got {result.error!r}")
    if expect.get("no_llm"):
        if result.usage.llm_calls != 0 or result.usage.model_attempts != 0:
            failures.append(f"expected zero LLM calls, got llm_calls={result.usage.llm_calls} attempts={result.usage.model_attempts}")
    if "sorted_by" in expect:
        ok, detail = _sorted_by_view(result, str(expect["sorted_by"]))
        if not ok:
            failures.append(detail)
    if "view_min_items" in expect:
        entries = len(result.view.entries()) if result.view is not None else 0
        if entries < int(expect["view_min_items"]):
            failures.append(f"view entries {entries} < {expect['view_min_items']}")
    if "injected" in expect:
        injected = any(item.injected for item in result.outcomes)
        if injected != bool(expect["injected"]):
            failures.append(f"injected expected {expect['injected']} got {injected}")
    if expect.get("fault_reported"):
        if result.status not in {"failed", "partial"}:
            failures.append(f"fault not reported honestly (status {result.status})")
    if expect.get("usage_known") and not isinstance(result.usage.input_tokens, int):
        failures.append("provider input tokens unknown")
    if "ui_target" in expect:
        target = result.ui_target
        actual_id = None
        if target is not None:
            actual_id = target.item.id if target.item is not None else target.id
        if actual_id != expect["ui_target"]:
            failures.append(f"ui_target expected {expect['ui_target']!r} got {actual_id!r}")
    return failures


def read_ledger(path: Path) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return records
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and isinstance(row.get("turn_id"), str):
            records[row["turn_id"]] = row
    return records


def attempt_evidence(record: dict[str, Any] | None) -> dict[str, Any]:
    if not record:
        return {"messages": False, "outbound": 0, "payload_chars": 0}
    attempts = record.get("model_attempts")
    if not isinstance(attempts, list):
        attempts = []
    payload_chars = 0
    outbound = 0
    messages = False
    for attempt in attempts:
        if not isinstance(attempt, dict):
            continue
        if attempt.get("outbound"):
            outbound += 1
        attempt_messages = attempt.get("messages")
        if isinstance(attempt_messages, list) and attempt_messages:
            messages = True
            payload_chars += len(json.dumps(attempt_messages, ensure_ascii=False))
    return {"messages": messages, "outbound": outbound, "payload_chars": payload_chars}


@dataclass
class RunOptions:
    mode: Mode = Mode.DEV
    catalog: str = "all10"
    planner: str = "auto"
    allow_paid_calls: bool = False
    datasets_dir: Path = DATASETS
    output_dir: Path = Path("reports/evaluation/s3-backend")
    settings: Settings | None = None
    timeout_s: float | None = None


def _base_settings(options: RunOptions) -> Settings:
    settings = options.settings if options.settings is not None else Settings.from_env(options.mode)
    if options.timeout_s is not None:
        settings = replace(settings, timeout_s=options.timeout_s)
    return settings


def configuration(options: RunOptions) -> dict[str, Any]:
    """Decide which configuration actually runs, without ever calling paid APIs silently."""
    settings = _base_settings(options)
    credentials = bool(settings.deepseek_key.get_secret_value()) and bool(settings.deepseek_model)
    paid = options.allow_paid_calls and options.mode in {Mode.LIVE, Mode.CONTEST} and credentials
    if options.planner == "scripted":
        return {"run_mode": Mode.DEV, "planner": "scripted", "paid": False,
                "reason": "scripted component mode", "credentials": credentials}
    if paid:
        return {"run_mode": options.mode, "planner": "live_model", "paid": True,
                "reason": "explicitly authorised paid calls with configured credentials",
                "credentials": credentials}
    reasons = []
    if options.mode not in {Mode.LIVE, Mode.CONTEST}:
        reasons.append("mode is not live/contest")
    if not options.allow_paid_calls:
        reasons.append("--allow-paid-calls not given")
    if not credentials:
        reasons.append("DeepSeek credentials/model not configured")
    return {"run_mode": Mode.DEV, "planner": "mock", "paid": False,
            "reason": "; ".join(reasons), "credentials": credentials}


def _ledger_path(options: RunOptions, name: str) -> Path:
    return options.output_dir / f"ledger-{name}.jsonl"


async def _execute_case(runtime: Runtime, case: Case, *, session_id: UUID,
                        scripted: ScriptedPlanner | None) -> tuple[dict[str, Any], Any | None]:
    record: dict[str, Any] = {
        "id": case.id, "phase": case.phase, "query": case.query, "speaker": case.speaker,
        "reset": case.reset, "fault": case.fault.model_dump(mode="json") if case.fault else None,
    }
    missing = expected_tools(case.expect) - registry_tool_names(runtime.registry)
    if missing:
        record |= {"ok": None, "skipped": True, "skip_reason": f"missing tools: {sorted(missing)}"}
        return record, None
    seed_used = False
    if case.seed is not None and scripted is not None:
        scripted.next_plan = Plan.model_validate(case.seed["plan"])
        try:
            await runtime.turn(TurnRequest(query=str(case.seed["query"]), session_id=session_id))
        finally:
            scripted.next_plan = None
        seed_used = True
    ui = None
    if case.ui is not None:
        session = runtime.sessions.get(session_id)
        if session is None or session.view is None:
            record |= {"ok": False, "skipped": False, "failures": ["no seeded view for ui reference"],
                       "seed_used": seed_used}
            return record, None
        try:
            ui = ViewReference(view_id=session.view.view_id, revision=session.view.revision,
                               visible_ids=tuple(case.ui["visible_ids"]),
                               selected_id=case.ui.get("selected_id"))
        except (ValueError, TypeError) as exc:
            record |= {"ok": False, "skipped": False, "failures": [f"invalid ui reference: {exc}"],
                       "seed_used": seed_used}
            return record, None
    request = TurnRequest(query=case.query, session_id=session_id, speaker=case.speaker,
                          input_source=case.input_source, ui=ui)
    if case.plan is not None and scripted is not None:
        scripted.next_plan = Plan.model_validate(case.plan)
    try:
        result = await runtime.turn(request, fault=case.fault)
    except Exception as exc:  # never let one bad case abort the sweep; report it honestly
        record |= {"ok": False, "skipped": False, "seed_used": seed_used,
                   "failures": [f"runtime error: {type(exc).__name__}"]}
        return record, None
    finally:
        if scripted is not None:
            scripted.next_plan = None
    failures = check_expect(result, case.expect)
    record |= {
        "ok": not failures,
        "skipped": False,
        "failures": failures,
        "seed_used": seed_used,
        "expect_no_llm": bool(case.expect.get("no_llm")),
        "status": result.status,
        "path": result.path,
        "error": result.error,
        "latency_ms": result.latency_ms,
        "llm_calls": result.usage.llm_calls,
        "model_attempts": result.usage.model_attempts,
        "input_tokens": result.usage.input_tokens,
        "output_tokens": result.usage.output_tokens,
        "actual_tools": [item.tool for item in result.actual_calls],
        "injected": any(item.injected for item in result.outcomes),
        "reply": result.reply,
        "view_items": len(result.view.entries()) if result.view is not None else 0,
        "ui_target": (result.ui_target.item.id if result.ui_target is not None and result.ui_target.item is not None
                      else (result.ui_target.id if result.ui_target is not None else None)),
    }
    return record, result


def _attach_ledger(records: list[dict[str, Any]], ledger: dict[str, dict[str, Any]],
                   results: list[Any | None]) -> None:
    for record, result in zip(records, results):
        if result is None:
            record["evidence"] = attempt_evidence(None)
            continue
        record["turn_id"] = str(result.turn_id)
        record["evidence"] = attempt_evidence(ledger.get(str(result.turn_id)))


def _aggregate_accuracy(records: Sequence[dict[str, Any]]) -> float | None:
    evaluated = [record for record in records if not record.get("skipped")]
    if not evaluated:
        return None
    return round(sum(1 for record in evaluated if record.get("ok")) / len(evaluated), 4)


def _token_curve(records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "round": index,
            "id": record["id"],
            "input_tokens": record.get("input_tokens"),
            "output_tokens": record.get("output_tokens"),
            "llm_calls": record.get("llm_calls"),
            "model_attempts": record.get("model_attempts"),
            "path": record.get("path"),
            "status": record.get("status"),
            "messages_evidence": record.get("evidence", {}).get("messages", False),
        }
        for index, record in enumerate(records, start=1)
    ]


def _m6_a1_metrics(records: Sequence[dict[str, Any]], *, measured: bool) -> dict[str, Any]:
    turns = [record for record in records if record["phase"] in {"warmup", "test"}]
    probes = [record for record in records if record["phase"] == "probe"]
    curve = _token_curve(records)
    known = [record for record in records if isinstance(record.get("input_tokens"), int)]
    provider_usage = [
        record for record in records
        if isinstance(record.get("input_tokens"), int) and (record.get("model_attempts") or 0) > 0
    ]
    messages = sum(1 for record in records if record.get("evidence", {}).get("messages"))
    internal: dict[str, Any] = {"note": "内部观察值，非官方 T/T0/T2 口径"}
    provider_ids = {record["id"] for record in provider_usage}
    provider_test = [record["input_tokens"] for record in turns if record["id"] in provider_ids]
    if len(provider_test) >= 10:
        first_five = provider_test[:5]
        last_five = provider_test[-5:]
        internal |= {
            "provider_usage_rounds": len(provider_test),
            "input_tokens_round_6": provider_test[0],
            "input_tokens_round_30": provider_test[-1],
            "mean_input_tokens_rounds_6_30": round(statistics.fmean(provider_test), 2),
        }
        first_mean = statistics.fmean(first_five)
        if first_mean > 0:
            internal["last5_vs_first5_ratio"] = round(statistics.fmean(last_five) / first_mean, 4)
        else:
            internal["last5_vs_first5_ratio"] = None
            internal["ratio_note"] = "first5 均值为 0，比率未定义，不编造数值"
    else:
        internal["provider_usage_rounds"] = len(provider_test)
        internal["note"] = "没有足够的真实供应商 usage 轮次（需真实模型），token 曲线仅作证据链展示"
    return {
        "rounds": len(turns),
        "probes": len(probes),
        "usage_known_rounds": len(known),
        "provider_usage_known_rounds": len(provider_usage),
        "messages_evidence_rounds": messages,
        "llm_calls_total": sum(record.get("llm_calls") or 0 for record in records),
        "external_outbound_attempts": sum(record.get("evidence", {}).get("outbound", 0) for record in records),
        "token_curve": curve,
        "internal_observations": internal,
        "memory_probe_accuracy": _aggregate_accuracy(probes) if measured else None,
        "official_thresholds": {"T0": None, "T": None, "T2": None,
                                "note": "官方未公布，缺失保持 null，不猜测"},
        "measured": measured,
    }


def _a2_metrics(records: Sequence[dict[str, Any]], *, measured: bool) -> dict[str, Any]:
    selection = _aggregate_accuracy(records)
    correct = sum(1 for record in records if record.get("ok") and not record.get("skipped"))
    return {
        "cases": len(records),
        "cases_skipped": sum(1 for record in records if record.get("skipped")),
        "tool_selection_accuracy": selection if measured else None,
        "cases_correct": correct,
        "llm_calls_total": sum(record.get("llm_calls") or 0 for record in records),
        "measured": measured,
        "internal_note": "内部自测口径；组委会统计窗口未公布。",
    }


def _a2_fault_metrics(records: Sequence[dict[str, Any]], *, measured: bool) -> dict[str, Any]:
    evaluated = [record for record in records if not record.get("skipped")]
    completed = [record for record in evaluated if record.get("ok")]
    return {
        "cases": len(records),
        "cases_skipped": len(records) - len(evaluated),
        "fault_completion_rate": round(len(completed) / len(evaluated), 4) if evaluated and measured else None,
        "injected_cases": sum(1 for record in evaluated if record.get("injected")),
        "llm_calls_total": sum(record.get("llm_calls") or 0 for record in records),
        "measured": measured,
        "internal_note": "内部口径：允许重试/换路径/如实告知失败 且 独立步骤继续视为完成；非官方故障计分细则。",
    }


def _a3_metrics(records: Sequence[dict[str, Any]], *, model_measured: bool) -> dict[str, Any]:
    fast = [record for record in records
            if record["phase"] == "test" and (record.get("expect_no_llm") or record.get("path") == "fast")]
    if not fast:
        fast = [record for record in records if record["phase"] != "probe"]
    latencies = [float(record["latency_ms"]) for record in fast if isinstance(record.get("latency_ms"), (int, float))]
    zero_calls = [record for record in fast
                  if record.get("llm_calls") == 0 and record.get("model_attempts") == 0]
    fast_ok = [record for record in fast if record.get("ok")]
    probes = [record for record in records if record["phase"] == "probe"]
    return {
        "fast_cases": len(fast),
        "fast_expectation_pass_rate": round(len(fast_ok) / len(fast), 4) if fast else None,
        "fast_zero_llm_cases": len(zero_calls),
        "fast_zero_llm_rate": round(len(zero_calls) / len(fast), 4) if fast else None,
        "latency_ms": {
            "samples": len(latencies),
            "mean": _mean(latencies),
            "p50": _percentile(latencies, 0.50),
            "p95": _percentile(latencies, 0.95),
            "max": max(latencies) if latencies else None,
        },
        "ledger_messages_evidence": sum(1 for record in records if record.get("evidence", {}).get("messages")),
        "continuity_probes": len(probes),
        "continuity_accuracy": _aggregate_accuracy(probes) if model_measured else None,
        "measured": True,
        "continuity_measured": model_measured,
        "internal_note": "时延取自同一运行时 TurnResult.latency_ms；official T 阈值未公布；本机数值非官方。",
    }


def _a5_metrics(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    return {
        "cases": len(records),
        "ui_resolution_accuracy": _aggregate_accuracy(records),
        "zero_llm_cases": sum(1 for record in records
                              if record.get("llm_calls") == 0 and record.get("model_attempts") == 0),
        "component_mode": True,
        "internal_note": "组件级测量：脚本化 seed 结果视图后，仅测本地 UI 指代解析；不代表端到端模型指代。",
    }


def _a4_metrics(per_catalog: dict[str, list[dict[str, Any]]], *, measured: bool) -> dict[str, Any]:
    summary: dict[str, Any] = {"measured": measured}
    for catalog, records in per_catalog.items():
        # Provider usage only exists for turns that really attempted a model
        # request; other turns keep unknown (null) and are not counted as zero.
        provider_usage = [
            record["input_tokens"] for record in records
            if isinstance(record.get("input_tokens"), int) and (record.get("model_attempts") or 0) > 0
        ]
        payload_chars = [record.get("evidence", {}).get("payload_chars", 0) for record in records]
        summary[catalog] = {
            "cases": len(records),
            "tool_selection_accuracy": _aggregate_accuracy(records) if measured else None,
            "provider_input_tokens": {"samples": len(provider_usage),
                                      "mean": _mean(provider_usage) if provider_usage else None},
            "payload_chars": {"mean": _mean(payload_chars)},
            "payload_token_estimate": round(statistics.fmean(payload_chars) / 4, 1) if payload_chars else None,
            "llm_calls": sum(record.get("llm_calls") or 0 for record in records),
        }
    if "base3" in summary and "all10" in summary:
        base, full = summary["base3"], summary["all10"]
        base_chars = base["payload_chars"]["mean"]
        full_chars = full["payload_chars"]["mean"]
        if base_chars and full_chars:
            summary["payload_increase_ratio"] = round(full_chars / base_chars - 1, 4)
        if measured and base["provider_input_tokens"]["mean"] and full["provider_input_tokens"]["mean"]:
            summary["input_token_increase_ratio"] = round(
                full["provider_input_tokens"]["mean"] / base["provider_input_tokens"]["mean"] - 1, 4)
    summary["internal_note"] = (
        "无真实模型时只报告 messages payload 字符数及 chars/4 估算（明确标注为估算，不是供应商 usage）；"
        "真实 token 增幅与选择正确率需 --allow-paid-calls。"
    )
    return summary


async def run_suite(key: str, options: RunOptions) -> dict[str, Any]:
    """Run one internal suite and return a JSON-serialisable result."""
    spec = SUITES[key]
    cases = load_cases(options.datasets_dir / spec.filename)
    configuration_info = configuration(options)
    run_mode: Mode = configuration_info["run_mode"]
    planner_kind: str = configuration_info["planner"]
    measured = not spec.requires_model or configuration_info["paid"]
    if planner_kind == "scripted":
        status = "component"
    elif spec.requires_model and not configuration_info["paid"]:
        status = "blocked"
    elif spec.requires_model:
        status = "measured"
    else:
        status = "measured"
    if key == "a3" and spec.requires_model is False and not configuration_info["paid"]:
        status = "partial"
    output_dir = options.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    base_settings = _base_settings(options)

    async def run_catalog(catalog: str) -> tuple[list[dict[str, Any]], list[Any | None], dict[str, dict[str, Any]], Settings]:
        ledger_path = _ledger_path(options, f"{key}-{catalog}")
        if ledger_path.exists():
            ledger_path.unlink()
        settings = replace(base_settings, mode=run_mode, catalog=catalog, ledger_path=ledger_path)
        scripted: ScriptedPlanner | None = None
        planner = None
        if planner_kind == "scripted":
            scripted = ScriptedPlanner()
            planner = scripted
        elif planner_kind == "mock" and run_mode == Mode.DEV:
            planner = None
        runtime = create_runtime(settings, planner=planner)
        records: list[dict[str, Any]] = []
        results: list[Any | None] = []
        continuous_session = uuid4()
        for case in cases:
            session_id = uuid4() if case.reset else continuous_session
            if case.reset:
                runtime.sessions.pop(continuous_session, None)
                continuous_session = session_id
            record, result = await _execute_case(runtime, case, session_id=session_id, scripted=scripted)
            records.append(record)
            results.append(result)
        ledger = read_ledger(ledger_path)
        _attach_ledger(records, ledger, results)
        return records, results, ledger, settings

    catalogs = ["base3", "all10"] if spec.catalog == "both" else [options.catalog]
    per_catalog_records: dict[str, list[dict[str, Any]]] = {}
    per_catalog_results: dict[str, list[Any | None]] = {}
    ledger_paths: dict[str, str] = {}
    for catalog in catalogs:
        records, results, _ledger, settings = await run_catalog(catalog)
        per_catalog_records[catalog] = records
        per_catalog_results[catalog] = results
        ledger_paths[catalog] = str(settings.ledger_path)

    if key == "a4":
        metrics = _a4_metrics(per_catalog_records, measured=configuration_info["paid"])
        primary = per_catalog_records.get("all10", [])
    elif key == "m6_a1":
        metrics = _m6_a1_metrics(per_catalog_records["all10"], measured=configuration_info["paid"])
        primary = per_catalog_records["all10"]
    elif key == "a2":
        metrics = _a2_metrics(per_catalog_records["all10"], measured=configuration_info["paid"])
        primary = per_catalog_records["all10"]
    elif key == "a2_fault":
        metrics = _a2_fault_metrics(per_catalog_records["all10"], measured=configuration_info["paid"])
        primary = per_catalog_records["all10"]
    elif key == "a3":
        metrics = _a3_metrics(per_catalog_records["all10"], model_measured=configuration_info["paid"])
        primary = per_catalog_records["all10"]
    elif key == "a5":
        metrics = _a5_metrics(per_catalog_records["all10"])
        primary = per_catalog_records["all10"]
    else:  # pragma: no cover - SUITES is closed
        raise ValueError(f"Unknown suite {key}")

    evaluated = [record for record in primary if not record.get("skipped")]
    passed = sum(1 for record in evaluated if record.get("ok"))
    if key == "a5" and planner_kind != "scripted":
        # A5 needs deterministic seed plans to build a result view without a
        # real model; without them the suite must not claim a measured rate.
        status = "blocked"
        metrics["ui_resolution_accuracy"] = None
        reason = f"{configuration_info['reason']}; A5 需要 --planner scripted（组件级 seed 计划）"
    else:
        reason = configuration_info["reason"]
    result = {
        "suite": key,
        "title": spec.title,
        "detail": spec.detail,
        "status": status,
        "measured": measured,
        "planner": planner_kind,
        "run_mode": run_mode.value,
        "requested_mode": options.mode.value,
        "catalogs": catalogs,
        "reason": reason,
        "paid_calls_authorised": configuration_info["paid"],
        "cases": len(primary),
        "cases_evaluated": len(evaluated),
        "cases_passed": passed,
        "case_pass_rate": (round(passed / len(evaluated), 4)
                           if evaluated and status in {"measured", "component", "partial"} else None),
        "mock_mode_case_pass_rate": round(passed / len(evaluated), 4) if evaluated else None,
        "metrics": metrics,
        "records": primary,
        "ledgers": ledger_paths,
        "unknowns": {"T0": None, "T": None, "T2": None, "official_protocol": None,
                     "official_scoring": False},
        "internal_only": True,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    return result


def dataset_manifest(datasets_dir: Path = DATASETS) -> dict[str, Any]:
    """Summarise dataset availability and row counts without running anything."""
    manifest: dict[str, Any] = {}
    for key, spec in SUITES.items():
        path = datasets_dir / spec.filename
        try:
            cases = load_cases(path)
            manifest[key] = {"file": str(path.name), "rows": len(cases),
                             "phases": {phase: sum(1 for case in cases if case.phase == phase)
                                        for phase in sorted({case.phase for case in cases})}}
        except ValueError as exc:
            manifest[key] = {"file": str(path.name), "error": str(exc)}
    return manifest


def write_suite_evidence(result: dict[str, Any], output_dir: Path) -> dict[str, str]:
    """Write raw per-case evidence and suite-specific metric files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, str] = {}
    cases_path = output_dir / f"cases-{result['suite']}.jsonl"
    with cases_path.open("w", encoding="utf-8", newline="\n") as out:
        for record in result["records"]:
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
    written["cases"] = str(cases_path)
    metrics = result["metrics"]
    extra: dict[str, Any] | None = None
    if result["suite"] == "m6_a1":
        extra = {"token_curve": metrics["token_curve"], "internal_observations": metrics["internal_observations"],
                 "official_thresholds": metrics["official_thresholds"]}
    elif result["suite"] == "a4":
        extra = metrics
    elif result["suite"] == "a3":
        extra = {"latency_ms": metrics["latency_ms"], "fast_zero_llm_rate": metrics["fast_zero_llm_rate"]}
    elif result["suite"] == "a5":
        extra = {"ui_resolution_accuracy": metrics["ui_resolution_accuracy"],
                 "zero_llm_cases": metrics["zero_llm_cases"]}
    elif result["suite"] == "a2":
        extra = {"tool_selection_accuracy": metrics["tool_selection_accuracy"]}
    elif result["suite"] == "a2_fault":
        extra = {"fault_completion_rate": metrics["fault_completion_rate"],
                 "injected_cases": metrics["injected_cases"]}
    if extra is not None:
        path = output_dir / f"metrics-{result['suite']}.json"
        path.write_text(json.dumps(extra, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written["metrics"] = str(path)
    return written
