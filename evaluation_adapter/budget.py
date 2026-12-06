"""Evaluation-side budget protection for the authorised S5 real-model runs.

The S5 authorisation is an internal slice (DSH 16 CNY of the original 20 CNY
pool; ZCode 4 CNY; Codex 0), not a provider hard limit. The provider account
balance is checked separately and can be lower than the internal slice, so the
guard must never rely on the internal number alone:

- every real model request is **reserved before the HTTP call** against a hard
  CNY cap and a hard request-count cap;
- a settled provider ``usage`` replaces the reservation with the real cost;
- a request with missing usage keeps its conservative reservation and is counted
  as ``unknown_usage`` (missing usage is never a zero fee);
- state is persisted in a JSON budget ledger so several suite processes share
  one cap and cannot silently exceed the project slice;
- cache-hit/miss token fields are recorded separately; the cost estimate uses
  the full input list price (conservative, never cheaper than the invoice).

Prices (official DeepSeek pricing, verified 2026-12-06): deepseek-flash peak
input cache-miss $0.30 / 1M tokens, peak output $1.20 / 1M tokens, converted at a
conservative 7.4 CNY/USD. Off-peak and cache-hit prices are lower, so using the
peak list price is an upper bound.
"""

from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

USD_CNY = 7.4
PEAK_INPUT_CNY_PER_M = 0.30 * USD_CNY   # 2.22 CNY / 1M input tokens
PEAK_OUTPUT_CNY_PER_M = 1.20 * USD_CNY  # 8.88 CNY / 1M output tokens
CACHE_HIT_INPUT_CNY_PER_M = 0.006 * USD_CNY
PRICING_SOURCE = "https://api-docs.deepseek.com/quick_start/pricing (verified 2026-12-06)"
DEEPSEEK_MODEL_PRICE_NOTE = "deepseek-flash peak list prices; off-peak/cache-hit are cheaper, never higher"

#: The model's max_tokens request value; used as the worst-case output reservation.
MAX_OUTPUT_TOKENS = 750
#: Minimum input reservation for an empty/short payload.
MIN_INPUT_TOKENS = 64
#: Runtime can replan once after catalog expansion (see drivemind/core/runtime.py).
MAX_ATTEMPTS_PER_CASE = 2
#: Conservative token upper bound for one full all10 planning payload; used only
#: by the offline dry-run estimate, never as a per-request reservation.
STATIC_INPUT_TOKEN_UPPER = 12_000
DEFAULT_MAX_REQUESTS = 400


class BudgetExceeded(Exception):
    """Raised before a real request would exceed the evaluation budget/limits."""

    def __init__(self, reason: str, snapshot: dict[str, Any]):
        super().__init__(reason)
        self.reason = reason
        self.snapshot = snapshot


@dataclass(frozen=True)
class Reservation:
    input_tokens: int
    output_tokens: int
    estimated_cny: float
    messages_chars: int
    suite: str


def messages_chars(messages: list[dict]) -> int:
    return len(json.dumps(messages, ensure_ascii=False, separators=(",", ":")))


def tokens_from_chars(chars: int) -> int:
    """Conservative token reservation: 1.2 tokens per serialised character.

    Chinese-heavy prompts are close to one token per character while ASCII JSON
    is cheaper; using 1.2x characters is deliberately pessimistic (an upper
    bound for the mixed payloads used here), so a settlement cannot silently
    overshoot the reservation. It is not a tokenizer measurement.
    """
    return max(MIN_INPUT_TOKENS, math.ceil(chars * 1.2))


def call_cost_cny(input_tokens: int, output_tokens: int = MAX_OUTPUT_TOKENS) -> float:
    return round(input_tokens / 1_000_000 * PEAK_INPUT_CNY_PER_M
                 + output_tokens / 1_000_000 * PEAK_OUTPUT_CNY_PER_M, 8)


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class SuiteBudget:
    requests: int = 0
    calls: int = 0
    reserved_cny: float = 0.0
    spent_cny: float = 0.0
    unknown_usage_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0
    budget_tripped: bool = False
    trip_reason: str | None = None


