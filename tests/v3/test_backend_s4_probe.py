"""S4 minimal live-probe guard tests (no network, no real credentials)."""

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
