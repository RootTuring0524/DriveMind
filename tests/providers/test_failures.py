import asyncio
from uuid import uuid4

import httpx
import pytest

from backend.providers.config import ModelConfig
from backend.providers.errors import ModelError
from backend.providers.factory import create_gateway
from contracts.enums import ModelMode
from contracts.schemas import ModelRequest


@pytest.mark.parametrize(("status", "code", "attempts"), [
    (401, "model_http_error", 1),
    (503, "model_http_error", 2),
    (200, "model_protocol_error", 1),
    (None, "model_timeout", 2),
])
def test_failure_does_not_fall_back(status, code, attempts):
    calls = 0

    async def upstream(_request):
        nonlocal calls
        calls += 1
        if status is None:
            await asyncio.sleep(1)
        return httpx.Response(status, json={"choices": []})

    async def exercise():
        config = ModelConfig(
            ModelMode.OPENAI_COMPATIBLE, "local-model", "https://model.example/v1", "fake-test-key",
            timeout=0.05,
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            gateway = create_gateway(config, client)
            with pytest.raises(ModelError, match=code):
                await gateway.generate(ModelRequest(
                    request_id=uuid4(), session_id=uuid4(), message="查询车辆状态", tools=[],
                ))

    asyncio.run(exercise())
    assert calls == attempts


def test_invalid_environment_is_rejected_without_exposing_value(monkeypatch):
    monkeypatch.setenv("MODEL_ADAPTER", ModelMode.OPENAI_COMPATIBLE)
    monkeypatch.setenv("MODEL_NAME", "local-model")
    monkeypatch.setenv("MODEL_API_KEY", "fake-test-key")
    monkeypatch.setenv("MODEL_BASE_URL", "http://example.com/v1")
    with pytest.raises(ValueError) as error:
        ModelConfig.from_environment()
    assert "fake-test-key" not in str(error.value)
    assert "example.com" not in str(error.value)
