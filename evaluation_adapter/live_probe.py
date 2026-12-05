"""Authorised minimal live-service probe for the S4 real-service specialisation.

This script is **not** part of the automatic test suite and it does not run from
CI. It makes real provider requests only when the operator explicitly passes
``--allow-paid-calls`` and the runtime is configured for live mode with
credentials in the local ``.env``.

Budget rules (project-wide decision D-007):
- one shared 20 CNY pool covers all S4 minimum probes; DSH uses only a small
  slice and must not exhaust it;
- a second 20 CNY pool is reserved for batch evaluation after the specialisation
  merges, and is NOT used by this script;
- the script refuses to run when its conservative worst-case estimate exceeds
  ``--budget-cny`` (default 1.0 CNY for the DSH probe slice), and it never
  retries, tops up, buys packages or adjusts models automatically.

Evidence written here contains model IDs, request counts, provider usage values,
transcript text and audio sizes only. It never contains API keys, authorization
headers or the local ``.env`` contents.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Mode, Plan, TurnRequest
from drivemind.core.state import Session
from drivemind.services.speech import (
    COSYVOICE_CNY_PER_CHARACTER,
    PARAFORMER_CNY_PER_SECOND,
    create_speech,
    parse_wav_pcm,
)

#: Conservative budgets based on the official list prices verified 2026-12-05
#: (CN Beijing). Peak DeepSeek USD prices are converted at a conservative rate.
USD_CNY = 7.4
DEEPSEEK_INPUT_CNY_PER_M = 0.3 * USD_CNY
DEEPSEEK_OUTPUT_CNY_PER_M = 1.2 * USD_CNY
AMAP_CNY_PER_CALL = 0.0  # within the documented free quota; no paid AMap plan used

#: Probe request caps (one request per class where possible).
PROBE_TTS_TEXT = "你好，请帮我打开空调。"
PROBE_QUERY = "查一下上海天气"
MAX_INPUT_TOKENS_ESTIMATE = 20_000
MAX_OUTPUT_TOKENS_ESTIMATE = 750
MAX_TTS_CHARS_ESTIMATE = 300
MAX_ASR_SECONDS_ESTIMATE = 60
MAX_AMAP_CALLS_ESTIMATE = 12

#: CN Beijing Paraformer free quota documented on the official pricing page.
PARAFORMER_FREE_QUOTA_SECONDS_PER_MONTH = 36_000
PARAFORMER_REGION = "cn-beijing"
ACTUAL_BILL_STATUS = "pending_console_verification"


def budget_estimate() -> dict[str, Any]:
    """Conservative worst-case cost of this probe before any real call."""
    deepseek = (MAX_INPUT_TOKENS_ESTIMATE / 1_000_000) * DEEPSEEK_INPUT_CNY_PER_M
    deepseek += (MAX_OUTPUT_TOKENS_ESTIMATE / 1_000_000) * DEEPSEEK_OUTPUT_CNY_PER_M
    tts = MAX_TTS_CHARS_ESTIMATE * COSYVOICE_CNY_PER_CHARACTER
    asr = MAX_ASR_SECONDS_ESTIMATE * PARAFORMER_CNY_PER_SECOND
    amap = MAX_AMAP_CALLS_ESTIMATE * AMAP_CNY_PER_CALL
    total = deepseek + tts + asr + amap
    return {
        "deepseek_cny": round(deepseek, 4),
        "cosyvoice_cny": round(tts, 4),
        "paraformer_cny": round(asr, 4),
        "amap_cny": round(amap, 4),
        "total_cny": round(total, 4),
        "assumptions": {
            "deepseek_peak_input_cny_per_m": round(DEEPSEEK_INPUT_CNY_PER_M, 3),
            "deepseek_peak_output_cny_per_m": round(DEEPSEEK_OUTPUT_CNY_PER_M, 3),
            "cosyvoice_cny_per_character": COSYVOICE_CNY_PER_CHARACTER,
            "paraformer_cny_per_second": PARAFORMER_CNY_PER_SECOND,
            "amap_free_quota_assumed": True,
        },
    }


def preflight(settings: Settings, *, allow_paid_calls: bool, budget_cny: float) -> dict[str, Any]:
    """Validate credentials, mode and budget before any network request."""
    if not allow_paid_calls:
        raise RuntimeError("real calls require the explicit --allow-paid-calls flag")
    if settings.mode != Mode.LIVE:
        raise RuntimeError(f"live probe requires mode=live (configured: {settings.mode.value})")
    if not settings.deepseek_key.get_secret_value():
        raise RuntimeError("DEEPSEEK_API_KEY is not configured")
    if not settings.deepseek_model:
        raise RuntimeError("DEEPSEEK_MODEL is not configured")
    if not settings.amap_web_key.get_secret_value():
        raise RuntimeError("AMAP_WEB_KEY is not configured")
    if not settings.dashscope_key.get_secret_value():
        raise RuntimeError("DASHSCOPE_API_KEY is not configured")
    if not settings.asr_model or not settings.tts_model:
        raise RuntimeError("DASHSCOPE_ASR_MODEL / DASHSCOPE_TTS_MODEL are not configured")
    estimate = budget_estimate()
    if estimate["total_cny"] > budget_cny:
        raise RuntimeError(
            f"worst-case estimate {estimate['total_cny']} CNY exceeds the authorised "
            f"probe budget {budget_cny} CNY")
    return {
        "configured": {
            "mode": settings.mode.value,
            "catalog": settings.catalog,
            "deepseek_model": settings.deepseek_model,
            "asr_model": settings.asr_model,
            "tts_model": settings.tts_model,
            "tts_voice": settings.tts_voice or "(provider default)",
            "amap_web_key": "configured",
            "dashscope_key": "configured",
            "deepseek_key": "configured",
        },
        "estimate": estimate,
        "budget_cny": budget_cny,
        "shared_pool_note": "project-wide 20 CNY S4 probe pool; this probe uses only a small slice",
    }


class RequestCounter:
    """Count AMap HTTP requests without recording URLs containing credentials."""

    def __init__(self):
        self.count = 0
        self.paths: list[str] = []
        self._original = httpx.AsyncClient

    def install(self, monkeypatch_module=httpx) -> None:
        counter = self
        original = self._original

        class CountingClient(original):  # type: ignore[misc,valid-type]
            async def get(self, *args, **kwargs):
                counter.count += 1
                url = args[0] if args else kwargs.get("url", "")
                path = str(url).split("?")[0]
                if "amap" in path or path.startswith("/v3/") or path.startswith("/v4/"):
                    counter.paths.append(path.rsplit("/", 1)[-1])
                return await super().get(*args, **kwargs)

        monkeypatch_module.AsyncClient = CountingClient

    def restore(self, monkeypatch_module=httpx) -> None:
        monkeypatch_module.AsyncClient = self._original


def _sanitize_error(exc: BaseException) -> dict[str, str]:
    name = type(exc).__name__
    message = str(exc)
    # Adapters already keep secrets out of messages; truncate defensively.
    return {"type": name, "message": message[:200]}


async def _probe_amap_tool(runtime, tool: str, arguments: dict, *, title: str) -> dict[str, Any]:
    started = time.perf_counter()
    plan = Plan.model_validate({"steps": [{"id": "s1", "tool": tool, "arguments": arguments}]})
    outcomes = await runtime.executor.execute(plan, Session(), uuid4(), "driver", None)
    outcome = outcomes[0]
    result = outcome.result
    record: dict[str, Any] = {
        "step": title,
        "tool": tool,
        "status": outcome.status,
        "code": outcome.code,
        "source": result.source if result is not None else None,
        "degraded": result.degraded if result is not None else None,
        "detail": result.detail if result is not None else None,
        "latency_ms": round((time.perf_counter() - started) * 1000, 3),
    }
    if result is not None:
        record["text"] = result.text[:300]
        if result.data is not None:
            record["item_count"] = len(result.data.items)
            record["item_kinds"] = sorted({item.kind for item in result.data.items})
            record["attribute_keys"] = sorted({key for item in result.data.items
                                               for key in item.attributes})
        if tool == "navigation_route" and result.data is not None and result.data.items:
            route = result.data.items[0]
            record["route"] = {"distance_m": getattr(route, "distance_m", None),
                               "duration_s": getattr(route, "duration_s", None),
                               "points": len(getattr(getattr(route, "geometry", None), "points", ()))}
    return record


async def _probe_amap_route(settings: Settings, *, timeout_s: float) -> dict[str, Any]:
    """Verify the real driving-route protocol through the shared AMap adapter.

    The product tool additionally wraps the call chain in a shorter graceful
    fallback budget; on a high-latency link that budget can expire and return
    labelled mock data. The adapter-level call below verifies the provider
    protocol itself (origin is the documented simulated city centre fixture and
    is never presented as live positioning).
    """
    from drivemind.services.amap import Amap
    from drivemind.services.fixtures import city_location

    amap = Amap(settings)
    started = time.perf_counter()
    record: dict[str, Any] = {"step": "amap_driving_route_adapter"}
    try:
        async with asyncio.timeout(max(5.0, timeout_s * 0.9)):
            destination = (await amap.text_search("外滩", city="上海", limit=1))[0]
            origin = city_location("上海")
            drive = await amap.driving(origin, destination.location)
    except Exception as exc:
        return {**record, "status": "failed", "source": None,
                "latency_ms": round((time.perf_counter() - started) * 1000, 3),
                **_sanitize_error(exc)}
    return {
        **record,
        "status": "succeeded",
        "source": "real",
        "degraded": False,
        "detail": None,
        "latency_ms": round((time.perf_counter() - started) * 1000, 3),
        "destination_label": destination.name,
        "origin_note": "simulated city-centre fixture origin, not a live position",
        "route": {
            "crs": drive.points[0].crs,
            "distance_m": drive.distance_m,
            "duration_s": drive.duration_s,
            "points": len(drive.points),
        },
    }


async def _probe_deepseek_turn(runtime, settings: Settings) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        result = await runtime.turn(TurnRequest(query=PROBE_QUERY))
    except Exception as exc:  # report honestly, never fabricate success
        return {"step": "deepseek_planner_turn", "ok": False, **_sanitize_error(exc)}
    ledger_path = settings.ledger_path
    attempts: list[dict] = []
    if ledger_path.is_file():
        lines = ledger_path.read_text(encoding="utf-8").splitlines()
        for line in reversed(lines):
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("turn_id") == str(result.turn_id):
                attempts = row.get("model_attempts") or []
                break
    usage: dict[str, Any] = {}
    request_count = 0
    models: set[str] = set()
    for attempt in attempts:
        if not isinstance(attempt, dict):
            continue
        if attempt.get("outbound"):
            request_count += 1
        models.add(str(attempt.get("model")))
        reported = attempt.get("usage")
        if isinstance(reported, dict):
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                if isinstance(reported.get(key), int):
                    usage[key] = usage.get(key, 0) + reported[key]
    return {
        "step": "deepseek_planner_turn",
        "ok": result.error is None and bool(result.actual_calls),
        "query": PROBE_QUERY,
        "path": result.path,
        "status": result.status,
        "error": result.error,
        "tools": [call.tool for call in result.actual_calls],
        "latency_ms": round((time.perf_counter() - started) * 1000, 3),
        "outbound_requests": request_count,
        "model_attempts": len(attempts),
        "models": sorted(model for model in models if model),
        "usage": usage,
        "messages_evidence": any(isinstance(attempt.get("messages"), list) and attempt["messages"]
                                 for attempt in attempts if isinstance(attempt, dict)),
        "reply": result.reply[:300],
    }


async def _probe_speech(settings: Settings) -> dict[str, Any]:
    speech = create_speech(settings)
    if speech is None:
        return {"step": "bailian_speech", "ok": False, "error": "speech_not_configured"}
    record: dict[str, Any] = {"step": "bailian_speech"}
    tts_started = time.perf_counter()
    try:
        audio, media_type = await speech.synthesize(PROBE_TTS_TEXT)
        tts_usage = speech.last_tts_usage or {}
        try:
            frames, rate = parse_wav_pcm(audio)
            wav_valid = {"valid": True, "rate": rate, "pcm_bytes": len(frames)}
        except Exception as exc:  # evidence only; provider audio may be mp3 if configured
            wav_valid = {"valid": False, **_sanitize_error(exc)}
        characters = tts_usage.get("characters")
        if isinstance(characters, int) and characters >= 0:
            tts_basis = "provider_characters"
            tts_usage_missing = False
        else:
            characters = len(PROBE_TTS_TEXT)
            tts_basis = "request_text_characters_fallback"
            tts_usage_missing = True
        record["tts"] = {
            "ok": True,
            "text": PROBE_TTS_TEXT,
            "request_count": 1,
            "audio_bytes": len(audio),
            "media_type": media_type,
            "usage": tts_usage,
            "characters": characters,
            "usage_missing": tts_usage_missing,
            "estimate_basis": tts_basis,
            "wav": wav_valid,
            "latency_ms": round((time.perf_counter() - tts_started) * 1000, 3),
            "estimated_cny": round(characters * COSYVOICE_CNY_PER_CHARACTER, 6),
            "actual_bill_status": ACTUAL_BILL_STATUS,
        }
    except Exception as exc:
        record["tts"] = {"ok": False, "request_count": 1, **_sanitize_error(exc),
                         "latency_ms": round((time.perf_counter() - tts_started) * 1000, 3)}
        record["ok"] = False
        return record
    asr_started = time.perf_counter()
    try:
        transcript = await speech.transcribe(audio, media_type)
        asr_usage = speech.last_asr_usage or {}
        billable = asr_usage.get("billable_duration_s")
        audio_seconds = asr_usage.get("audio_seconds_sent")
        # Missing provider billing usage must stay unknown; never equate it to
        # zero cost. An explicit audio-duration estimate is recorded separately.
        if isinstance(billable, int):
            estimate_seconds = billable
            estimate_basis = "provider_billable_duration_s"
            usage_missing = False
        elif isinstance(audio_seconds, (int, float)) and audio_seconds >= 0:
            estimate_seconds = float(audio_seconds)
            estimate_basis = "audio_seconds_sent (provider billing duration unknown)"
            usage_missing = True
        else:
            estimate_seconds = None
            estimate_basis = None
            usage_missing = True
        estimated = (round(estimate_seconds * PARAFORMER_CNY_PER_SECOND, 6)
                     if estimate_seconds is not None else None)
        record["asr"] = {
            "ok": bool(transcript),
            "request_count": 1,
            "transcript": transcript,
            "usage": asr_usage,
            "billable_duration_s": billable if isinstance(billable, int) else None,
            "audio_seconds_sent": audio_seconds if isinstance(audio_seconds, (int, float)) else None,
            "usage_missing": usage_missing,
            "estimate_seconds": estimate_seconds,
            "estimate_basis": estimate_basis,
            "estimated_cny": estimated,
            "free_quota_assumption": {
                "model": "paraformer-realtime-v2",
                "region": PARAFORMER_REGION,
                "free_seconds_per_month": PARAFORMER_FREE_QUOTA_SECONDS_PER_MONTH,
                "note": "free quota is assumed, not verified; the provider console remains authoritative",
            },
            "latency_ms": round((time.perf_counter() - asr_started) * 1000, 3),
            "actual_bill_status": ACTUAL_BILL_STATUS,
        }
    except Exception as exc:
        record["asr"] = {"ok": False, "request_count": 1, **_sanitize_error(exc),
                         "latency_ms": round((time.perf_counter() - asr_started) * 1000, 3)}
    record["ok"] = bool(record.get("tts", {}).get("ok") and record.get("asr", {}).get("ok"))
    return record


def _deepseek_cost(usage: dict[str, Any]) -> tuple[float | None, str | None]:
    """Return (estimated CNY, basis); missing provider usage stays unknown (None)."""
    if not usage:
        return None, "provider_usage_missing"
    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    if not isinstance(prompt, int) or not isinstance(completion, int):
        return None, "provider_usage_incomplete"
    cost = (prompt / 1_000_000 * DEEPSEEK_INPUT_CNY_PER_M
            + completion / 1_000_000 * DEEPSEEK_OUTPUT_CNY_PER_M)
    return round(cost, 6), "provider_tokens_x_official_list_price"



async def run_probe(settings: Settings, *, out: Path, budget_cny: float,
                    allow_paid_calls: bool, timeout_s: float = 60.0) -> dict[str, Any]:
    """Run the minimal live probe and return sanitised evidence."""
    preflight_info = preflight(settings, allow_paid_calls=allow_paid_calls, budget_cny=budget_cny)
    evidence: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "internal_only": True,
        "authorised_budget": preflight_info,
        "environment": {
            "ssl_cert_file_configured": bool(os.environ.get("SSL_CERT_FILE")),
            "probe_timeout_s": timeout_s,
            "note": (
                "This Windows host uses a TLS-intercepting local proxy for foreign endpoints "
                "(e.g. api.deepseek.com). Live runs need an exported system CA bundle via "
                "SSL_CERT_FILE / equivalent trusted-CA configuration; TLS verification is never "
                "disabled and proxy environment variables are never bypassed. S4 coordination: "
                "the core provides a configurable live execution cap (default 60 s), dev stays "
                "8 s and contest is configured independently; DSH internal AMap/weather budgets "
                "now scale at 0.8x the configured deadline with no fixed internal cap. Historical "
                "probe evidence was recorded before this change and is preserved unchanged."
            ),
            "amap_ipv4_pinning": "conditional: real client only, no proxy env, IPv4 available",
        },
        "request_counts": {},
        "steps": [],
        "billing": {
            "model": "pay-as-you-go list prices from official pages, verified 2026-12-05",
            "deepseek_pricing_source": "https://api-docs.deepseek.com/quick_start/pricing",
            "dashscope_pricing_source": "https://help.aliyun.com/zh/model-studio/model-pricing",
            "amap_free_quota_note": "AMap Web service calls stay inside the free daily quota assumption; verify on console",
            "actual_bill_requires_provider_console": True,
            "actual_bill_status": ACTUAL_BILL_STATUS,
        },
    }
    ledger = out.parent / "live-probe-ledger.jsonl"
    if ledger.exists():
        ledger.unlink()
    settings = replace(settings, mode=Mode.LIVE, ledger_path=ledger, timeout_s=timeout_s)
    runtime = create_runtime(settings)
    counter = RequestCounter()
    counter.install()
    deepseek: dict[str, Any] = {}
    try:
        deepseek = await _probe_deepseek_turn(runtime, settings)
        evidence["steps"].append(deepseek)
        for title, tool, arguments in (
            ("amap_weather", "weather_lookup", {"city": "上海"}),
            ("amap_dining_poi", "dining_search", {"city": "上海", "limit": 3}),
            ("amap_fuel_poi", "energy_fuel_search", {"city": "上海", "limit": 3}),
        ):
            evidence["steps"].append(await _probe_amap_tool(runtime, tool, arguments, title=title))
        evidence["steps"].append(await _probe_amap_route(settings, timeout_s=timeout_s))
        evidence["steps"].append(await _probe_speech(settings))
    finally:
        counter.restore()
    speech_evidence = next((step for step in evidence["steps"]
                            if step.get("step") == "bailian_speech"), {})
    tts_evidence = speech_evidence.get("tts") or {}
    asr_evidence = speech_evidence.get("asr") or {}
    evidence["request_counts"] = {
        "amap_http_requests": counter.count,
        "amap_request_kinds": counter.paths,
        "deepseek_http_requests": deepseek.get("outbound_requests", 0)
        if isinstance(deepseek, dict) else 0,
        "bailian_tts_requests": tts_evidence.get("request_count", 1 if tts_evidence.get("ok") else 0),
        "bailian_asr_requests": asr_evidence.get("request_count", 1 if asr_evidence.get("ok") else 0),
    }
    deepseek_cost, deepseek_basis = (
        _deepseek_cost(deepseek.get("usage") or {}) if isinstance(deepseek, dict) else (None, "probe_not_run"))
    tts_cost = tts_evidence.get("estimated_cny")
    asr_cost = asr_evidence.get("estimated_cny")
    components = {
        "deepseek": {"cny": deepseek_cost, "basis": deepseek_basis},
        "cosyvoice": {"cny": tts_cost, "basis": tts_evidence.get("estimate_basis")},
        "paraformer": {"cny": asr_cost, "basis": asr_evidence.get("estimate_basis")},
        "amap": {"cny": 0.0, "basis": "free_quota_assumption"},
    }
    known_costs = [component["cny"] for component in components.values()
                   if isinstance(component["cny"], (int, float))]
    estimated = round(sum(known_costs), 6) if known_costs else None
    usage_complete = (isinstance(deepseek_cost, (int, float))
                      and not tts_evidence.get("usage_missing", True)
                      and not asr_evidence.get("usage_missing", True))
    evidence["totals"] = {
        "llm_calls": deepseek.get("outbound_requests", 0) if isinstance(deepseek, dict) else 0,
        "deepseek_cny": deepseek_cost,
        "cosyvoice_cny": tts_cost,
        "paraformer_cny": asr_cost,
        "amap_cny": None,  # free-quota assumption, not a measured zero invoice
        "estimated_cost_cny": estimated,
        "estimated_cost_complete": usage_complete,
        "estimate_components": components,
        "estimate_notes": [
            "missing provider usage stays unknown (null); it is never converted to a zero fee",
            "Paraformer estimate uses provider billable duration when available, otherwise the "
            "independently recorded audio_seconds_sent and is labelled as such",
            "AMap calls are assumed to stay inside the free daily quota; this is an assumption, not a bill",
            "actual invoices must be verified on the provider console",
        ],
        "free_quota_assumptions": {
            "paraformer": {
                "model": "paraformer-realtime-v2",
                "region": PARAFORMER_REGION,
                "free_seconds_per_month": PARAFORMER_FREE_QUOTA_SECONDS_PER_MONTH,
                "assumed_not_verified": True,
            },
            "amap": {"free_daily_quota_assumed": True, "assumed_not_verified": True},
        },
        "actual_bill_status": ACTUAL_BILL_STATUS,
        "authorised_probe_budget_cny": budget_cny,
        "within_budget": (estimated is not None and estimated <= budget_cny) if estimated is not None else None,
        "note": "estimated from provider usage fields and official list prices; the provider console is the bill of record",
    }
    evidence["unknowns"] = {
        "T0": None, "T": None, "T2": None,
        "note": "official scoring thresholds are not published; this probe does not score",
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return evidence


def summarise_evidence(directory: Path) -> dict[str, Any]:
    """Summarise historical probe evidence without altering any recorded result.

    Historical JSON files are treated as immutable evidence: this function only
    reads them and writes a separate derived accounting summary. Missing
    provider usage stays ``null`` and is never converted to a zero fee.
    """
    rows: list[dict[str, Any]] = []
    for path in sorted(directory.glob("live-probe*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        steps = {step.get("step"): step for step in data.get("steps", [])
                 if isinstance(step, dict) and isinstance(step.get("step"), str)}
        speech = steps.get("bailian_speech") or {}
        asr = speech.get("asr") or {}
        tts = speech.get("tts") or {}
        deepseek = steps.get("deepseek_planner_turn") or {}
        usage = (asr.get("usage") or {}) if isinstance(asr, dict) else {}
        billable = usage.get("billable_duration_s")
        audio_seconds = usage.get("audio_seconds_sent")
        if isinstance(billable, int):
            duration_status = "known"
        elif isinstance(audio_seconds, (int, float)):
            duration_status = "unknown_billable_duration_audio_duration_recorded"
        else:
            duration_status = "not_recorded"
        counts = data.get("request_counts") or {}
        totals = data.get("totals") or {}
        deepseek_usage = deepseek.get("usage") if isinstance(deepseek, dict) else None
        deepseek_known = (isinstance(deepseek_usage, dict)
                          and isinstance(deepseek_usage.get("prompt_tokens"), int)
                          and isinstance(deepseek_usage.get("completion_tokens"), int))
        rows.append({
            "file": path.name,
            "deepseek_requests": counts.get("deepseek_http_requests"),
            "amap_requests": counts.get("amap_http_requests"),
            "tts_requests": counts.get("bailian_tts_requests"),
            "asr_requests": counts.get("bailian_asr_requests"),
            "deepseek_usage": deepseek_usage,
            "deepseek_usage_status": "known" if deepseek_known else "unknown_not_returned",
            "deepseek_note": (
                None if deepseek_known else
                "DeepSeek usage was not returned (possible TLS failure or client timeout); a "
                "timed-out request may still be billed by the provider, so this is not a zero fee"
            ),
            "tts_characters": (tts.get("usage") or {}).get("characters"),
            "asr_billable_duration_s": billable if isinstance(billable, int) else None,
            "asr_audio_seconds_sent": audio_seconds if isinstance(audio_seconds, (int, float)) else None,
            "asr_duration_status": duration_status,
            "historical_estimated_cost_cny": totals.get("estimated_cost_cny"),
            "historical_estimate_complete": totals.get("estimated_cost_complete"),
            "note": (
                "historical evidence is kept exactly as recorded; an unknown Paraformer billing "
                "duration must not be read as a zero fee"
            ),
        })
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "directory": str(directory),
        "historical_evidence_preserved": True,
        "files": rows,
        "accounting_notes": [
            "provider usage that was not returned stays unknown (null), never zero",
            "a client-side timeout does not prove the provider did not bill the request; console "
            "verification is required",
            "Paraformer cost estimate: provider billable duration if known, otherwise the recorded "
            "audio duration multiplied by the official list price, clearly labelled as an estimate",
            "free-quota assumptions (Paraformer CN-Beijing monthly 36,000 s; AMap free daily quota) "
            "are assumptions, not verified bills",
            "actual invoices require the provider console; no automatic top-up or extra paid calls",
        ],
        "actual_bill_status": ACTUAL_BILL_STATUS,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--allow-paid-calls", action="store_true",
                        help="explicitly authorise the minimal real provider requests")
    parser.add_argument("--budget-cny", type=float, default=1.0,
                        help="DSH slice of the shared probe budget (default 1.0 CNY)")
    parser.add_argument("--out", type=Path, default=Path("reports/evaluation/s4-backend/live-probe.json"))
    parser.add_argument("--timeout-s", type=float, default=60.0,
                        help="Probe-only provider timeout aligned with the coordinated live cap; "
                             "does not change core product configuration")
    parser.add_argument("--summarise-dir", type=Path,
                        help="read existing probe evidence and write probe-accounting.json (no network)")
    parser.add_argument("--dry-run", action="store_true",
                        help="only print configuration checks and the worst-case estimate")
    args = parser.parse_args(argv)
    settings = Settings.from_env()
    if args.summarise_dir is not None:
        summary = summarise_evidence(args.summarise_dir)
        target = args.summarise_dir / "probe-accounting.json"
        target.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({**summary, "summary_file": str(target)}, ensure_ascii=False, indent=2))
        return 0
    if args.dry_run:
        try:
            info = preflight(settings, allow_paid_calls=True, budget_cny=args.budget_cny)
        except RuntimeError as exc:
            print(json.dumps({"dry_run": True, "ok": False, "reason": str(exc)}, ensure_ascii=False))
            return 2
        print(json.dumps({"dry_run": True, "ok": True, **info}, ensure_ascii=False, indent=2))
        return 0
    try:
        evidence = asyncio.run(run_probe(settings, out=args.out, budget_cny=args.budget_cny,
                                         allow_paid_calls=args.allow_paid_calls,
                                         timeout_s=args.timeout_s))
    except RuntimeError as exc:
        print(json.dumps({"ok": False, "reason": str(exc)}, ensure_ascii=False))
        return 2
    amap_steps = [step for step in evidence["steps"] if str(step.get("step", "")).startswith("amap_")]
    speech_step = next((step for step in evidence["steps"] if step.get("step") == "bailian_speech"), {})
    real_amap = [step.get("step") for step in amap_steps if step.get("source") == "real"]
    summary = {
        "ok": (bool(evidence["steps"][0].get("ok")) and len(real_amap) == len(amap_steps)
               and bool(speech_step.get("ok"))),
        "verified_real": {
            step.get("step"): (step.get("source") or ("bailian" if step.get("tts") else None))
            for step in evidence["steps"]
        },
        "steps": [{"step": step.get("step"), "ok": step.get("ok", step.get("status") == "succeeded"),
                   "source": step.get("source"), "error": step.get("error")}
                  for step in evidence["steps"]],
        "totals": evidence["totals"],
        "request_counts": evidence["request_counts"],
        "evidence": str(args.out),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["ok"] and evidence["totals"]["within_budget"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
