"""S4 minimal live-probe guard tests (no network, no real credentials)."""

import asyncio
import json
from dataclasses import replace

import pytest
from pydantic import SecretStr

from drivemind.config import Settings
from drivemind.contracts import Mode
from evaluation_adapter import live_probe

FAKE_KEY = "sk-unit-test-fake-key-never-real"


def configured(**overrides) -> Settings:
    base = Settings(
        mode=Mode.LIVE,
        catalog="all10",
        deepseek_key=SecretStr(FAKE_KEY),
        deepseek_model="deepseek-flash",
        amap_web_key=SecretStr("fake-amap-web-key"),
        amap_js_key=SecretStr("fake-amap-js-key"),
        amap_js_security_code=SecretStr("fake-amap-security"),
        dashscope_key=SecretStr("fake-dashscope-key"),
        asr_model="paraformer-realtime-v2",
        tts_model="cosyvoice-v3-flash",
        tts_voice="longxiaochun_v3",
    )
    return replace(base, **overrides)


def test_budget_estimate_is_small_and_has_pricing_sources():
    estimate = live_probe.budget_estimate()
    assert 0 < estimate["total_cny"] < 1.0
    assumptions = estimate["assumptions"]
    assert assumptions["deepseek_peak_input_cny_per_m"] > 0
    assert assumptions["cosyvoice_cny_per_character"] > 0
    assert assumptions["paraformer_cny_per_second"] == 0.00024
    assert assumptions["amap_free_quota_assumed"] is True


def test_preflight_requires_explicit_paid_call_flag():
    with pytest.raises(RuntimeError) as error:
        live_probe.preflight(configured(), allow_paid_calls=False, budget_cny=1.0)
    assert "--allow-paid-calls" in str(error.value)


def test_preflight_requires_live_mode():
    settings = Settings(mode=Mode.DEV, deepseek_key=SecretStr(FAKE_KEY), deepseek_model="deepseek-flash",
                        amap_web_key=SecretStr("x"), dashscope_key=SecretStr("x"),
                        asr_model="a", tts_model="t")
    with pytest.raises(RuntimeError) as error:
        live_probe.preflight(settings, allow_paid_calls=True, budget_cny=1.0)
    assert "mode=live" in str(error.value)


@pytest.mark.parametrize("field,value,message", [
    ("deepseek_key", SecretStr(""), "DEEPSEEK_API_KEY"),
    ("deepseek_model", "", "DEEPSEEK_MODEL"),
    ("amap_web_key", SecretStr(""), "AMAP_WEB_KEY"),
    ("dashscope_key", SecretStr(""), "DASHSCOPE_API_KEY"),
    ("asr_model", "", "DASHSCOPE_ASR_MODEL"),
    ("tts_model", "", "DASHSCOPE_TTS_MODEL"),
])
def test_preflight_reports_missing_configuration_by_variable_name(field, value, message):
    settings = configured(**{field: value})
    with pytest.raises(RuntimeError) as error:
        live_probe.preflight(settings, allow_paid_calls=True, budget_cny=1.0)
    assert message in str(error.value)


def test_preflight_refuses_when_worst_case_exceeds_budget():
    with pytest.raises(RuntimeError) as error:
        live_probe.preflight(configured(), allow_paid_calls=True, budget_cny=0.001)
    assert "exceeds" in str(error.value)


def test_preflight_result_never_contains_secret_values():
    info = live_probe.preflight(configured(), allow_paid_calls=True, budget_cny=1.0)
    serialized = json.dumps(info, ensure_ascii=False)
    assert FAKE_KEY not in serialized
    assert "fake-dashscope-key" not in serialized
    assert "fake-amap-web-key" not in serialized
    assert info["configured"]["mode"] == "live"
    assert info["configured"]["deepseek_model"] == "deepseek-flash"
    assert info["estimate"]["total_cny"] == live_probe.budget_estimate()["total_cny"]


# --------------------------------------------- missing usage / billing evidence

class FakeSpeech:
    def __init__(self, asr_usage):
        self.last_tts_usage = {"characters": 20, "model": "cosyvoice-v3-flash"}
        self.last_asr_usage = asr_usage

    async def synthesize(self, text):
        return b"fake-audio-bytes", "audio/wav"

    async def transcribe(self, audio, media_type):
        return "你好，请帮我打开空调。"


def install_fake_speech(monkeypatch, asr_usage):
    monkeypatch.setattr(live_probe, "create_speech", lambda settings: FakeSpeech(asr_usage))