class EvaluationBudget:
    """Persistent hard cap + request guard shared across suite processes."""

    def __init__(self, ledger_path: Path, cap_cny: float, *,
                 max_requests: int = DEFAULT_MAX_REQUESTS, persist: bool = True):
        if not (isinstance(cap_cny, (int, float)) and cap_cny > 0):
            raise ValueError("The evaluation budget cap must be a positive number of CNY.")
        if not (isinstance(max_requests, int) and max_requests > 0):
            raise ValueError("The evaluation request limit must be a positive integer.")
        self.ledger_path = Path(ledger_path)
        self.max_requests = max_requests
        self.persist = persist
        self.cap_cny = float(cap_cny)
        self.spent_cny = 0.0
        self.reserved_cny = 0.0
        self.requests = 0
        self.calls = 0
        self.unknown_usage_calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.cache_hit_tokens = 0
        self.cache_miss_tokens = 0
        self.suites: dict[str, SuiteBudget] = {}
        self.created_at = _now()
        self.updated_at = self.created_at
        if self.ledger_path.is_file():
            self._load()
        elif self.persist:
            self._save()

    # ------------------------------------------------------------- persistence

    def _load(self) -> None:
        try:
            data = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Cannot read the evaluation budget ledger: {exc}") from None
        if not isinstance(data, dict) or not isinstance(data.get("cap_cny"), (int, float)):
            raise ValueError("The evaluation budget ledger has an invalid format.")
        if abs(float(data["cap_cny"]) - self.cap_cny) > 1e-9:
            raise ValueError(
                "The evaluation budget ledger cap differs from --budget-cny "
                f"({data['cap_cny']} vs {self.cap_cny}); refusing to mix budgets.")
        self.spent_cny = float(data.get("spent_cny", 0.0) or 0.0)
        self.reserved_cny = float(data.get("reserved_cny", 0.0) or 0.0)
        self.requests = int(data.get("requests", 0) or 0)
        self.calls = int(data.get("calls", 0) or 0)
        self.unknown_usage_calls = int(data.get("unknown_usage_calls", 0) or 0)
        self.input_tokens = int(data.get("input_tokens", 0) or 0)
        self.output_tokens = int(data.get("output_tokens", 0) or 0)
        self.cache_hit_tokens = int(data.get("cache_hit_tokens", 0) or 0)
        self.cache_miss_tokens = int(data.get("cache_miss_tokens", 0) or 0)
        self.created_at = str(data.get("created_at") or self.created_at)
        suites = data.get("suites")
        if isinstance(suites, dict):
            for key, row in suites.items():
                if not isinstance(row, dict):
                    continue
                self.suites[str(key)] = SuiteBudget(
                    requests=int(row.get("requests", 0) or 0),
                    calls=int(row.get("calls", 0) or 0),
                    reserved_cny=float(row.get("reserved_cny", 0.0) or 0.0),
                    spent_cny=float(row.get("spent_cny", 0.0) or 0.0),
                    unknown_usage_calls=int(row.get("unknown_usage_calls", 0) or 0),
                    input_tokens=int(row.get("input_tokens", 0) or 0),
                    output_tokens=int(row.get("output_tokens", 0) or 0),
                    cache_hit_tokens=int(row.get("cache_hit_tokens", 0) or 0),
                    cache_miss_tokens=int(row.get("cache_miss_tokens", 0) or 0),
                    budget_tripped=bool(row.get("budget_tripped", False)),
                    trip_reason=row.get("trip_reason"),
                )

    def _suite(self, suite: str) -> SuiteBudget:
        return self.suites.setdefault(suite, SuiteBudget())

    def _save(self) -> None:
        self.updated_at = _now()
        payload = self.snapshot()
        payload["pricing"] = {
            "source": PRICING_SOURCE,
            "usd_cny": USD_CNY,
            "peak_input_cny_per_m": round(PEAK_INPUT_CNY_PER_M, 4),
            "peak_output_cny_per_m": round(PEAK_OUTPUT_CNY_PER_M, 4),
            "cache_hit_input_cny_per_m": round(CACHE_HIT_INPUT_CNY_PER_M, 4),
            "note": DEEPSEEK_MODEL_PRICE_NOTE + "; cost uses full list price, cache hits never reduce the guard",
        }
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.ledger_path.with_suffix(self.ledger_path.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, self.ledger_path)

    def snapshot(self) -> dict[str, Any]:
        remaining = round(self.cap_cny - self.spent_cny - self.reserved_cny, 8)
        return {
            "cap_cny": round(self.cap_cny, 6),
            "spent_cny": round(self.spent_cny, 8),
            "reserved_cny": round(self.reserved_cny, 8),
            "remaining_cny": remaining,
            "requests": self.requests,
            "max_requests": self.max_requests,
            "calls": self.calls,
            "unknown_usage_calls": self.unknown_usage_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_hit_tokens": self.cache_hit_tokens,
            "cache_miss_tokens": self.cache_miss_tokens,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "suites": {
                name: {
                    "requests": item.requests,
                    "calls": item.calls,
                    "reserved_cny": round(item.reserved_cny, 8),
                    "spent_cny": round(item.spent_cny, 8),
                    "unknown_usage_calls": item.unknown_usage_calls,
                    "input_tokens": item.input_tokens,
                    "output_tokens": item.output_tokens,
                    "cache_hit_tokens": item.cache_hit_tokens,
                    "cache_miss_tokens": item.cache_miss_tokens,
                    "budget_tripped": item.budget_tripped,
                    "trip_reason": item.trip_reason,
                }
                for name, item in self.suites.items()
            },
        }

    def can_reserve(self, estimated_cny: float) -> tuple[bool, str | None]:
        if self.requests + 1 > self.max_requests:
            return False, "request_limit_reached"
        if self.spent_cny + self.reserved_cny + estimated_cny > self.cap_cny + 1e-9:
            return False, "budget_cap_reached"
        return True, None

    def _trip(self, suite: str, reason: str) -> None:
        item = self._suite(suite)
        item.budget_tripped = True
        item.trip_reason = reason
        if self.persist:
            self._save()

    # ------------------------------------------------------------- guard API

    def reserve(self, messages: list[dict], *, suite: str) -> Reservation:
        chars = messages_chars(messages)
        input_tokens = tokens_from_chars(chars)
        estimated = call_cost_cny(input_tokens, MAX_OUTPUT_TOKENS)
        allowed, reason = self.can_reserve(estimated)
        if not allowed:
            assert reason is not None
            self._trip(suite, reason)
            raise BudgetExceeded(reason, self.snapshot())
        reservation = Reservation(input_tokens, MAX_OUTPUT_TOKENS, estimated, chars, suite)
        item = self._suite(suite)
        item.requests += 1
        item.reserved_cny += estimated
        self.requests += 1
        self.reserved_cny += estimated
        if self.persist:
            self._save()
        return reservation

    def settle(self, reservation: Reservation, usage: dict | None) -> None:
        item = self._suite(reservation.suite)
        item.reserved_cny = max(0.0, item.reserved_cny - reservation.estimated_cny)
        self.reserved_cny = max(0.0, self.reserved_cny - reservation.estimated_cny)
        item.calls += 1
        self.calls += 1
        prompt = completion = None
        if isinstance(usage, dict):
            prompt = usage.get("prompt_tokens")
            completion = usage.get("completion_tokens")
            for name, attr in (("prompt_cache_hit_tokens", "cache_hit_tokens"),
                               ("prompt_cache_miss_tokens", "cache_miss_tokens")):
                value = usage.get(name)
                if type(value) is int and value >= 0:
                    setattr(item, attr, getattr(item, attr) + value)
                    setattr(self, attr, getattr(self, attr) + value)
        if type(prompt) is int and type(completion) is int and prompt >= 0 and completion >= 0:
            cost = call_cost_cny(prompt, completion)
            item.input_tokens += prompt
            item.output_tokens += completion
            self.input_tokens += prompt
            self.output_tokens += completion
        else:
            # Missing usage is unknown, never zero: keep the conservative
            # reservation as the charged amount and flag it.
            cost = reservation.estimated_cny
            item.unknown_usage_calls += 1
            self.unknown_usage_calls += 1
            self.reserved_cny = round(self.reserved_cny + 0.0, 8)
        item.spent_cny = round(item.spent_cny + cost, 8)
        self.spent_cny = round(self.spent_cny + cost, 8)
        if self.persist:
            self._save()


