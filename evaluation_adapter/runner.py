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
from drivemind.services.model import DeepSeekPlanner

from .budget import (
    BudgetExceeded,
    BudgetGuardedPlanner,
    EvaluationBudget,
    estimate_suite_budget,
)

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
    "semantic": SuiteSpec(
        "semantic", "semantic_probes.jsonl", "M1/M2 隐式表达与同义补充探针", True, "all10",
        "S5 增补的通用隐式/同义表达用例（冷、闷、嗓子干、口语同义、跨域条件），"
        "作为 M1/M2 证据补充，不是官方题库。",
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
    #: Hard CNY cap for real-model runs; required together with a ledger path.
    budget_cny: float | None = None
    budget_ledger: Path | None = None
    max_requests: int = 400
    #: Preflight/partial runs: evaluate only the first N cases (evidence records it).
    max_cases: int | None = None
    #: Minimal repro/retest: evaluate only these case ids (order preserved).
    case_ids: list[str] | None = None


def _base_settings(options: RunOptions) -> Settings:
    settings = options.settings if options.settings is not None else Settings.from_env(options.mode)
    if options.timeout_s is not None:
        settings = replace(settings, timeout_s=options.timeout_s)
    return settings


def configuration(options: RunOptions) -> dict[str, Any]:
    """Decide which configuration actually runs, without ever calling paid APIs silently."""
    settings = _base_settings(options)
    credentials = bool(settings.deepseek_key.get_secret_value()) and bool(settings.deepseek_model)
    budget_ready = (isinstance(options.budget_cny, (int, float)) and options.budget_cny > 0
                    and options.budget_ledger is not None)
    paid = (options.allow_paid_calls and options.mode in {Mode.LIVE, Mode.CONTEST}
            and credentials and budget_ready)
    if options.planner == "scripted":
        return {"run_mode": Mode.DEV, "planner": "scripted", "paid": False,
                "reason": "scripted component mode", "credentials": credentials,
                "budget_ready": budget_ready}
    if paid:
        return {"run_mode": options.mode, "planner": "live_model", "paid": True,
                "reason": "explicitly authorised paid calls with configured credentials and budget guard",
                "credentials": credentials, "budget_ready": budget_ready}
    reasons = []
    if options.mode not in {Mode.LIVE, Mode.CONTEST}:
        reasons.append("mode is not live/contest")
    if not options.allow_paid_calls:
        reasons.append("--allow-paid-calls not given")
    if not credentials:
        reasons.append("DeepSeek credentials/model not configured")
    if not budget_ready:
        reasons.append("evaluation budget guard not configured (--budget-cny/--budget-ledger)")
    return {"run_mode": Mode.DEV, "planner": "mock", "paid": False,
            "reason": "; ".join(reasons), "credentials": credentials,
            "budget_ready": budget_ready}


def _ledger_path(options: RunOptions, name: str) -> Path:
    return options.output_dir / f"ledger-{name}.jsonl"


async def _execute_case(runtime: Runtime, case: Case, *, session_id: UUID,
                        scripted: ScriptedPlanner | None) -> tuple[dict[str, Any], Any | None]:
    record: dict[str, Any] = {
        "id": case.id, "phase": case.phase, "query": case.query, "speaker": case.speaker,
        "input_source": case.input_source, "reset": case.reset,
        "fault": case.fault.model_dump(mode="json") if case.fault else None,
        "expect": case.expect,
        "expected_tools": case.expect.get("tools", []),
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
    except BudgetExceeded:
        # The evaluation-side budget guard blocks the next HTTP request; abort
        # the suite instead of pretending the case produced a model answer.
        raise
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
        "model_fault_injected": bool(
            case.fault is not None and case.fault.kind.startswith("model_")
            and result.error == case.fault.kind
        ),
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


def _tool_entries(expect_tools: Any) -> list[list[str]]:
    """Normalise expected tools: one entry per position, each a set of allowed names."""
    entries: list[list[str]] = []
    if not isinstance(expect_tools, list):
        return entries
    for entry in expect_tools:
        if isinstance(entry, str):
            entries.append([entry])
        elif isinstance(entry, list):
            entries.append([str(item) for item in entry])
    return entries


def _tool_selection(record: dict[str, Any]) -> dict[str, Any]:
    """Ordered tool-selection evidence, independent of the task completion result."""
    expected = _tool_entries(record.get("expected_tools"))
    actual = [str(item) for item in (record.get("actual_tools") or [])]
    detail: list[dict[str, Any]] = []
    matches = 0
    for index, allowed in enumerate(expected):
        got = actual[index] if index < len(actual) else None
        match = got in allowed
        matches += 1 if match else 0
        detail.append({"position": index + 1, "expected": allowed, "actual": got, "match": match})
    extras = actual[len(expected):]
    return {
        "exact": matches == len(expected) and not extras,
        "position_matches": matches,
        "positions": len(expected),
        "expected": expected,
        "actual": actual,
        "extras": extras,
        "detail": detail,
    }


def _contains_in_order(actual: Sequence[str], expected: Sequence[list[str]]) -> bool:
    cursor = 0
    for allowed in expected:
        while cursor < len(actual) and actual[cursor] not in allowed:
            cursor += 1
        if cursor >= len(actual):
            return False
        cursor += 1
    return True


def _token_curve(rounds: Sequence[dict[str, Any]], probes: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    curve: list[dict[str, Any]] = []
    for record in rounds:
        curve.append({key: record[key] for key in (
            "round", "id", "phase", "input_tokens", "output_tokens", "llm_calls",
            "model_attempts", "usage_known", "real_zero_call", "path", "status",
            "messages_evidence")})
    for index, record in enumerate(probes, start=1):
        curve.append({
            "round": None, "probe": index, "id": record["id"], "phase": record["phase"],
            "input_tokens": record.get("input_tokens"), "output_tokens": record.get("output_tokens"),
            "llm_calls": record.get("llm_calls"), "model_attempts": record.get("model_attempts"),
            "usage_known": isinstance(record.get("input_tokens"), int),
            "real_zero_call": (record.get("llm_calls") == 0 and record.get("model_attempts") == 0),
            "path": record.get("path"), "status": record.get("status"),
            "messages_evidence": record.get("evidence", {}).get("messages", False),
        })
    return curve


def _round_evidence(round_number: int, record: dict[str, Any]) -> dict[str, Any]:
    input_tokens = record.get("input_tokens")
    return {
        "round": round_number,
        "id": record["id"],
        "phase": record["phase"],
        "speaker": record.get("speaker"),
        "query": record.get("query"),
        "input_tokens": input_tokens,
        "output_tokens": record.get("output_tokens"),
        "usage_known": isinstance(input_tokens, int),
        "real_zero_call": (record.get("llm_calls") == 0 and record.get("model_attempts") == 0),
        "llm_calls": record.get("llm_calls"),
        "model_attempts": record.get("model_attempts"),
        "path": record.get("path"),
        "status": record.get("status"),
        "error": record.get("error"),
        "latency_ms": record.get("latency_ms"),
        "messages_evidence": record.get("evidence", {}).get("messages", False),
    }


def _mean_or_none(values: Sequence[float]) -> float | None:
    return round(statistics.fmean(values), 2) if values else None


def _m6_a1_metrics(records: Sequence[dict[str, Any]], *, measured: bool) -> dict[str, Any]:
    """M6/A1 with true round numbers (1..30) and explicit unknown/zero evidence.

    Round checkpoints always use the original dataset round number (10/15/30),
    never the first round that happens to contain provider usage. Fast-path
    rounds that really made no model request keep ``input_tokens=0``; rounds
    with no provider usage keep ``input_tokens=null`` and are never treated as 0.
    """
    conversation = [record for record in records if record["phase"] in {"warmup", "test"}]
    probes = [record for record in records if record["phase"] == "probe"]
    rounds = [_round_evidence(index, record) for index, record in enumerate(conversation, start=1)]
    checkpoints = {str(number): rounds[number - 1] for number in (10, 15, 30) if len(rounds) >= number}

    known_rounds = [item for item in rounds if item["usage_known"]]
    unknown_rounds = [item for item in rounds if not item["usage_known"]]
    real_zero_rounds = [item for item in rounds if item["real_zero_call"]]
    provider_rounds = [item for item in rounds
                       if item["usage_known"] and (item["model_attempts"] or 0) > 0]

    post_warmup = [item for item in rounds if item["round"] >= 6]
    post_known = [item["input_tokens"] for item in post_warmup if isinstance(item["input_tokens"], int)]
    post_unknown = [item["id"] for item in post_warmup if not isinstance(item["input_tokens"], int)]

    def window_mean(start: int, end: int) -> tuple[float | None, int, int]:
        window = [item for item in rounds if start <= item["round"] <= end]
        values = [item["input_tokens"] for item in window if isinstance(item["input_tokens"], int)]
        return _mean_or_none(values), len(values), len(window)

    mean_14_16, known_14_16, total_14_16 = window_mean(14, 16)
    mean_28_30, known_28_30, total_28_30 = window_mean(28, 30)
    window_ratio = None
    window_delta = None
    if mean_14_16 is not None and mean_28_30 is not None:
        window_delta = round(mean_28_30 - mean_14_16, 2)
        if mean_14_16 > 0:
            window_ratio = round(mean_28_30 / mean_14_16 - 1, 4)

    round_15 = checkpoints.get("15") or {}
    round_30 = checkpoints.get("30") or {}
    point_delta = None
    point_ratio = None
    r15 = round_15.get("input_tokens") if round_15.get("usage_known") else None
    r30 = round_30.get("input_tokens") if round_30.get("usage_known") else None
    if isinstance(r15, int) and isinstance(r30, int):
        point_delta = r30 - r15
        if r15 > 0:
            point_ratio = round((r30 - r15) / r15, 4)

    memory_probes = [
        {
            "id": record["id"],
            "ok": bool(record.get("ok")),
            "status": record.get("status"),
            "failures": record.get("failures") or [],
            "reply": record.get("reply"),
            "expected": record.get("expect"),
            "llm_calls": record.get("llm_calls"),
            "latency_ms": record.get("latency_ms"),
            "path": record.get("path"),
        }
        for record in probes
    ]
    probe_evaluated = [item for item in memory_probes]
    memory_accuracy = (round(sum(1 for item in probe_evaluated if item["ok"]) / len(probe_evaluated), 4)
                       if measured and probe_evaluated else None)

    internal = {
        "note": "内部观察值，非官方 T/T0/T2 口径；官方阈值缺失保持 null。",
        "round_10": checkpoints.get("10"),
        "round_15": checkpoints.get("15"),
        "round_30": checkpoints.get("30"),
        "post_warmup_window": "rounds 6..30",
        "post_warmup_known_rounds": len(post_known),
        "post_warmup_unknown_rounds": post_unknown,
        "max_input_tokens_post_warmup_known": max(post_known) if post_known else None,
        "round_15_30_delta_formula": "point(round30) - point(round15); unknown rounds stay null",
        "point_delta_input_tokens": point_delta,
        "point_delta_ratio": point_ratio,
        "window_14_16_mean_input_tokens": mean_14_16,
        "window_14_16_known_rounds": known_14_16,
        "window_14_16_denominator": total_14_16,
        "window_28_30_mean_input_tokens": mean_28_30,
        "window_28_30_known_rounds": known_28_30,
        "window_28_30_denominator": total_28_30,
        "window_delta_formula": "(mean(rounds 28..30) - mean(rounds 14..16)) / mean(rounds 14..16)",
        "window_delta_input_tokens": window_delta,
        "window_delta_ratio": window_ratio,
        "within_15_percent_internal": (
            abs(window_ratio) <= 0.15 if isinstance(window_ratio, (int, float)) else None
        ),
        "provider_usage_rounds": len(provider_rounds),
        "real_zero_call_rounds": [item["id"] for item in real_zero_rounds],
        "unknown_usage_rounds": [item["id"] for item in unknown_rounds],
        "zero_is_known_zero_note": "真实快路径零调用记为已知 0 token；无 usage 的慢路径保持 unknown。",
    }
    return {
        "rounds": len(conversation),
        "warmup_rounds": sum(1 for item in rounds if item["phase"] == "warmup"),
        "test_rounds": sum(1 for item in rounds if item["phase"] == "test"),
        "probes": len(probes),
        "probe_count_expected": 10,
        "probes_failed": [item["id"] for item in memory_probes if not item["ok"]],
        "usage_known_rounds": len(known_rounds),
        "provider_usage_known_rounds": len(provider_rounds),
        "unknown_usage_rounds": len(unknown_rounds),
        "messages_evidence_rounds": sum(1 for item in rounds if item["messages_evidence"]),
        "probe_messages_evidence": sum(1 for record in probes
                                       if record.get("evidence", {}).get("messages")),
        "llm_calls_total": sum(record.get("llm_calls") or 0 for record in records),
        "external_outbound_attempts": sum(record.get("evidence", {}).get("outbound", 0)
                                          for record in records),
        "rounds_detail": rounds,
        "checkpoints": checkpoints,
        "token_curve": _token_curve(rounds, probes),
        "memory_probe_details": memory_probes,
        "memory_probe_accuracy": memory_accuracy,
        "memory_probe_denominator": len(probe_evaluated) if measured else None,
        "internal_observations": internal,
        "official_thresholds": {"T0": None, "T": None, "T2": None,
                                "note": "官方未公布，缺失保持 null，不猜测"},
        "measured": measured,
    }


def _a2_metrics(records: Sequence[dict[str, Any]], *, measured: bool) -> dict[str, Any]:
    """A2: ordered tool selection and whole-task completion are separate metrics."""
    evaluated = [record for record in records if not record.get("skipped")]
    skipped = [record for record in records if record.get("skipped")]
    selections = [_tool_selection(record) for record in evaluated]
    tool_correct = sum(1 for item in selections if item["exact"])
    position_matches = sum(item["position_matches"] for item in selections)
    positions = sum(item["positions"] for item in selections)
    task_correct = sum(1 for record in evaluated if record.get("ok"))
    denominator = len(evaluated)
    return {
        "cases": len(records),
        "cases_evaluated": denominator,
        "cases_skipped": len(skipped),
        "skipped_ids": [{"id": record["id"], "reason": record.get("skip_reason")} for record in skipped],
        "tool_selection_accuracy": round(tool_correct / denominator, 4) if measured and denominator else None,
        "tool_selection_correct": tool_correct if measured else None,
        "tool_selection_denominator": denominator,
        "tool_selection_position_accuracy": (round(position_matches / positions, 4)
                                             if measured and positions else None),
        "tool_selection_position_matches": position_matches if measured else None,
        "tool_selection_positions": positions,
        "task_completion_rate": (round(task_correct / denominator, 4)
                                 if measured and denominator else None),
        "task_completion_correct": task_correct if measured else None,
        "task_completion_denominator": denominator,
        "cases_correct": task_correct,
        "llm_calls_total": sum(record.get("llm_calls") or 0 for record in records),
        "per_case": [
            {
                "id": record["id"],
                "status": record.get("status"),
                "ok": record.get("ok"),
                "failures": record.get("failures") or [],
                "expected_tools": selection["expected"],
                "actual_tools": selection["actual"],
                "tool_selection_match": selection["exact"],
                "tool_selection_detail": selection["detail"],
                "llm_calls": record.get("llm_calls"),
                "latency_ms": record.get("latency_ms"),
            }
            for record, selection in zip(evaluated, selections)
        ],
        "measured": measured,
        "internal_note": (
            "内部自测口径：tool_selection_accuracy 只按有序工具选择逐位判定；"
            "task_completion_rate 由该用例全部 expect（工具/状态/车辆状态/回复约束）共同判定。"
            "跳过用例不计入两者分母，但单列 skipped_ids。组委会统计窗口未公布。"
        ),
    }


def _a2_fault_metrics(records: Sequence[dict[str, Any]], *, measured: bool) -> dict[str, Any]:
    """A2 fault injection: injection confirmation, honest report and real task evidence."""
    evaluated = [record for record in records if not record.get("skipped")]
    per_case: list[dict[str, Any]] = []
    injected_confirmed = 0
    honest_reported = 0
    independent_expected_total = 0
    independent_completed = 0
    independent_completed_steps = 0
    independent_cases = 0
    task_expectation_ok = 0
    for record in evaluated:
        fault = record.get("fault") or {}
        kind = fault.get("kind")
        tool = fault.get("tool")
        injected = bool(record.get("injected") or record.get("model_fault_injected"))
        injected_confirmed += 1 if injected else 0
        expected_entries = _tool_entries(record.get("expected_tools"))
        independent_entries: list[list[str]] = []
        independent_ok: bool | None = None
        if kind == "tool_failure" and isinstance(tool, str):
            independent_entries = [allowed for allowed in expected_entries if tool not in allowed]
            if independent_entries:
                independent_ok = _contains_in_order(record.get("actual_tools") or [], independent_entries)
                independent_cases += 1
                independent_expected_total += len(independent_entries)
                if independent_ok:
                    independent_completed += 1
                    independent_completed_steps += len(independent_entries)
        status = record.get("status")
        honest = bool(injected and status in {"partial", "failed"})
        honest_reported += 1 if honest else 0
        task_expectation_ok += 1 if record.get("ok") else 0
        per_case.append({
            "id": record["id"],
            "fault_kind": kind,
            "fault_tool": tool,
            "fault_injected_confirmed": injected,
            "status": status,
            "error": record.get("error"),
            "reply": record.get("reply"),
            "expected_tools": expected_entries,
            "independent_expected_tools": independent_entries,
            "actual_tools": record.get("actual_tools") or [],
            "independent_operations_completed": independent_ok,
            "honest_failure_reported": honest,
            "expectation_task_ok": record.get("ok"),
            "failures": record.get("failures") or [],
            "llm_calls": record.get("llm_calls"),
        })
    denominator = len(evaluated)
    return {
        "cases": len(records),
        "cases_evaluated": denominator,
        "cases_skipped": len(records) - denominator,
        "injected_cases": injected_confirmed,
        "injected_confirmation_rate": round(injected_confirmed / denominator, 4)
        if measured and denominator else None,
        "injection_not_confirmed_ids": [item["id"] for item in per_case
                                        if not item["fault_injected_confirmed"]],
        "honest_failure_reported": honest_reported,
        "honest_failure_rate": round(honest_reported / denominator, 4)
        if measured and denominator else None,
        "independent_operation_expected_cases": independent_cases,
        "independent_operation_expected_steps": independent_expected_total,
        "independent_operation_completed_cases": independent_completed,
        "independent_operation_completed_steps": independent_completed_steps,
        "independent_operation_case_completion_rate": (round(independent_completed / independent_cases, 4)
                                                       if measured and independent_cases else None),
        "independent_operation_completion_rate": (round(independent_completed / denominator, 4)
                                                  if measured and denominator else None),
        "fault_completion_rate": round(task_expectation_ok / denominator, 4)
        if measured and denominator else None,
        "task_expectation_pass_count": task_expectation_ok,
        "task_expectation_denominator": denominator,
        "llm_calls_total": sum(record.get("llm_calls") or 0 for record in records),
        "per_case": per_case,
        "measured": measured,
        "internal_note": (
            "内部口径，故障注入不是官方计分细则：injected 确认故障确实触发；honest_failure 表示"
            "故障如实告知；independent_completion 表示未被注入故障的独立步骤仍然完成。"
            "expectation pass 只是本数据集预期的通过，不代表故障下完整任务成功。"
            "model_timeout/model_error 的注入由错误码确认。"
        ),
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
    fast_failed = [record["id"] for record in fast if not record.get("ok")]
    probes = [record for record in records if record["phase"] == "probe"]
    probes_failed = [record["id"] for record in probes if not record.get("ok")]
    return {
        "fast_cases": len(fast),
        "fast_case_details": [
            {"id": record["id"], "latency_ms": record.get("latency_ms"),
             "ok": record.get("ok"), "path": record.get("path"),
             "llm_calls": record.get("llm_calls"),
             "failures": record.get("failures") or []}
            for record in fast
        ],
        "fast_expectation_pass_rate": round(len(fast_ok) / len(fast), 4) if fast else None,
        "fast_cases_failed": fast_failed,
        "fast_zero_llm_cases": len(zero_calls),
        "fast_zero_llm_rate": round(len(zero_calls) / len(fast), 4) if fast else None,
        "fast_latency_samples": len(latencies),
        "latency_ms": {
            "samples": len(latencies),
            "mean": _mean(latencies),
            "p50": _percentile(latencies, 0.50),
            "p95": _percentile(latencies, 0.95),
            "max": max(latencies) if latencies else None,
            "note": "失败用例不排除；数值取自同一运行时 TurnResult.latency_ms。",
        },
        "ledger_messages_evidence": sum(1 for record in records if record.get("evidence", {}).get("messages")),
        "continuity_probes": len(probes),
        "probe_count_expected": 10,
        "continuity_accuracy": _aggregate_accuracy(probes) if model_measured else None,
        "continuity_denominator": len(probes) if model_measured else None,
        "probes_failed": probes_failed,
        "probe_details": [
            {"id": record["id"], "ok": record.get("ok"), "status": record.get("status"),
             "failures": record.get("failures") or [], "reply": record.get("reply"),
             "expected": record.get("expect"), "llm_calls": record.get("llm_calls"),
             "latency_ms": record.get("latency_ms")}
            for record in probes
        ],
        "dataset_freeze_warning": (
            None if len(probes) == 10 else f"frozen A3 probe count is {len(probes)}, expected 10"
        ),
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
        "evidence_role": "auxiliary_component_only",
        "internal_note": (
            "组件级测量：脚本化 seed 结果视图后，仅测本地 UI 指代解析；不代表端到端模型指代，"
            "真实浏览器端到端由 ZCode 负责。"
        ),
    }


def _a4_metrics(per_catalog: dict[str, list[dict[str, Any]]], *, measured: bool) -> dict[str, Any]:
    """A4: same instruction group, isolated initial state, paired base3/all10 comparison."""
    summary: dict[str, Any] = {"measured": measured}
    for catalog, records in per_catalog.items():
        evaluated = [record for record in records if not record.get("skipped")]
        provider_usage = [
            record["input_tokens"] for record in evaluated
            if isinstance(record.get("input_tokens"), int) and (record.get("model_attempts") or 0) > 0
        ]
        known_rounds = [record for record in evaluated if isinstance(record.get("input_tokens"), int)]
        unknown_rounds = [record["id"] for record in evaluated
                          if not isinstance(record.get("input_tokens"), int)]
        zero_calls = [record["id"] for record in evaluated
                      if record.get("llm_calls") == 0 and record.get("model_attempts") == 0]
        selections = [_tool_selection(record) for record in evaluated]
        tool_correct = sum(1 for item in selections if item["exact"])
        position_matches = sum(item["position_matches"] for item in selections)
        positions = sum(item["positions"] for item in selections)
        task_correct = sum(1 for record in evaluated if record.get("ok"))
        payload_chars = [record.get("evidence", {}).get("payload_chars", 0) for record in evaluated]
        summary[catalog] = {
            "cases": len(records),
            "cases_evaluated": len(evaluated),
            "cases_skipped": len(records) - len(evaluated),
            "tool_selection_accuracy": round(tool_correct / len(evaluated), 4)
            if measured and evaluated else None,
            "tool_selection_correct": tool_correct if measured else None,
            "tool_selection_denominator": len(evaluated),
            "tool_selection_position_accuracy": (round(position_matches / positions, 4)
                                                 if measured and positions else None),
            "task_completion_rate": round(task_correct / len(evaluated), 4)
            if measured and evaluated else None,
            "task_completion_correct": task_correct if measured else None,
            "provider_input_tokens": {
                "samples": len(provider_usage),
                "mean": _mean(provider_usage) if provider_usage else None,
                "median": round(statistics.median(provider_usage), 1) if provider_usage else None,
                "min": min(provider_usage) if provider_usage else None,
                "max": max(provider_usage) if provider_usage else None,
                "known_rounds": len(known_rounds),
                "unknown_rounds": unknown_rounds,
                "zero_call_rounds": zero_calls,
            },
            "payload_chars": {"mean": _mean(payload_chars)},
            "payload_token_estimate": round(statistics.fmean(payload_chars) / 4, 1) if payload_chars else None,
            "llm_calls": sum(record.get("llm_calls") or 0 for record in records),
        }
    same_initial_state = all(record.get("reset") for records in per_catalog.values() for record in records)
    summary["same_initial_state"] = same_initial_state
    summary["state_isolation_note"] = (
        "每条用例 reset=true，两个目录各自新建 runtime/session；同一 case id 使用相同查询与初始车辆状态，"
        "只有 catalog（base3/all10）不同。"
    )
    if "base3" in summary and "all10" in summary:
        base, full = summary["base3"], summary["all10"]
        base_chars = base["payload_chars"]["mean"]
        full_chars = full["payload_chars"]["mean"]
        if base_chars and full_chars:
            summary["payload_increase_ratio"] = round(full_chars / base_chars - 1, 4)
        # Paired per-case comparison: same case id, both catalogs' usage known.
        base_records = {record["id"]: record for record in per_catalog["base3"]}
        full_records = {record["id"]: record for record in per_catalog["all10"]}
        paired_ids = sorted(set(base_records) & set(full_records))
        base_values: list[int] = []
        full_values: list[int] = []
        paired_known_ids: list[str] = []
        unknown_pairs: list[str] = []
        zero_pairs: list[str] = []
        for case_id in paired_ids:
            base_value = base_records[case_id].get("input_tokens")
            full_value = full_records[case_id].get("input_tokens")
            if isinstance(base_value, int) and isinstance(full_value, int):
                base_values.append(base_value)
                full_values.append(full_value)
                paired_known_ids.append(case_id)
                if base_value == 0 and full_value == 0:
                    zero_pairs.append(case_id)
            else:
                unknown_pairs.append(case_id)
        paired: dict[str, Any] = {
            "paired_ids": paired_ids,
            "paired_cases": len(paired_ids),
            "paired_usage_known": len(paired_known_ids),
            "paired_usage_known_ids": paired_known_ids,
            "unknown_pairs": unknown_pairs,
            "zero_token_pairs": zero_pairs,
            "formula": "paired comparison uses only case ids where both catalogs returned integer input_tokens",
        }
        if measured and base_values:
            base_mean = statistics.fmean(base_values)
            full_mean = statistics.fmean(full_values)
            paired["base3_input_tokens_mean_paired"] = round(base_mean, 1)
            paired["all10_input_tokens_mean_paired"] = round(full_mean, 1)
            paired["input_token_delta_mean_paired"] = round(full_mean - base_mean, 1)
            paired["input_token_increase_ratio_paired"] = (
                round(full_mean / base_mean - 1, 4) if base_mean > 0 else None
            )
            if base_mean <= 0:
                paired["ratio_note"] = "base3 配对均值为 0，比率未定义，不编造数值"
        summary["paired_comparison"] = paired
        if measured:
            base_tool = base["tool_selection_accuracy"]
            full_tool = full["tool_selection_accuracy"]
            base_task = base["task_completion_rate"]
            full_task = full["task_completion_rate"]
            summary["accuracy_comparison"] = {
                "tool_selection_base3": base_tool,
                "tool_selection_all10": full_tool,
                "tool_selection_absolute_delta": (round(full_tool - base_tool, 4)
                                                  if base_tool is not None and full_tool is not None else None),
                "tool_selection_relative_delta": (round((full_tool - base_tool) / base_tool, 4)
                                                  if base_tool else None),
                "task_completion_base3": base_task,
                "task_completion_all10": full_task,
                "task_completion_absolute_delta": (round(full_task - base_task, 4)
                                                   if base_task is not None and full_task is not None else None),
                "task_completion_relative_delta": (round((full_task - base_task) / base_task, 4)
                                                   if base_task else None),
            }
    summary["internal_note"] = (
        "同一组 10 条指令、各自 reset 的相同初始状态；base3 与 all10 分别运行。"
        "无真实模型时只报告 messages payload 字符数及 chars/4 估算（不是供应商 usage）；"
        "真实 token 增幅按配对 case id 计算，配对不可用的样本单列 unknown，未返回 usage 不当 0。"
    )
    return summary



async def run_suite(key: str, options: RunOptions) -> dict[str, Any]:
    """Run one internal suite and return a JSON-serialisable result."""
    spec = SUITES[key]
    cases_available = load_cases(options.datasets_dir / spec.filename)
    if options.case_ids:
        wanted = set(options.case_ids)
        cases_available = [case for case in cases_available if case.id in wanted]
    case_limit = options.max_cases
    cases = cases_available[:case_limit] if case_limit is not None else cases_available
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

    budget: EvaluationBudget | None = None
    preflight_estimate: dict[str, Any] | None = None
    budget_trips: list[dict[str, Any]] = []
    if configuration_info["paid"]:
        assert options.budget_cny is not None and options.budget_ledger is not None
        budget = EvaluationBudget(options.budget_ledger, options.budget_cny,
                                  max_requests=options.max_requests)
        preflight_estimate = estimate_suite_budget(len(cases))
        preflight_estimate["budget_snapshot_before"] = budget.snapshot()
        if budget.spent_cny + budget.reserved_cny >= budget.cap_cny:
            budget_trips.append({"case_id": None, "reason": "budget_cap_already_reached",
                                 "snapshot": budget.snapshot()})

    async def run_catalog(catalog: str) -> tuple[list[dict[str, Any]], list[Any | None], dict[str, dict[str, Any]], Settings]:
        ledger_path = _ledger_path(options, f"{key}-{catalog}")
        if ledger_path.exists():
            ledger_path.unlink()
        settings = replace(base_settings, mode=run_mode, catalog=catalog, ledger_path=ledger_path)
        scripted: ScriptedPlanner | None = None
        planner: Any = None
        if planner_kind == "scripted":
            scripted = ScriptedPlanner()
            planner = scripted
        elif planner_kind == "live_model":
            assert budget is not None
            planner = BudgetGuardedPlanner(DeepSeekPlanner(settings), budget, suite=key)
        elif planner_kind == "mock" and run_mode == Mode.DEV:
            planner = None
        runtime = create_runtime(settings, planner=planner)
        records: list[dict[str, Any]] = []
        results: list[Any | None] = []
        continuous_session = uuid4()
        for index, case in enumerate(cases):
            session_id = uuid4() if case.reset else continuous_session
            if case.reset:
                runtime.sessions.pop(continuous_session, None)
                continuous_session = session_id
            try:
                record, result = await _execute_case(runtime, case, session_id=session_id, scripted=scripted)
            except BudgetExceeded as exc:
                # Pre-request guard tripped: record every not-yet-executed case as
                # skipped evidence and stop making requests. Never fabricate a turn.
                budget_trips.append({"case_id": case.id, "reason": exc.reason,
                                     "snapshot": exc.snapshot})
                for pending in cases[index:]:
                    records.append({
                        "id": pending.id, "phase": pending.phase, "query": pending.query,
                        "speaker": pending.speaker, "reset": pending.reset,
                        "fault": pending.fault.model_dump(mode="json") if pending.fault else None,
                        "expect": pending.expect, "expected_tools": pending.expect.get("tools", []),
                        "ok": None, "skipped": True,
                        "skip_reason": f"budget_exceeded: {exc.reason}",
                    })
                    results.append(None)
                break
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
    elif key == "semantic":
        metrics = _a2_metrics(per_catalog_records["all10"], measured=configuration_info["paid"])
        metrics["evidence_role"] = "supplementary_m1_m2_probes"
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
    skipped_by_budget = [record["id"] for record in primary if record.get("skip_reason", "").startswith("budget_exceeded")]
    if skipped_by_budget:
        status = "budget_stopped"
        reason = f"{reason}; budget guard stopped the suite before all cases ran"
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
        "cases_available": len(cases_available),
        "case_limit": case_limit,
        "case_ids_filter": options.case_ids,
        "cases_evaluated": len(evaluated),
        "cases_skipped": sum(1 for record in primary if record.get("skipped")),
        "skipped_by_budget": skipped_by_budget,
        "cases_passed": passed,
        "case_pass_rate": (round(passed / len(evaluated), 4)
                           if evaluated and status in {"measured", "component", "partial"} else None),
        "mock_mode_case_pass_rate": round(passed / len(evaluated), 4) if evaluated else None,
        "metrics": metrics,
        "records": primary,
        "ledgers": ledger_paths,
        "settings": {
            "run_mode": run_mode.value,
            "catalog": options.catalog,
            "timeout_s": base_settings.timeout_s,
            "deepseek_model": base_settings.deepseek_model,
            "deepseek_thinking": base_settings.deepseek_thinking,
            "timeout_source": f"DRIVEMIND_{run_mode.value.upper()}_TIMEOUT_S / MODE_TIMEOUTS",
        },
        "budget": {
            "preflight_estimate": preflight_estimate,
            "snapshot_after": budget.snapshot() if budget is not None else None,
            "trips": budget_trips,
            "ledger": str(options.budget_ledger) if options.budget_ledger is not None else None,
        },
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
    """Write raw per-case evidence, full metrics and budget evidence."""
    output_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, str] = {}
    cases_path = output_dir / f"cases-{result['suite']}.jsonl"
    with cases_path.open("w", encoding="utf-8", newline="\n") as out:
        for record in result["records"]:
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
    written["cases"] = str(cases_path)
    summary_path = output_dir / f"run-{result['suite']}.json"
    summary = {key: value for key, value in result.items() if key != "records"}
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    written["run"] = str(summary_path)
    metrics_path = output_dir / f"metrics-{result['suite']}.json"
    metrics_path.write_text(json.dumps(result["metrics"], ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    written["metrics"] = str(metrics_path)
    if result.get("budget"):
        budget_path = output_dir / f"budget-{result['suite']}.json"
        budget_path.write_text(json.dumps(result["budget"], ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
        written["budget"] = str(budget_path)
    return written