def test_probe_speech_missing_billing_duration_stays_unknown_not_zero(monkeypatch):
    install_fake_speech(monkeypatch, {"audio_seconds_sent": 2.54, "billable_duration_s": None})
    record = asyncio.run(live_probe._probe_speech(configured()))
    assert record["ok"] is True
    tts = record["tts"]
    asr = record["asr"]
    assert tts["usage_missing"] is False and tts["characters"] == 20
    assert tts["estimate_basis"] == "provider_characters"
    assert tts["actual_bill_status"] == "pending_console_verification"
    assert asr["ok"] is True
    assert asr["billable_duration_s"] is None  # provider usage stays unknown
    assert asr["usage_missing"] is True
    assert asr["estimate_basis"].startswith("audio_seconds_sent")
    assert asr["estimated_cny"] == pytest.approx(round(2.54 * 0.00024, 6), abs=1e-9)
    assert asr["estimated_cny"] != 0
    assert asr["free_quota_assumption"]["free_seconds_per_month"] == 36_000
    assert asr["free_quota_assumption"]["region"] == "cn-beijing"
    assert asr["actual_bill_status"] == "pending_console_verification"


def test_probe_speech_prefers_provider_billable_duration_when_present(monkeypatch):
    install_fake_speech(monkeypatch, {"audio_seconds_sent": 2.54, "billable_duration_s": 2})
    record = asyncio.run(live_probe._probe_speech(configured()))
    asr = record["asr"]
    assert asr["billable_duration_s"] == 2
    assert asr["usage_missing"] is False
    assert asr["estimate_basis"] == "provider_billable_duration_s"
    assert asr["estimated_cny"] == pytest.approx(round(2 * 0.00024, 6), abs=1e-9)


def test_probe_speech_without_any_duration_keeps_cost_unknown(monkeypatch):
    install_fake_speech(monkeypatch, {})
    record = asyncio.run(live_probe._probe_speech(configured()))
    asr = record["asr"]
    assert asr["billable_duration_s"] is None
    assert asr["audio_seconds_sent"] is None
    assert asr["usage_missing"] is True
    assert asr["estimate_basis"] is None
    assert asr["estimated_cny"] is None  # never silently zero


def test_deepseek_cost_never_treats_missing_usage_as_zero():
    assert live_probe._deepseek_cost({}) == (None, "provider_usage_missing")
    assert live_probe._deepseek_cost({"prompt_tokens": 100}) == (None, "provider_usage_incomplete")
    cost, basis = live_probe._deepseek_cost({"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000})
    assert basis == "provider_tokens_x_official_list_price"
    assert cost == pytest.approx(
        live_probe.DEEPSEEK_INPUT_CNY_PER_M + live_probe.DEEPSEEK_OUTPUT_CNY_PER_M)


def test_summarise_evidence_preserves_historical_files_and_marks_unknown_duration(tmp_path):
    first = {
        "generated_at": "2026-12-06T00:00:00Z",
        "request_counts": {"deepseek_http_requests": 1, "amap_http_requests": 2,
                           "bailian_tts_requests": 1, "bailian_asr_requests": 1},
        "steps": [
            {"step": "deepseek_planner_turn", "usage": {"prompt_tokens": 10, "completion_tokens": 5}},
            {"step": "bailian_speech", "tts": {"usage": {"characters": 20}},
             "asr": {"usage": {"audio_seconds_sent": 2.54, "billable_duration_s": None}}},
        ],
        "totals": {"estimated_cost_cny": 0.003, "estimated_cost_complete": False},
    }
    second = {
        "generated_at": "2026-12-06T00:10:00Z",
        "request_counts": {"deepseek_http_requests": 1, "amap_http_requests": 2,
                           "bailian_tts_requests": 1, "bailian_asr_requests": 1},
        "steps": [
            {"step": "deepseek_planner_turn", "usage": {"prompt_tokens": 20, "completion_tokens": 6}},
            {"step": "bailian_speech", "tts": {"usage": {"characters": 20}},
             "asr": {"usage": {"audio_seconds_sent": 2.5, "billable_duration_s": 2}}},
        ],
        "totals": {"estimated_cost_cny": 0.003, "estimated_cost_complete": True},
    }
    first_path = tmp_path / "live-probe-attempt-a.json"
    second_path = tmp_path / "live-probe-final.json"
    first_path.write_text(json.dumps(first, ensure_ascii=False), encoding="utf-8")
    second_path.write_text(json.dumps(second, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "not-probe-evidence.json").write_text("{}", encoding="utf-8")
    before = {path.name: path.read_bytes() for path in (first_path, second_path)}

    summary = live_probe.summarise_evidence(tmp_path)
    assert summary["historical_evidence_preserved"] is True
    assert summary["actual_bill_status"] == "pending_console_verification"
    assert [row["file"] for row in summary["files"]] == ["live-probe-attempt-a.json", "live-probe-final.json"]
    unknown, known = summary["files"]
    assert unknown["asr_billable_duration_s"] is None
    assert unknown["asr_audio_seconds_sent"] == 2.54
    assert unknown["asr_duration_status"] == "unknown_billable_duration_audio_duration_recorded"
    assert known["asr_billable_duration_s"] == 2
    assert known["asr_duration_status"] == "known"
    assert any("never zero" in note for note in summary["accounting_notes"])
    after = {path.name: path.read_bytes() for path in (first_path, second_path)}
    assert after == before  # historical evidence is never rewritten