class _PlannerLike(Protocol):
    provider: str
    model: str

    async def plan(self, messages: list[dict], attempt: Any): ...


class BudgetGuardedPlanner:
    """Wrap a real planner so every outbound attempt is reserved and settled."""

    def __init__(self, planner: _PlannerLike, budget: EvaluationBudget, *, suite: str):
        self._planner = planner
        self._budget = budget
        self.provider = getattr(planner, "provider", "deepseek")
        self.model = getattr(planner, "model", "")
        self.suite = suite
        self.calls = 0

    async def plan(self, messages: list[dict], attempt: Any):
        reservation = self._budget.reserve(messages, suite=self.suite)
        self.calls += 1
        try:
            return await self._planner.plan(messages, attempt)
        finally:
            self._budget.settle(reservation, getattr(attempt, "usage", None))


def estimate_suite_budget(case_count: int, *, attempts_per_case: int = MAX_ATTEMPTS_PER_CASE,
                          input_token_upper: int = STATIC_INPUT_TOKEN_UPPER,
                          output_tokens: int = MAX_OUTPUT_TOKENS) -> dict[str, Any]:
    """Offline worst-case estimate for one suite (no network, no usage claims)."""
    calls_upper = case_count * attempts_per_case
    per_call = call_cost_cny(input_token_upper, output_tokens)
    return {
        "cases": case_count,
        "attempts_per_case_upper": attempts_per_case,
        "calls_upper": calls_upper,
        "input_tokens_per_call_upper": input_token_upper,
        "output_tokens_per_call_upper": output_tokens,
        "cost_per_call_upper_cny": per_call,
        "cost_upper_cny": round(per_call * calls_upper, 4),
        "pricing_source": PRICING_SOURCE,
        "note": (
            "offline worst-case estimate: full list-price peak input/output, one replan per case; "
            "not measured usage and not an invoice. Real per-request reservation uses the actual "
            "serialised messages length."
        ),
    }


