import asyncio
import json
from uuid import uuid4

import httpx
import pytest

from backend.observability.v2 import MemoryUsageLedger
from backend.providers.v2 import (
    PROVIDER_ENDPOINTS, CompletionGateway, GatewaySettings, OpenAICompatibleCompletion, ProviderFailure, TurnEvidence,
)
from contracts.v2.core import ErrorCode
from contracts.v2.usage import ModelMessage, ModelToolSchema


def payload(*, input_tokens=13, output_tokens=0, tool=False):
    message = {"role": "assistant", "content": None if tool else "合成回复"}
    message["tool_calls"] = [
        {"id": "call_example", "type": "function", "function": {"name": "get_vehicle_state", "arguments": "{}"}},
    ] if tool else None
    return {"choices": [{"message": message}], "usage": {
        "prompt_tokens": input_tokens, "completion_tokens": output_tokens,
    }}


@pytest.mark.parametrize("provider", PROVIDER_ENDPOINTS)
def test_commercial_adapters_send_actual_messages_functions_and_zero_usage(provider):
    async def scenario():
        settings = GatewaySettings(provider, "synthetic-model", PROVIDER_ENDPOINTS[provider][0], "synthetic-key")
        seen = []

        def handler(request):
            seen.append(json.loads(request.content))
            assert str(request.url) == settings.endpoint + "/chat/completions"
            assert request.headers["Authorization"] == "Bearer synthetic-key"
            return httpx.Response(200, json=payload(tool=True))

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gateway = CompletionGateway(settings, OpenAICompatibleCompletion(settings, client))
            evidence = TurnEvidence(uuid4())
            messages = (ModelMessage(role="user", content="合成内容"),)
            tools = (ModelToolSchema(tool_id="get_vehicle_state", description="读状态", parameters_schema={
                "type": "object", "additionalProperties": False,
            }),)
            result = await gateway.complete(messages, tools, evidence, 1.0)
        attempt = evidence.usage().attempts[0]
        assert result.message.tool_calls[0].tool_id == "get_vehicle_state"
        assert seen[0]["messages"] == [{"role": "user", "content": "合成内容"}]
        assert seen[0]["tools"][0]["function"]["parameters"] == attempt.tools[0].parameters_schema
        assert attempt.messages == messages and attempt.provider == provider
        assert evidence.usage().output_tokens == 0 and evidence.usage().usage_complete
        assert "synthetic-key" not in attempt.model_dump_json()
        ledger = MemoryUsageLedger()
        ledger.record(evidence.usage())
        safe = await ledger.read_turn(evidence.request_id)
        assert safe.attempts[0].messages[0].content == "[redacted]" and safe.output_tokens == 0

    asyncio.run(scenario())


@pytest.mark.parametrize(("status", "failure_code"), [(429, ErrorCode.QUOTA_EXCEEDED), (502, ErrorCode.MODEL_ERROR)])
def test_retry_counts_each_physical_attempt_and_keeps_unknown(status, failure_code):
    async def scenario():
        settings = GatewaySettings("qwen", "synthetic", PROVIDER_ENDPOINTS["qwen"][0], "fake", retries=1)
        calls = []

        def handler(request):
            calls.append(request)
            return httpx.Response(status) if len(calls) == 1 else httpx.Response(200, json=payload())

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gateway = CompletionGateway(settings, OpenAICompatibleCompletion(settings, client))
            evidence = TurnEvidence(uuid4())
            await gateway.complete((ModelMessage(role="user", content="synthetic"),), (), evidence, 1)
        usage = evidence.usage()
        assert len(calls) == usage.llm_calls == 2 and usage.successful_calls == 1
        first, second = usage.attempts
        assert first.call_id == second.call_id and first.invocation_id != second.invocation_id
        assert (first.attempt, second.attempt, first.error.code) == (1, 2, failure_code)
        assert usage.input_tokens is None and not usage.usage_complete

    asyncio.run(scenario())


@pytest.mark.parametrize(("problem", "expected"), [
    ("timeout", ErrorCode.MODEL_TIMEOUT), ("redirect", ErrorCode.MODEL_ERROR), ("malformed", ErrorCode.MODEL_ERROR),
    ("authorization", ErrorCode.MODEL_ERROR),
])
def test_model_error_does_not_fallback_or_invent_tokens(problem, expected):
    async def scenario():
        settings = GatewaySettings("qwen", "synthetic", PROVIDER_ENDPOINTS["qwen"][0], "fake", timeout=0.01, retries=0)

        async def handler(_request):
            if problem == "timeout":
                await asyncio.sleep(1)
            elif problem == "redirect":
                return httpx.Response(302, headers={"Location": "https://example.invalid/"})
            elif problem == "malformed":
                return httpx.Response(200, json={"usage": {"prompt_tokens": 0, "completion_tokens": 0}})
            return httpx.Response(401)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
            gateway = CompletionGateway(settings, OpenAICompatibleCompletion(settings, client))
            evidence = TurnEvidence(uuid4())
            with pytest.raises(ProviderFailure) as failure:
                await gateway.complete((ModelMessage(role="user", content="synthetic"),), (), evidence, 1)
        assert failure.value.code == expected and evidence.usage().llm_calls == 1
        assert evidence.usage().input_tokens == (0 if problem == "malformed" else None)
        assert evidence.usage().successful_calls == 0

    asyncio.run(scenario())


def test_model_configuration_requires_explicit_trusted_provider_and_secret():
    with pytest.raises(ValueError):
        GatewaySettings("qwen", "synthetic", "https://unapproved.example/v1", "fake")
    with pytest.raises(ValueError):
        GatewaySettings("qwen", "synthetic", PROVIDER_ENDPOINTS["qwen"][0])


def test_deepseek_flash_disables_reasoning_and_keeps_tool_feedback_and_usage():
    async def scenario():
        settings = GatewaySettings("deepseek", "deepseek-flash", PROVIDER_ENDPOINTS["deepseek"][0], "fixture", retries=0)
        requests = []

        def handler(request):
            body = json.loads(request.content)
            requests.append(body)
            assert body["thinking"] == {"type": "disabled"}
            answer = payload(tool=len(requests) == 1, input_tokens=13, output_tokens=2)
            answer["choices"][0]["message"]["reasoning_content"] = "provider-private fixture"
            return httpx.Response(200, json=answer)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gateway = CompletionGateway(settings, OpenAICompatibleCompletion(settings, client))
            evidence = TurnEvidence(uuid4())
            messages = (ModelMessage(role="user", content="读取车况"),)
            tools = (ModelToolSchema(tool_id="get_vehicle_state", description="读状态", parameters_schema={"type": "object"}),)
            first = await gateway.complete(messages, tools, evidence, 1)
            feedback = ModelMessage(role="tool", tool_call_id="call_example", content='{"status":"succeeded"}')
            second = await gateway.complete((*messages, first.message, feedback), tools, evidence, 1)

        assert second.message.content == "合成回复"
        assert requests[1]["messages"][-1] == {
            "role": "tool", "content": '{"status":"succeeded"}', "tool_call_id": "call_example",
        }
        assert requests[1]["messages"][-2]["tool_calls"][0]["id"] == "call_example"
        usage = evidence.usage()
        assert (usage.llm_calls, usage.input_tokens, usage.output_tokens) == (2, 26, 4)
        assert "provider-private fixture" not in usage.model_dump_json()

    asyncio.run(scenario())
