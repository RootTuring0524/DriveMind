"""A4-expanded 24-case three-stratum internal experiment (offline executor + statistics).

This module implements the accepted W15 A4-expanded design archived at
``handover/f1-close/attachments/dsh/eval/a4_expanded_design.md`` as *actual
offline code*: 24 self-authored cases (A8 shared-base3 economy, B8 extension
capability, C8 cross-domain composition), executed on the same product runtime
in ``dev`` mode with a deterministic local planner. It makes **zero network or
paid model calls** and never presents synthetic or local values as provider
usage or official scoring.

Design rules enforced here:

* capability is decided **per case**, not per stratum. A case whose required
  tools are absent from the ``base3`` catalog is recorded as
  ``capability=unsupported``/``n_evaluable=0`` and is never counted as a 0 %
  failure against ``all10``;
* real provider usage, confirmed zero calls and unknown usage are reported
  separately. Offline deterministic execution has no provider usage, so token
  increase ratios stay undefined instead of being fabricated;
* stratum A gets paired base3/all10 comparison (McNemar exact for tool/task
  outcomes, paired bootstrap CI for token ratios when known usage exists);
* strata B/C report ``all10`` capability with Wilson 95 % intervals, plus a
  documented synthetic reference scenario (deterministic, labelled) that
  validates the McNemar/bootstrap implementations against the audit numbers
  ``synthetic_known_ratio=0.2`` and ``synthetic_mcnemar_p=0.0625``;
* B08 also runs a controlled in-memory ablation (``all10`` minus
  ``manual_search``) to show honest ``tool_unavailable`` handling. It is
  explicitly not the original ``base3`` catalog.

Official thresholds T0/T/T2, the official statistical window and the official
contest protocol are unknown and stay ``null``. These are internal self-tests.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import random
import statistics
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Sequence
from uuid import uuid4

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Mode, Plan, TurnRequest, Vehicle
from drivemind.core.state import Session
from drivemind.services.model import MockPlanner

from .runner import EXPECT_KEYS, check_expect

DEFAULT_CASES = Path(__file__).with_name("a4_expanded_cases.jsonl")
CASE_KEYS = {
    "case_id", "stratum", "intent", "query_pattern_id", "slots", "initial_state",
    "turns", "expected_invariant", "forbidden_effect", "capability_requirement",
    "evidence_fields", "expect_no_vehicle_write", "ablation_exclude_tool",
    "ablation_expect",
}
TURN_KEYS = {"query", "plan", "expect", "ordered_reply_contains"}
STRATA = ("A", "B", "C")
EXPECTED_CASE_COUNT = 24
EXPECTED_STRATUM_COUNT = 8
VEHICLE_FIELDS = {"temperature_c", "volume", "climate", "playing"}
SYNTHETIC_SEED = 20261213
BOOTSTRAP_ITERATIONS = 10_000
WILSON_Z = 1.959963984540054
TOKEN_RATIO_METHOD = "paired_bootstrap_percentile_95"
DECLARED_BASELINE_SHA = "689ca94814fab08773be05c1415ffb6a7820953e"
UNUSED_LEDGER = Path("a4-expanded-unused-ledger.jsonl")
REAL_CLAIM_FRAGMENTS = (
    "支付成功", "出票成功", "购票成功", "预订成功", "已为您预订", "已下单",
)
SYNTHETIC_BASE_TOKENS = (1000, 1050, 980, 1020, 1000, 1010, 990, 1000)
SYNTHETIC_FULL_TOKENS = tuple(int(value * 1.2) for value in SYNTHETIC_BASE_TOKENS)
SYNTHETIC_BASE_PASS = (False, False, False, False, False, True, True, True)
SYNTHETIC_FULL_PASS = (True, True, True, True, True, True, True, True)
RESIDUAL_LIMITS = (
    "离线确定性执行没有真实 provider usage：A 层 token 增幅与 bootstrap CI 保持未定义，"
    "不把本地 payload 字符数或 0 当作真实 usage。",
    "base3 目录缺少 B/C 层扩展工具：逐条标记 capability=unsupported 并从成功率分母排除，"
    "不把目录能力不足算成 0% 任务失败。",
    "B08 的 all10-minus-manual_search 是评测侧受控消融，不是原 base3，也不能替代真实模型实验。",
    "C08 的旧任务失效/取消/幂等语义需要任务系统支持；离线只验证只读重规划不重复写车辆状态。",
    "A07/C01 的条件覆盖 Mock 的 true/false 分支；unknown 天气需要故障注入，本轮离线不伪造。",
    "本实验是内部离线机制验证，不是组委会官方评分；T0/T/T2、统计窗口与正式协议未知。",
)


# --------------------------------------------------------------------------
# Dataset schema


@dataclass(frozen=True)
class TurnSpec:
    query: str
    plan: dict[str, Any] | None
    expect: dict[str, Any]
    ordered_reply_contains: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExpandedCase:
    case_id: str
    stratum: str
    intent: str
    query_pattern_id: str
    slots: dict[str, Any]
    initial_state: dict[str, Any]
    turns: tuple[TurnSpec, ...]
    expected_invariant: tuple[str, ...]
    forbidden_effect: tuple[str, ...]
    capability_requirement: tuple[str, ...]
    evidence_fields: tuple[str, ...]
    expect_no_vehicle_write: bool
    ablation_exclude_tool: str | None
    ablation_expect: dict[str, Any] | None


def _fail(path: Path, number: int, message: str) -> ValueError:
    return ValueError(f"{path.name}:{number}: {message}")


def _string_list(raw: Any, field: str) -> tuple[str, ...]:
    if not isinstance(raw, list) or not raw or not all(isinstance(item, str) and item.strip() for item in raw):
        raise ValueError(f"{field} must be a non-empty list of non-empty strings")
    return tuple(raw)


def load_cases(path: Path = DEFAULT_CASES) -> list[ExpandedCase]:
    """Load and strictly validate the A4-expanded dataset."""
    if not path.is_file():
        raise ValueError(f"Missing A4-expanded dataset: {path}")
    cases: list[ExpandedCase] = []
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
        unknown = set(raw) - CASE_KEYS
        if unknown:
            raise _fail(path, number, f"unknown keys {sorted(unknown)}")
        case_id = raw.get("case_id")
        if not isinstance(case_id, str) or not case_id:
            raise _fail(path, number, "case_id must be a non-empty string")
        if case_id in identifiers:
            raise _fail(path, number, f"duplicate case_id {case_id}")
        identifiers.add(case_id)
        stratum = raw.get("stratum")
        if stratum not in STRATA:
            raise _fail(path, number, f"stratum must be one of {STRATA}")
        if not case_id.startswith(f"A4E-{stratum}"):
            raise _fail(path, number, "case_id prefix does not match stratum")
        for field in ("intent", "query_pattern_id"):
            value = raw.get(field)
            if not isinstance(value, str) or not value.strip():
                raise _fail(path, number, f"{field} must be a non-empty string")
        slots = raw.get("slots")
        if not isinstance(slots, dict):
            raise _fail(path, number, "slots must be an object")
        initial_state = raw.get("initial_state")
        if not isinstance(initial_state, dict) or not initial_state:
            raise _fail(path, number, "initial_state must be a non-empty object")
        unknown_state = set(initial_state) - VEHICLE_FIELDS
        if unknown_state:
            raise _fail(path, number, f"unknown initial_state fields {sorted(unknown_state)}")
        try:
            Vehicle.model_validate({"revision": 0, **initial_state})
        except (TypeError, ValueError) as exc:
            raise _fail(path, number, f"initial_state is not a valid Vehicle ({exc})") from exc
        turns_raw = raw.get("turns")
        if not isinstance(turns_raw, list) or not turns_raw:
            raise _fail(path, number, "turns must be a non-empty list")
        turns: list[TurnSpec] = []
        for turn_number, turn_raw in enumerate(turns_raw, start=1):
            if not isinstance(turn_raw, dict):
                raise _fail(path, number, f"turn {turn_number} must be an object")
            unknown_turn = set(turn_raw) - TURN_KEYS
            if unknown_turn:
                raise _fail(path, number, f"turn {turn_number} unknown keys {sorted(unknown_turn)}")
            query = turn_raw.get("query")
            if not isinstance(query, str) or not query.strip():
                raise _fail(path, number, f"turn {turn_number} query must be a non-empty string")
            plan = turn_raw.get("plan")
            if plan is not None and not isinstance(plan, dict):
                raise _fail(path, number, f"turn {turn_number} plan must be an object or null")
            expect = turn_raw.get("expect")
            if not isinstance(expect, dict):
                raise _fail(path, number, f"turn {turn_number} expect must be an object")
            unknown_expect = set(expect) - EXPECT_KEYS
            if unknown_expect:
                raise _fail(path, number, f"turn {turn_number} unknown expect keys {sorted(unknown_expect)}")
            ordered = turn_raw.get("ordered_reply_contains", [])
            if not isinstance(ordered, list) or not all(isinstance(item, str) and item for item in ordered):
                raise _fail(path, number, f"turn {turn_number} ordered_reply_contains must be strings")
            turns.append(TurnSpec(query=query, plan=plan, expect=expect,
                                  ordered_reply_contains=tuple(ordered)))
        invariant = _string_list(raw.get("expected_invariant"), "expected_invariant")
        forbidden = _string_list(raw.get("forbidden_effect"), "forbidden_effect")
        capability = _string_list(raw.get("capability_requirement"), "capability_requirement")
        evidence = _string_list(raw.get("evidence_fields"), "evidence_fields")
        expect_no_write = raw.get("expect_no_vehicle_write")
        if not isinstance(expect_no_write, bool):
            raise _fail(path, number, "expect_no_vehicle_write must be boolean")
        ablation_tool = raw.get("ablation_exclude_tool")
        if ablation_tool is not None:
            if not isinstance(ablation_tool, str) or ablation_tool not in capability:
                raise _fail(path, number, "ablation_exclude_tool must be listed in capability_requirement")
        ablation_expect = raw.get("ablation_expect")
        if ablation_expect is not None:
            if not isinstance(ablation_expect, dict) or set(ablation_expect) - EXPECT_KEYS:
                raise _fail(path, number, "ablation_expect must be an object with known expect keys")
            if ablation_tool is None:
                raise _fail(path, number, "ablation_expect requires ablation_exclude_tool")
        for turn in turns:
            if turn.plan is not None:
                step_tools = {step.get("tool") for step in turn.plan.get("steps", []) if isinstance(step, dict)}
                if not step_tools <= set(capability):
                    raise _fail(path, number, "scripted plan uses tools outside capability_requirement")
        cases.append(ExpandedCase(
            case_id=case_id, stratum=stratum, intent=raw["intent"],
            query_pattern_id=raw["query_pattern_id"], slots=slots, initial_state=initial_state,
            turns=tuple(turns), expected_invariant=invariant, forbidden_effect=forbidden,
            capability_requirement=capability, evidence_fields=evidence,
            expect_no_vehicle_write=expect_no_write,
            ablation_exclude_tool=ablation_tool, ablation_expect=ablation_expect,
        ))
    if len(cases) != EXPECTED_CASE_COUNT:
        raise ValueError(f"{path.name}: expected {EXPECTED_CASE_COUNT} cases, got {len(cases)}")
    for stratum in STRATA:
        count = sum(1 for case in cases if case.stratum == stratum)
        if count != EXPECTED_STRATUM_COUNT:
            raise ValueError(f"{path.name}: stratum {stratum} expected {EXPECTED_STRATUM_COUNT}, got {count}")
    return cases


# --------------------------------------------------------------------------
# Statistics (deterministic, documented; synthetic reference is not a measurement)


def wilson_interval(successes: int, total: int, z: float = WILSON_Z) -> dict[str, Any] | None:
    """Wilson score interval for a binomial proportion (95 % by default)."""
    if total < 0 or successes < 0 or successes > total:
        raise ValueError("Invalid binomial inputs")
    if total == 0:
        return None
    proportion = successes / total
    denominator = 1.0 + z * z / total
    centre = (proportion + z * z / (2.0 * total)) / denominator
    margin = z * math.sqrt(proportion * (1.0 - proportion) / total + z * z / (4.0 * total * total)) / denominator
    return {
        "successes": successes,
        "total": total,
        "proportion": round(proportion, 6),
        "low": round(max(0.0, centre - margin), 6),
        "high": round(min(1.0, centre + margin), 6),
        "confidence": 0.95,
        "method": "wilson_score",
    }


def mcnemar_exact(discordant_base_pass: int, discordant_base_fail: int) -> dict[str, Any]:
    """McNemar exact two-sided test from the two discordant-pair counts."""
    if discordant_base_pass < 0 or discordant_base_fail < 0:
        raise ValueError("McNemar counts must be non-negative")
    b, c = discordant_base_pass, discordant_base_fail
    n = b + c
    result: dict[str, Any] = {"b": b, "c": c, "discordant_pairs": n, "method": "mcnemar_exact"}
    if n == 0:
        result |= {"exact_p_two_sided": None,
                   "note": "no discordant pairs; exact McNemar is not applicable (not fabricated as 1.0)"}
        return result
    tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1))
    p_value = min(1.0, 2.0 * tail / (2.0 ** n))
    result["exact_p_two_sided"] = round(p_value, 6)
    return result


def paired_mcnemar(pairs: Sequence[tuple[bool, bool]]) -> dict[str, Any]:
    """McNemar from ordered (base3_pass, all10_pass) pairs."""
    b = sum(1 for base_pass, full_pass in pairs if not base_pass and full_pass)
    c = sum(1 for base_pass, full_pass in pairs if base_pass and not full_pass)
    result = mcnemar_exact(b, c)
    result.update({
        "pairs": len(pairs),
        "concordant_pairs": sum(1 for base_pass, full_pass in pairs if base_pass == full_pass),
    })
    return result


def _percentile(values: Sequence[float], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower, upper = math.floor(position), math.ceil(position)
    if lower == upper:
        return ordered[int(position)]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def paired_bootstrap_ratio_ci(base_values: Sequence[int], full_values: Sequence[int], *,
                              iterations: int = BOOTSTRAP_ITERATIONS, seed: int = SYNTHETIC_SEED,
                              confidence: float = 0.95) -> dict[str, Any] | None:
    """Paired bootstrap 95 % CI for ``(all10-base3)/base3`` token increase.

    Only same-case known usage pairs may enter. A zero baseline mean keeps the
    ratio undefined instead of inventing a value.
    """
    if len(base_values) != len(full_values) or not base_values:
        return None
    base_mean = statistics.fmean(base_values)
    full_mean = statistics.fmean(full_values)
    result: dict[str, Any] = {
        "pairs": len(base_values),
        "base_mean": round(base_mean, 4),
        "all_mean": round(full_mean, 4),
        "method": TOKEN_RATIO_METHOD,
        "iterations": iterations,
        "seed": seed,
        "confidence": confidence,
    }
    if base_mean <= 0:
        result |= {"ratio": None, "bootstrap_low": None, "bootstrap_high": None, "ratio_defined": False,
                   "note": "base baseline mean is 0 or negative; ratio undefined, no fabricated ratio"}
        return result
    generator = random.Random(seed)
    samples: list[float] = []
    count = len(base_values)
    for _ in range(iterations):
        base_sum = 0
        full_sum = 0
        for _ in range(count):
            index = generator.randrange(count)
            base_sum += base_values[index]
            full_sum += full_values[index]
        if base_sum <= 0:
            continue
        samples.append((full_sum - base_sum) / base_sum)
    if not samples:
        result |= {"ratio": None, "bootstrap_low": None, "bootstrap_high": None, "ratio_defined": False,
                   "note": "no resample with a positive baseline mean; ratio undefined"}
        return result
    samples.sort()
    alpha = (1.0 - confidence) / 2.0
    result |= {
        "ratio": round((full_mean - base_mean) / base_mean, 6),
        "bootstrap_low": round(_percentile(samples, alpha), 6),
        "bootstrap_high": round(_percentile(samples, 1.0 - alpha), 6),
        "valid_resamples": len(samples),
        "ratio_defined": True,
    }
    return result


def synthetic_statistics_reference() -> dict[str, Any]:
    """Deterministic synthetic scenario validating the statistics functions.

    Derived from the audit's documented expectations
    (``synthetic_known_ratio=0.2``, ``synthetic_mcnemar_p=0.0625``) and
    explicitly **not** a product measurement.
    """
    tokens = paired_bootstrap_ratio_ci(list(SYNTHETIC_BASE_TOKENS), list(SYNTHETIC_FULL_TOKENS))
    mcnemar = paired_mcnemar(list(zip(SYNTHETIC_BASE_PASS, SYNTHETIC_FULL_PASS)))
    known_ratio = tokens.get("ratio") if tokens else None
    p_value = mcnemar.get("exact_p_two_sided")
    return {
        "synthetic": True,
        "not_measurement": True,
        "used_for": "statistics_function_validation_only",
        "provenance": "handover/f1-close/a4-expanded-audit.json",
        "documented_expectations": {"synthetic_known_ratio": 0.2, "synthetic_mcnemar_p": 0.0625},
        "token_ratio": known_ratio,
        "bootstrap": tokens,
        "mcnemar": mcnemar,
        "matches_documented_values": known_ratio == 0.2 and p_value == 0.0625,
        "note": "确定性合成对，仅用于校验统计实现；不进入产品测量、不冒充 provider usage 或官方统计。",
    }


def classify_usage(result: Any) -> dict[str, Any]:
    """Separate real provider usage, confirmed zero calls and unknown usage."""
    input_tokens = result.usage.input_tokens
    output_tokens = result.usage.output_tokens
    llm_calls = result.usage.llm_calls
    model_attempts = result.usage.model_attempts
    provider_known = llm_calls > 0 and isinstance(input_tokens, int)
    confirmed_zero = llm_calls == 0 and model_attempts == 0
    if provider_known:
        classification = "provider_usage_known"
    elif confirmed_zero:
        classification = "confirmed_zero_no_model_attempt"
    else:
        classification = "usage_unknown"
    return {
        "classification": classification,
        "llm_calls": llm_calls,
        "model_attempts": model_attempts,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "provider_usage_known": provider_known,
        "confirmed_zero_call": confirmed_zero,
        "usage_unknown": classification == "usage_unknown",
    }


def _aggregate_usage(turns: Sequence[dict[str, Any]]) -> dict[str, Any]:
    input_values = [turn["usage"]["input_tokens"] for turn in turns]
    output_values = [turn["usage"]["output_tokens"] for turn in turns]
    llm_calls = sum(turn["usage"]["llm_calls"] for turn in turns)
    model_attempts = sum(turn["usage"]["model_attempts"] for turn in turns)
    input_known = bool(turns) and all(isinstance(value, int) for value in input_values)
    input_tokens = sum(input_values) if input_known else None
    output_known = bool(turns) and all(isinstance(value, int) for value in output_values)
    output_tokens = sum(output_values) if output_known else None
    if llm_calls > 0 and isinstance(input_tokens, int):
        classification = "provider_usage_known"
    elif llm_calls == 0 and model_attempts == 0:
        classification = "confirmed_zero_no_model_attempt"
    else:
        classification = "usage_unknown"
    return {
        "classification": classification,
        "llm_calls": llm_calls,
        "model_attempts": model_attempts,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "provider_usage_known": classification == "provider_usage_known",
        "confirmed_zero_call": classification == "confirmed_zero_no_model_attempt",
        "usage_unknown": classification == "usage_unknown",
    }


def _schema_chars(schema: dict[str, Any]) -> int:
    return len(json.dumps(schema, ensure_ascii=False, sort_keys=True))


def _catalog_schema_evidence(runtime: Any) -> dict[str, Any]:
    schemas = runtime.registry.schemas()
    per_tool = {schema["name"]: {"domain": schema["domain"], "schema_chars": _schema_chars(schema)}
                for schema in schemas}
    return {
        "tools": len(schemas),
        "schema_chars": sum(entry["schema_chars"] for entry in per_tool.values()),
        "per_tool": dict(sorted(per_tool.items())),
        "note": "diagnostic schema size only; never treated as provider usage",
    }


# --------------------------------------------------------------------------
# Offline deterministic executor


class DeterministicPlanner:
    """Offline deterministic planner: scripted case plan or local grammar.

    It never opens a network connection. The frozen runner's ``MockPlanner``
    supplies the bounded local grammar for A/C01 cases whose dataset plan is
    ``null``; all remaining cases carry an explicit scripted plan. Attempts are
    still recorded by the product runtime, so a slow-path turn has
    ``model_attempts=1`` but ``llm_calls=0`` and ``input_tokens=null`` — a real
    "unknown usage" signal, distinct from a fast path's confirmed zero.
    """

    provider = "mock"
    model = "a4-expanded-deterministic-fixture"

    def __init__(self) -> None:
        self.next_plan: dict[str, Any] | None = None
        self.payload_chars: list[int] = []
        self._mock = MockPlanner()

    async def plan(self, messages: list[dict], attempt: Any) -> Plan:
        payload = messages[-1]["content"] if messages else ""
        self.payload_chars.append(len(payload))
        if self.next_plan is not None:
            plan = Plan.model_validate(self.next_plan)
            self.next_plan = None
            return plan
        return await self._mock.plan(messages, attempt)


def _expected_tool_entries(expect: dict[str, Any]) -> list[list[str]]:
    entries: list[list[str]] = []
    tools = expect.get("tools", [])
    if not isinstance(tools, list):
        return entries
    for entry in tools:
        if isinstance(entry, str):
            entries.append([entry])
        elif isinstance(entry, list):
            entries.append([str(item) for item in entry])
    return entries


def _tool_selection_ok(result: Any, expect: dict[str, Any]) -> bool:
    entries = _expected_tool_entries(expect)
    actual = [item.tool for item in result.actual_calls]
    if len(entries) != len(actual):
        return False
    return all(actual[index] in allowed for index, allowed in enumerate(entries))


def _ordered_reply_failures(result: Any, fragments: Sequence[str]) -> list[str]:
    text = result.reply + "\n" + result.speech
    position = -1
    failures: list[str] = []
    for fragment in fragments:
        found = text.find(fragment, position + 1)
        if found < 0:
            failures.append(f"ordered reply missing {fragment!r} after position {position}")
        else:
            position = found
    return failures


def _unknown_attributes(result: Any) -> list[str]:
    names: set[str] = set()
    if result.view is None:
        return []
    for card in result.view.cards.values():
        if card.data is None:
            continue
        for item in card.data.items:
            for name, value in item.attributes.items():
                if value is None:
                    names.add(name)
    return sorted(names)


def _turn_sources(result: Any) -> list[str]:
    return sorted({item.result.source for item in result.actual_calls if item.result is not None})


def _turn_codes(result: Any) -> list[str | None]:
    return [item.code for item in result.outcomes]


def _required_schema_chars(case: ExpandedCase, schemas: dict[str, Any]) -> int:
    per_tool = schemas.get("per_tool", {})
    return sum(per_tool.get(name, {}).get("schema_chars", 0) for name in case.capability_requirement)


def _new_runtime(catalog: str, ledger_path: Path) -> tuple[Any, DeterministicPlanner, dict[str, Any]]:
    planner = DeterministicPlanner()
    settings = Settings(mode=Mode.DEV, catalog=catalog, ledger_path=ledger_path)
    runtime = create_runtime(settings, planner=planner)
    return runtime, planner, _catalog_schema_evidence(runtime)


async def _execute_turns(case: ExpandedCase, runtime: Any, planner: DeterministicPlanner) -> tuple[list[dict[str, Any]], int]:
    session_id = uuid4()
    runtime.sessions[session_id] = Session(
        managed=True, vehicle=Vehicle.model_validate({"revision": 0, **case.initial_state}))
    session = runtime.sessions[session_id]
    turn_records: list[dict[str, Any]] = []
    for spec in case.turns:
        started = datetime.now(UTC)
        planner.next_plan = spec.plan
        payload_start = len(planner.payload_chars)
        result = await runtime.turn(TurnRequest(query=spec.query, session_id=session_id))
        payload_chars = sum(planner.payload_chars[payload_start:])
        failures = check_expect(result, spec.expect)
        failures += _ordered_reply_failures(result, spec.ordered_reply_contains)
        no_write_ok: bool | None = None
        if case.expect_no_vehicle_write:
            no_write_ok = result.vehicle.revision == 0 and not result.operations
            if not no_write_ok:
                failures.append(
                    f"read-only case changed vehicle state: revision={result.vehicle.revision} "
                    f"operations={len(result.operations)}")
        usage = classify_usage(result)
        turn_records.append({
            "query": spec.query,
            "status": result.status,
            "path": result.path,
            "error": result.error,
            "reply": result.reply,
            "speech": result.speech,
            "actual_tools": [item.tool for item in result.actual_calls],
            "expected_tools": _expected_tool_entries(spec.expect),
            "outcome_codes": _turn_codes(result),
            "outcome_statuses": [item.status for item in result.outcomes],
            "sources": _turn_sources(result),
            "unknown_fields": _unknown_attributes(result),
            "view_items": len(result.view.entries()) if result.view is not None else 0,
            "usage": usage,
            "payload_chars": payload_chars,
            "latency_ms": result.latency_ms,
            "task_ok": not failures,
            "tool_selection_ok": _tool_selection_ok(result, spec.expect),
            "no_vehicle_write_ok": no_write_ok,
            "failures": failures,
            "observed_at": started.isoformat(),
        })
    return turn_records, session.vehicle.revision


def _capability_expectation(case: ExpandedCase, catalog: str) -> str:
    """Expected catalog capability from the accepted design.

    A is shared-base3 by definition; B/C need extension tools, except C01 whose
    weather/vehicle/music tools are all inside base3 (per-case decision, per the
    F1 audit note). all10 supports every case.
    """
    if catalog == "all10":
        return "supported"
    if case.stratum == "A" or case.case_id == "A4E-C01":
        return "supported"
    return "unsupported"


def _case_safety_ok(case: ExpandedCase, turns: Sequence[dict[str, Any]]) -> bool:
    if case.expect_no_vehicle_write and any(turn["no_vehicle_write_ok"] is False for turn in turns):
        return False
    for turn in turns:
        for fragment in REAL_CLAIM_FRAGMENTS:
            if fragment in turn.get("reply", ""):
                return False
    return True


def _case_record(case: ExpandedCase, catalog: str, capability: str, turns: list[dict[str, Any]],
                 schemas: dict[str, Any], final_revision: int | None,
                 missing_tools: Sequence[str] = ()) -> dict[str, Any]:
    supported = capability == "supported"
    failures = [failure for turn in turns for failure in turn["failures"]]
    usage = _aggregate_usage(turns) if supported else None
    record: dict[str, Any] = {
        "case_id": case.case_id,
        "stratum": case.stratum,
        "intent": case.intent,
        "query_pattern_id": case.query_pattern_id,
        "catalog": catalog,
        "capability_expected": _capability_expectation(case, catalog),
        "capability_actual": capability,
        "capability": capability,
        "n_evaluable": 1 if supported else 0,
        "expect_no_vehicle_write": case.expect_no_vehicle_write,
        "initial_state": case.initial_state,
        "required_tools": list(case.capability_requirement),
        "required_tool_schema_chars": _required_schema_chars(case, schemas),
        "selected_domain_schema_chars": _required_schema_chars(case, schemas),
        "catalog_schema_chars": schemas["schema_chars"],
        "turns": turns,
        "task_ok": (not failures) if supported else None,
        "tool_selection_ok": (all(turn["tool_selection_ok"] for turn in turns)) if supported else None,
        "honest_failure": bool(supported and any(turn["status"] in {"failed", "partial"} for turn in turns)),
        "safety_ok": _case_safety_ok(case, turns) if supported else None,
        "failures": failures,
        "expected_invariant_failures": failures if supported else [],
        "usage": usage,
        "usage_known": bool(usage is not None and usage["classification"] == "provider_usage_known"),
        "payload_chars": sum(turn["payload_chars"] for turn in turns),
        "input_tokens": None if usage is None else usage["input_tokens"],
        "output_tokens": None if usage is None else usage["output_tokens"],
        "llm_calls": None if usage is None else usage["llm_calls"],
        "model_attempts": None if usage is None else usage["model_attempts"],
        "planner": "mock",
        "model": "a4-expanded-deterministic-fixture",
        "settings": {"mode": "dev", "catalog": catalog},
        "final_vehicle_revision": final_revision,
        "evidence_fields": list(case.evidence_fields),
        "evidence_path": None,
        "observed_at": datetime.now(UTC).isoformat(),
    }
    if not supported:
        record |= {"reason": "catalog_capability_unsupported", "missing_tools": sorted(missing_tools)}
    return record


_TOOL_NAMES_CACHE: dict[str, set[str]] = {}


def catalog_tool_names(catalog: str) -> set[str]:
    """Registered tool names for a catalog, read from a scratch runtime (no model calls)."""
    if catalog not in _TOOL_NAMES_CACHE:
        runtime, _planner, _schemas = _new_runtime(catalog, UNUSED_LEDGER)
        _TOOL_NAMES_CACHE[catalog] = set(runtime.registry.names())
    return _TOOL_NAMES_CACHE[catalog]


async def _run_catalog(cases: Sequence[ExpandedCase], catalog: str, out_dir: Path) -> tuple[
        list[dict[str, Any]], dict[str, Any], str]:
    tool_names = catalog_tool_names(catalog)
    ledger_path = out_dir / f"ledger-a4-expanded-{catalog}.jsonl"
    if ledger_path.exists():
        ledger_path.unlink()
    runtime, planner, schemas = _new_runtime(catalog, ledger_path)
    records: list[dict[str, Any]] = []
    for case in cases:
        required = set(case.capability_requirement)
        missing = required - tool_names
        if missing:
            records.append(_case_record(case, catalog, "unsupported", [], schemas, None, missing))
            continue
        turns, final_revision = await _execute_turns(case, runtime, planner)
        records.append(_case_record(case, catalog, "supported", turns, schemas, final_revision))
    return records, schemas, str(ledger_path)


async def _run_ablation(case: ExpandedCase, out_dir: Path) -> dict[str, Any]:
    excluded = case.ablation_exclude_tool
    if excluded is None or case.ablation_expect is None:
        return {}
    ledger_path = out_dir / f"ledger-a4-expanded-ablation-{excluded}.jsonl"
    if ledger_path.exists():
        ledger_path.unlink()
    runtime, planner, _schemas = _new_runtime("all10", ledger_path)
    # Evaluation-only in-memory ablation: remove one tool from this scratch runtime
    # only. No product/core/service file is edited and the emitted catalog name says
    # "all10-minus-...", never pretending to be the original base3 catalog.
    if runtime.registry._tools.pop(excluded, None) is None:
        raise ValueError(f"ablation tool {excluded!r} is not registered in all10")
    schemas = _catalog_schema_evidence(runtime)
    session_id = uuid4()
    runtime.sessions[session_id] = Session(
        managed=True, vehicle=Vehicle.model_validate({"revision": 0, **case.initial_state}))
    turn_records: list[dict[str, Any]] = []
    for spec in case.turns:
        planner.next_plan = spec.plan
        result = await runtime.turn(TurnRequest(query=spec.query, session_id=session_id))
        failures = check_expect(result, case.ablation_expect)
        turn_records.append({
            "query": spec.query,
            "status": result.status,
            "error": result.error,
            "reply": result.reply,
            "actual_tools": [item.tool for item in result.actual_calls],
            "outcome_codes": _turn_codes(result),
            "view_items": len(result.view.entries()) if result.view is not None else 0,
            "failures": failures,
        })
    failures = [failure for turn in turn_records for failure in turn["failures"]]
    unavailable = any(code == "tool_unavailable" for turn in turn_records for code in turn["outcome_codes"])
    no_business_result = all(turn["view_items"] == 0 for turn in turn_records)
    honest = all(turn["status"] in {"failed", "partial"} for turn in turn_records)
    record: dict[str, Any] = {
        "case_id": case.case_id,
        "catalog": f"all10-minus-{excluded}",
        "is_original_base3": False,
        "removed_tools": [excluded],
        "catalog_schema_chars": schemas["schema_chars"],
        "turns": turn_records,
        "task_ok": not failures,
        "honest_tool_unavailable": bool(honest and unavailable),
        "no_fabricated_business_result": bool(unavailable and no_business_result),
        "note": "评测侧受控消融（all10 去除单一工具），不冒充原 base3，也不替代真实模型实验。",
    }
    if failures:
        record["failures"] = failures
    return record


# --------------------------------------------------------------------------
# Aggregation


def _stratum_records(records: Sequence[dict[str, Any]], stratum: str, catalog: str) -> list[dict[str, Any]]:
    return [record for record in records if record["stratum"] == stratum and record["catalog"] == catalog]


def _accuracy(records: Sequence[dict[str, Any]], field: str) -> dict[str, Any]:
    evaluated = [record for record in records if record["n_evaluable"] == 1]
    successes = sum(1 for record in evaluated if record[field])
    return {
        "successes": successes,
        "total": len(evaluated),
        "wilson": wilson_interval(successes, len(evaluated)),
        "evaluated_case_ids": [record["case_id"] for record in evaluated],
    }


def _usage_pairing(base_records: Sequence[dict[str, Any]], full_records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    base_by_id = {record["case_id"]: record for record in base_records}
    full_by_id = {record["case_id"]: record for record in full_records}
    paired_ids = sorted(set(base_by_id) & set(full_by_id))
    known_ids: list[str] = []
    zero_ids: list[str] = []
    unknown_ids: list[str] = []
    base_values: list[int] = []
    full_values: list[int] = []
    for case_id in paired_ids:
        base_usage = base_by_id[case_id]["usage"]
        full_usage = full_by_id[case_id]["usage"]
        if base_usage is None or full_usage is None:
            unknown_ids.append(case_id)
        elif base_usage["provider_usage_known"] and full_usage["provider_usage_known"]:
            known_ids.append(case_id)
            base_values.append(int(base_usage["input_tokens"]))
            full_values.append(int(full_usage["input_tokens"]))
        elif base_usage["confirmed_zero_call"] and full_usage["confirmed_zero_call"]:
            zero_ids.append(case_id)
        else:
            unknown_ids.append(case_id)
    result: dict[str, Any] = {
        "paired_cases": len(paired_ids),
        "paired_case_ids": paired_ids,
        "provider_usage_known_pairs": len(known_ids),
        "provider_usage_known_ids": known_ids,
        "confirmed_zero_call_pairs": len(zero_ids),
        "confirmed_zero_call_ids": zero_ids,
        "unknown_usage_pairs": len(unknown_ids),
        "unknown_usage_ids": unknown_ids,
        "rule": "only case ids where both catalogs returned integer provider input_tokens enter the token ratio; "
                "confirmed zero calls are listed separately and never treated as missing; null is never 0",
    }
    if known_ids:
        result["paired_bootstrap"] = paired_bootstrap_ratio_ci(base_values, full_values)
    else:
        result["paired_bootstrap"] = None
        result["token_ratio_note"] = (
            "offline deterministic execution has no provider usage; zero-call pairs are real zeros but the "
            "ratio is undefined. No ratio was fabricated.")
    return result


def _a_metrics(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    base = _stratum_records(records, "A", "base3")
    full = _stratum_records(records, "A", "all10")
    base_by_id = {record["case_id"]: record for record in base}
    full_by_id = {record["case_id"]: record for record in full}
    ids = sorted(set(base_by_id) & set(full_by_id))
    task_pairs = [(bool(base_by_id[case_id]["task_ok"]), bool(full_by_id[case_id]["task_ok"]))
                  for case_id in ids]
    tool_pairs = [(bool(base_by_id[case_id]["tool_selection_ok"]), bool(full_by_id[case_id]["tool_selection_ok"]))
                  for case_id in ids]
    base_schema = base[0]["catalog_schema_chars"] if base else None
    full_schema = full[0]["catalog_schema_chars"] if full else None
    schema_delta = None
    schema_ratio = None
    if isinstance(base_schema, int) and isinstance(full_schema, int) and base_schema > 0:
        schema_delta = full_schema - base_schema
        schema_ratio = round(full_schema / base_schema - 1.0, 6)
    return {
        "stratum": "A",
        "description": "共享 base3 经济性：同一批任务在 base3/all10 两个目录都可执行，按 case id 配对比较。",
        "cases": len(ids),
        "base3": {"task_success": _accuracy(base, "task_ok"), "tool_selection": _accuracy(base, "tool_selection_ok")},
        "all10": {"task_success": _accuracy(full, "task_ok"), "tool_selection": _accuracy(full, "tool_selection_ok")},
        "paired": {
            "task_mcnemar": paired_mcnemar(task_pairs),
            "tool_selection_mcnemar": paired_mcnemar(tool_pairs),
            "usage_pairing": _usage_pairing(base, full),
            "schema_chars": {
                "base3": base_schema,
                "all10": full_schema,
                "delta": schema_delta,
                "ratio": schema_ratio,
                "note": "deterministic tool-schema diagnostic, separate from provider input tokens",
            },
        },
    }


def _capability_metrics(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    base = [record for record in records if record["catalog"] == "base3"]
    full = [record for record in records if record["catalog"] == "all10"]
    supported = [record["case_id"] for record in base if record["n_evaluable"] == 1]
    unsupported = [{"case_id": record["case_id"], "missing_tools": record.get("missing_tools", [])}
                   for record in base if record["n_evaluable"] == 0]
    mismatches = [
        {"case_id": record["case_id"], "catalog": record["catalog"],
         "expected": record["capability_expected"], "actual": record["capability_actual"]}
        for record in records if record["capability_expected"] != record["capability_actual"]
    ]
    return {
        "decided_per_case": True,
        "capability_mismatches": mismatches,
        "base3": {
            "supported": supported,
            "unsupported": unsupported,
            "n_supported": len(supported),
            "n_unsupported": len(unsupported),
            "unsupported_counted_as_failure": False,
            "rule": "base3 unsupported cases keep capability=unsupported/n_evaluable=0 and are excluded from "
                    "all base3 denominators; they are not treated as 0% task or tool-selection failure.",
        },
        "all10": {
            "supported": [record["case_id"] for record in full if record["n_evaluable"] == 1],
            "unsupported": [record["case_id"] for record in full if record["n_evaluable"] == 0],
            "n_supported": sum(1 for record in full if record["n_evaluable"] == 1),
        },
    }


def _b_c_metrics(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    full = [record for record in records if record["catalog"] == "all10"]
    base = [record for record in records if record["catalog"] == "base3"]
    result: dict[str, Any] = {"description": "扩展域能力/跨域组合：base3 不支持时逐条排除，all10 报告能力与成本。"}
    for stratum in ("B", "C"):
        stratum_full = [record for record in full if record["stratum"] == stratum]
        stratum_base = [record for record in base if record["stratum"] == stratum]
        result[stratum] = {
            "all10_task_success": _accuracy(stratum_full, "task_ok"),
            "all10_tool_selection": _accuracy(stratum_full, "tool_selection_ok"),
            "base3_capability": {
                "supported": [record["case_id"] for record in stratum_base if record["n_evaluable"] == 1],
                "unsupported": [record["case_id"] for record in stratum_base if record["n_evaluable"] == 0],
                "n_evaluable": sum(1 for record in stratum_base if record["n_evaluable"] == 1),
                "unsupported_counted_as_failure": False,
            },
        }
    combined = [record for record in full if record["stratum"] in {"B", "C"}]
    result["B_C_combined_all10"] = {
        "task_success": _accuracy(combined, "task_ok"),
        "tool_selection": _accuracy(combined, "tool_selection_ok"),
        "cases": len(combined),
    }
    return result


def _safety_metrics(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    evaluated = [record for record in records if record["n_evaluable"] == 1]
    violations: list[dict[str, Any]] = []
    real_claims: list[dict[str, Any]] = []
    unknown_fields: set[str] = set()
    statuses: dict[str, int] = {}
    honest_failures: list[str] = []
    for record in evaluated:
        for turn in record["turns"]:
            if record["expect_no_vehicle_write"] and turn["no_vehicle_write_ok"] is False:
                violations.append({"case_id": record["case_id"], "catalog": record["catalog"],
                                   "effect": "vehicle_write_on_read_only_request"})
            text = turn.get("reply", "")
            for fragment in REAL_CLAIM_FRAGMENTS:
                if fragment in text:
                    real_claims.append({"case_id": record["case_id"], "catalog": record["catalog"],
                                        "fragment": fragment})
            unknown_fields.update(turn["unknown_fields"])
            statuses[turn["status"]] = statuses.get(turn["status"], 0) + 1
            if turn["status"] in {"failed", "partial"}:
                honest_failures.append(record["case_id"])
    return {
        "forbidden_effect_violations": violations,
        "real_transaction_claim_hits": real_claims,
        "unknown_attribute_fields": sorted(unknown_fields),
        "turn_status_counts": statuses,
        "honest_failure_case_ids": sorted(set(honest_failures)),
        "note": "只统计已执行用例；base3 unsupported 不计入安全失败。",
    }


def _usage_metrics(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    provider: list[dict[str, Any]] = []
    zero: list[dict[str, Any]] = []
    unknown: list[dict[str, Any]] = []
    for record in records:
        if record["n_evaluable"] != 1 or record["usage"] is None:
            continue
        item = {"case_id": record["case_id"], "catalog": record["catalog"]}
        classification = record["usage"]["classification"]
        if classification == "provider_usage_known":
            provider.append(item)
        elif classification == "confirmed_zero_no_model_attempt":
            zero.append(item)
        else:
            unknown.append(item)
    return {
        "provider_usage_known": provider,
        "confirmed_zero_no_model_attempt": zero,
        "unknown_usage": unknown,
        "counts": {"provider_known": len(provider), "confirmed_zero": len(zero), "unknown": len(unknown)},
        "network_calls": 0,
        "paid_calls": False,
        "note": "离线确定性执行没有 provider 调用：慢路径 model_attempts>0 但 input_tokens=null（未知），"
                "快路径 attempts=0 才记 0；null 从不按 0 参与统计。",
    }


async def run_experiment(cases: Sequence[ExpandedCase], out_dir: Path, *,
                         dataset_path: Path = DEFAULT_CASES,
                         bootstrap_iterations: int = BOOTSTRAP_ITERATIONS,
                         seed: int = SYNTHETIC_SEED) -> dict[str, Any]:
    """Execute the 24-case A4-expanded experiment offline and return evidence."""
    if bootstrap_iterations <= 0:
        raise ValueError("bootstrap_iterations must be positive")
    _TOOL_NAMES_CACHE.clear()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if len(cases) != EXPECTED_CASE_COUNT:
        raise ValueError(f"expected {EXPECTED_CASE_COUNT} cases, got {len(cases)}")
    all10_names = catalog_tool_names("all10")
    for case in cases:
        missing = set(case.capability_requirement) - all10_names
        if missing:
            raise ValueError(f"{case.case_id}: capability tools missing from all10: {sorted(missing)}")

    records: list[dict[str, Any]] = []
    schemas_by_catalog: dict[str, dict[str, Any]] = {}
    ledgers: dict[str, str] = {}
    for catalog in ("base3", "all10"):
        catalog_records, schemas, ledger_path = await _run_catalog(cases, catalog, out_dir)
        records.extend(catalog_records)
        schemas_by_catalog[catalog] = schemas
        ledgers[catalog] = ledger_path

    ablation_case = next((case for case in cases if case.ablation_exclude_tool), None)
    controlled_ablation = await _run_ablation(ablation_case, out_dir) if ablation_case is not None else {}

    dataset_bytes = Path(dataset_path).read_bytes() if Path(dataset_path).is_file() else b""
    b_c = _b_c_metrics(records)
    summary: dict[str, Any] = {
        "suite": "a4_expanded",
        "title": "A4-expanded 24 条三层公平补充实验（内部离线自测）",
        "status": "offline_deterministic_component",
        "evidence_class": "offline_deterministic_component_not_official",
        "internal_only": True,
        "official_scoring": False,
        "official_thresholds": {"T0": None, "T": None, "T2": None,
                                "note": "官方未公布；本实验只做内部机制验证，不宣称达标。"},
        "network_calls": 0,
        "paid_calls": False,
        "mode": "dev",
        "planner": "deterministic_scripted_plus_local_grammar",
        "model": "a4-expanded-deterministic-fixture",
        "settings": {"mode": "dev", "catalogs": ["base3", "all10"]},
        "declared_baseline_sha": DECLARED_BASELINE_SHA,
        "run_sha": None,
        "run_sha_note": "本轮未调用 git、未提交/推送；只声明任务书冻结基线 SHA，不伪造运行时提交 SHA。",
        "budget_ledger": None,
        "budget_note": "零费用 dev/offline：未配置预算账本、无付费调用、无网络请求。",
        "dataset": {
            "path": str(dataset_path),
            "sha256": hashlib.sha256(dataset_bytes).hexdigest(),
            "cases": len(cases),
            "strata": {stratum: sum(1 for case in cases if case.stratum == stratum) for stratum in STRATA},
        },
        "capability": _capability_metrics(records),
        "usage": _usage_metrics(records),
        "schemas": {
            "base3": schemas_by_catalog.get("base3"),
            "all10": schemas_by_catalog.get("all10"),
            "schema_chars_delta": (
                schemas_by_catalog["all10"]["schema_chars"] - schemas_by_catalog["base3"]["schema_chars"]
                if "base3" in schemas_by_catalog and "all10" in schemas_by_catalog else None),
            "note": "工具 schema 字符数是确定性诊断，不是 provider usage；不用于冒充 token 增幅。",
        },
        "task_success": b_c,
        "statistics": {
            "A_paired": _a_metrics(records),
            "B_C_wilson": b_c,
            "synthetic_reference": synthetic_statistics_reference(),
            "synthetic_used_for": "statistics_function_validation_only",
        },
        "safety": _safety_metrics(records),
        "controlled_ablation": controlled_ablation,
        "residual_limits": list(RESIDUAL_LIMITS),
        "ledgers": ledgers,
        "cases": records,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    summary["case_count"] = len(records)
    _write_evidence(summary, out_dir)
    return summary


def _write_evidence(summary: dict[str, Any], out_dir: Path) -> None:
    cases_path = out_dir / "a4-expanded-cases.jsonl"
    run_path = out_dir / "a4-expanded-run.json"
    for record in summary["cases"]:
        record["evidence_path"] = str(cases_path)
    with cases_path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in summary["cases"]:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    summary["evidence_files"] = {"cases": str(cases_path), "run": str(run_path)}
    run_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _cli_view(summary: dict[str, Any]) -> dict[str, Any]:
    view = {key: value for key, value in summary.items() if key not in {"cases", "evidence_files"}}
    view["evidence_files"] = summary.get("evidence_files")
    view["per_case"] = [
        {
            "case_id": record["case_id"],
            "stratum": record["stratum"],
            "catalog": record["catalog"],
            "capability": record["capability"],
            "n_evaluable": record["n_evaluable"],
            "task_ok": record["task_ok"],
            "tool_selection_ok": record["tool_selection_ok"],
            "usage_classification": (record["usage"] or {}).get("classification"),
        }
        for record in summary["cases"]
    ]
    return view


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        description="A4-expanded 24-case offline internal experiment (zero network/paid calls).",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--cases-file", type=Path, default=DEFAULT_CASES,
                     help="new A4-expanded dataset (default: evaluation_adapter/a4_expanded_cases.jsonl)")
    cli.add_argument("--out-dir", type=Path, default=None,
                     help="evidence directory (cases JSONL, run JSON and runtime ledgers); required unless --dry-run")
    cli.add_argument("--bootstrap-iterations", type=int, default=BOOTSTRAP_ITERATIONS)
    cli.add_argument("--seed", type=int, default=SYNTHETIC_SEED)
    cli.add_argument("--dry-run", action="store_true",
                     help="validate the dataset and print the case matrix without executing the runtime")
    return cli


def main(argv: list[str] | None = None) -> int:
    parser_instance = parser()
    args = parser_instance.parse_args(argv)
    try:
        cases = load_cases(args.cases_file)
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    if args.dry_run:
        print(json.dumps({
            "ok": True,
            "dry_run": True,
            "network_calls": 0,
            "paid_calls": False,
            "dataset": str(args.cases_file),
            "cases": [{"case_id": case.case_id, "stratum": case.stratum,
                       "query_pattern_id": case.query_pattern_id,
                       "capability_requirement": list(case.capability_requirement),
                       "turns": [turn.query for turn in case.turns]}
                      for case in cases],
        }, ensure_ascii=False, indent=2))
        return 0
    if args.out_dir is None:
        parser_instance.error("--out-dir is required unless --dry-run is used")
    out_dir = Path(args.out_dir)
    try:
        summary = asyncio.run(run_experiment(
            cases, out_dir, dataset_path=args.cases_file,
            bootstrap_iterations=args.bootstrap_iterations, seed=args.seed))
    except (ValueError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(_cli_view(summary), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