def check_account_balance(settings, *, timeout_s: float = 30.0) -> dict[str, Any]:
    """Read-only provider balance check (no model tokens billed).

    Returns sanitised balance info; never returns the API key.
    """
    import httpx

    key = settings.deepseek_key.get_secret_value()
    if not key:
        return {"ok": False, "error": "deepseek_key_not_configured"}
    try:
        response = httpx.get("https://api.deepseek.com/user/balance",
                             headers={"Authorization": f"Bearer {key}"}, timeout=timeout_s)
        data = response.json()
    except Exception as exc:  # network/protocol errors are reported, not hidden
        return {"ok": False, "error": f"{type(exc).__name__}"}
    if response.status_code != 200 or not isinstance(data, dict):
        return {"ok": False, "http_status": response.status_code}
    infos = data.get("balance_infos")
    sanitized = []
    if isinstance(infos, list):
        for row in infos:
            if isinstance(row, dict):
                sanitized.append({
                    "currency": row.get("currency"),
                    "total_balance": row.get("total_balance"),
                    "granted_balance": row.get("granted_balance"),
                    "topped_up_balance": row.get("topped_up_balance"),
                })
    return {
        "ok": True,
        "checked_at": _now(),
        "is_available": data.get("is_available"),
        "balances": sanitized,
        "source": "https://api.deepseek.com/user/balance",
        "note": "read-only balance check; no model tokens billed",
    }
