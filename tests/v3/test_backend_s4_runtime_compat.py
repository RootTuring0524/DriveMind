"""S4 supplementary compatibility tests: scaled provider budgets, IPv4/proxy/TLS.

These tests are offline: they exercise pure budget helpers, the conditional
client-construction rules with fake httpx classes, and the weather fallback
wiring. No external endpoint is contacted and TLS verification is never disabled.
"""

import asyncio
import os
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import SecretStr

from drivemind.config import Settings
from drivemind.contracts import Mode
from drivemind.services import amap as amap_module
from drivemind.services import weather as weather_module
from drivemind.services.common import TOOL_BUDGET_RATIO, tool_budget


def settings(**overrides) -> Settings:
    return replace(Settings(), **overrides)


# ------------------------------------------------------------------ budgets

def test_tool_budget_scales_with_configured_deadline():
    assert TOOL_BUDGET_RATIO == 0.8
    assert tool_budget(settings(timeout_s=8.0)) == pytest.approx(6.4)
    assert tool_budget(settings(timeout_s=60.0)) == pytest.approx(48.0)
    assert tool_budget(settings(timeout_s=60.0)) > 30.0  # no fixed internal 30 s cap
    assert tool_budget(settings(timeout_s=60.0)) < 60.0  # headroom kept for fallback
    assert tool_budget(settings(timeout_s=0.1)) >= 0.5  # defensive floor


def test_tool_budget_rejects_invalid_ratio():
    with pytest.raises(ValueError):
        tool_budget(settings(), ratio=0)
    with pytest.raises(ValueError):
        tool_budget(settings(), ratio=1)


def test_amap_budget_uses_scaled_tool_budget_without_internal_cap():
    assert amap_module.budget(settings(timeout_s=8.0)) == pytest.approx(6.4)
    assert amap_module.budget(settings(timeout_s=60.0)) == pytest.approx(48.0)
    assert amap_module.budget(settings(timeout_s=120.0)) == pytest.approx(96.0)


def test_weather_uses_scaled_budget_and_returns_labelled_fallback(monkeypatch):
    monkeypatch.setattr(weather_module, "tool_budget", lambda configured: 0.05)

    class SlowWeather(weather_module.Weather):
        async def lookup(self, city):
            await asyncio.sleep(0.3)
            raise AssertionError("lookup must be interrupted by the internal budget")

    configured = settings(mode=Mode.LIVE, amap_web_key=SecretStr("fake-amap-key"), timeout_s=10.0)
    result = asyncio.run(SlowWeather(configured)("上海"))
    assert result.source == "mock"
    assert result.degraded is True
    assert result.detail == "amap_unavailable"


def test_weather_budget_keeps_failure_headroom_for_live_and_dev():
    assert weather_module.tool_budget(settings(timeout_s=8.0)) == pytest.approx(6.4)
    assert weather_module.tool_budget(settings(timeout_s=60.0)) == pytest.approx(48.0)
    assert weather_module.tool_budget(settings(timeout_s=60.0)) < 60.0


# ------------------------------------------------- client / proxy / TLS rules

class FakeClient:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeTransport:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


PROXY_VARIABLES = ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")


def install_fakes(monkeypatch):
    monkeypatch.setattr(amap_module.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(amap_module.httpx, "AsyncHTTPTransport", FakeTransport)
    monkeypatch.setattr(amap_module, "_STOCK_ASYNC_CLIENT", FakeClient)


def clear_proxy_environment(monkeypatch):
    for name in PROXY_VARIABLES:
        monkeypatch.delenv(name, raising=False)


def test_direct_ipv4_client_pins_transport_without_disabling_tls(monkeypatch):
    install_fakes(monkeypatch)
    clear_proxy_environment(monkeypatch)
    monkeypatch.setattr(amap_module, "_IPV4_AVAILABLE", True)
    client = amap_module.async_client(timeout=5.0)
    transport = client.kwargs.get("transport")
    assert isinstance(transport, FakeTransport)
    assert transport.kwargs.get("local_address") == "0.0.0.0"
    assert "verify" not in transport.kwargs  # httpx default verify=True
    assert client.kwargs.get("verify") is not False


def test_proxy_environment_is_never_bypassed(monkeypatch):
    install_fakes(monkeypatch)
    clear_proxy_environment(monkeypatch)
    monkeypatch.setattr(amap_module, "_IPV4_AVAILABLE", True)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:7897")
    client = amap_module.async_client(timeout=5.0)
    assert "transport" not in client.kwargs  # default client keeps the proxy route
    assert client.kwargs.get("verify") is not False


def test_ipv4_pinning_skipped_when_ipv4_unavailable(monkeypatch):
    install_fakes(monkeypatch)
    clear_proxy_environment(monkeypatch)
    monkeypatch.setattr(amap_module, "_IPV4_AVAILABLE", False)
    client = amap_module.async_client(timeout=5.0)
    assert "transport" not in client.kwargs


def test_test_substitute_client_is_left_untouched(monkeypatch):
    clear_proxy_environment(monkeypatch)
    monkeypatch.setattr(amap_module.httpx, "AsyncClient", FakeClient)
    # Keep _STOCK_ASYNC_CLIENT pointing at the real class: this mirrors the
    # protocol tests that replace httpx.AsyncClient with a MockTransport lambda.
    client = amap_module.async_client(timeout=5.0)
    assert isinstance(client, FakeClient)
    assert "transport" not in client.kwargs


def test_proxy_detection_reads_environment(monkeypatch):
    clear_proxy_environment(monkeypatch)
    assert amap_module._proxy_configured() is False
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:7897")
    assert amap_module._proxy_configured() is True


def test_client_construction_source_never_disables_tls_verification():
    source = Path(amap_module.__file__).read_text(encoding="utf-8")
    assert "verify=False" not in source
    assert "CERT_NONE" not in source
    assert "check_hostname = False" not in source


def test_trusted_ca_environment_is_not_stripped(monkeypatch):
    install_fakes(monkeypatch)
    clear_proxy_environment(monkeypatch)
    monkeypatch.setattr(amap_module, "_IPV4_AVAILABLE", True)
    monkeypatch.setenv("SSL_CERT_FILE", str(Path("trusted-ca-bundle.pem")))
    client = amap_module.async_client(timeout=5.0)
    # The helper must not override trust_env or inject a different CA store.
    assert client.kwargs.get("trust_env", True) is not False
    assert "verify" not in client.kwargs
    assert os.environ["SSL_CERT_FILE"].endswith("trusted-ca-bundle.pem")
