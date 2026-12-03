import asyncio
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Protocol
from uuid import UUID, uuid4

import httpx
from dotenv import load_dotenv
from pydantic import TypeAdapter

from backend.providers.adapters.mock import SEPARATORS, parse_clause
from backend.providers.adapters.openai_compatible import unique_object
from contracts.schemas import ModelName
from contracts.v2.core import ErrorCode, ErrorDetail, RunMode
from contracts.v2.schemas import EvaluationTrace
from contracts.v2.usage import ModelAttempt, ModelMessage, ModelToolInvocation, ModelToolSchema, TurnUsage

# Provider endpoints are operator-selected, never derived from tool arguments or model output.
PROVIDER_ENDPOINTS = {
    "qwen": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"),
    "deepseek": ("https://api.deepseek.com/v1",),
    "openai": ("https://api.openai.com/v1",),
    "kimi": ("https://api.moonshot.cn/v1", "https://api.moonshot.ai/v1"),
}


@dataclass(frozen=True, slots=True)
class GatewaySettings:
    provider: str
    model: str
    endpoint: str = ""
    api_key: str = field(default="", repr=False)
    timeout: float = 5.0
    retries: int = 1
    max_calls: int = 4

    def __post_init__(self) -> None:
        TypeAdapter(ModelName).validate_python(self.model)
        if not 0 < self.timeout <= 60 or not 0 <= self.retries <= 2 or not 1 <= self.max_calls <= 12:
            raise ValueError("Invalid v2 model timeout, retry or call budget.")
        if self.provider == "mock":
            if self.endpoint or self.api_key:
                raise ValueError("The v2 Mock has no remote endpoint.")
        elif self.endpoint not in PROVIDER_ENDPOINTS.get(self.provider, ()) or not self.api_key.strip():
            raise ValueError("Set V2_MODEL_PROVIDER, MODEL_API_KEY and an approved MODEL_BASE_URL.")

    @classmethod
    def from_environment(cls, mode: RunMode) -> "GatewaySettings":
        load_dotenv(Path(__file__).resolve().parents[2] / ".env")
        if mode == RunMode.DEV:
            return cls("mock", "drivemind-v2-mock", retries=0)
        provider = os.getenv("V2_MODEL_PROVIDER", "qwen")
        endpoints = PROVIDER_ENDPOINTS.get(provider, ())
        endpoint = os.getenv("MODEL_BASE_URL") or (endpoints[0] if endpoints else "")
        return cls(
            provider=provider, model=os.getenv("MODEL_NAME", ""), endpoint=endpoint.rstrip("/"),
            api_key=os.getenv("MODEL_API_KEY", ""), timeout=float(os.getenv("MODEL_TIMEOUT_SECONDS", "5")),
            retries=int(os.getenv("MODEL_RETRIES", "1")), max_calls=int(os.getenv("V2_MODEL_MAX_CALLS", "4")),
        )


@dataclass(frozen=True, slots=True)
class Completion:
    message: ModelMessage


class ProviderFailure(Exception):
    def __init__(self, code: ErrorCode, *, retryable: bool = False) -> None:
        super().__init__(code.value)
        self.code = code
        self.retryable = retryable


@dataclass(slots=True)
class ProviderUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None


class CompletionProvider(Protocol):
    async def complete(
        self, messages: tuple[ModelMessage, ...], tools: tuple[ModelToolSchema, ...], usage: ProviderUsage,
    ) -> Completion: ...


def response_message(payload: dict) -> ModelMessage:
    if "error" in payload:
        raise ValueError("Provider returned an error envelope")
    choice = payload["choices"][0]
    if choice.get("finish_reason") in {"length", "content_filter"}:
        raise ValueError("Provider output was incomplete or filtered")
    message = choice["message"]
    if message["role"] != "assistant":
        raise ValueError("Provider did not return assistant content")
    calls = []
    seen = set()
    raw_calls = message.get("tool_calls")
    if raw_calls is None:
        raw_calls = []
    if not isinstance(raw_calls, list) or len(raw_calls) > 10:
        raise ValueError("Invalid provider tool call list")
    for item in raw_calls:
        if item["type"] != "function" or item["id"] in seen:
            raise ValueError("Invalid provider function call")
        seen.add(item["id"])
        calls.append(ModelToolInvocation(
            tool_call_id=item["id"], tool_id=item["function"]["name"], arguments=item["function"]["arguments"],
        ))
    return ModelMessage(role="assistant", content=message.get("content") or None, tool_calls=tuple(calls))


def _count(fields: dict, key: str) -> int | None:
    value = fields.get(key)
    return value if type(value) is int and value >= 0 else None


class OpenAICompatibleCompletion:
    """Qwen, DeepSeek, Kimi and OpenAI use the same configured Function Calling wire protocol."""

    def __init__(self, settings: GatewaySettings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client

    async def complete(self, messages, tools, usage) -> Completion:
        body = {"model": self.settings.model, "messages": [self._message(item) for item in messages]}
        if self.settings.provider == "deepseek" and self.settings.model in {"deepseek-flash", "deepseek-pro"}:
            # The frozen message contract does not carry private reasoning between tool rounds.
            body["thinking"] = {"type": "disabled"}
        if tools:
            body["tools"] = [
                {"type": "function", "function": {
                    "name": item.tool_id, "description": item.description, "parameters": item.parameters_schema,
                }}
                for item in tools
            ]
            body["tool_choice"] = "auto"
        try:
            response = await self.client.post(
                self.settings.endpoint + "/chat/completions", json=body, follow_redirects=False,
                headers={"Authorization": f"Bearer {self.settings.api_key}"},
            )
        except httpx.TimeoutException:
            raise ProviderFailure(ErrorCode.MODEL_TIMEOUT, retryable=True) from None
        except httpx.TransportError:
            raise ProviderFailure(ErrorCode.MODEL_ERROR, retryable=True) from None
        if response.status_code == 429:
            raise ProviderFailure(ErrorCode.QUOTA_EXCEEDED, retryable=True)
        if response.status_code >= 500:
            raise ProviderFailure(ErrorCode.MODEL_ERROR, retryable=True)
        if not response.is_success:
            raise ProviderFailure(ErrorCode.MODEL_ERROR)
        try:
            payload = response.json(object_pairs_hook=unique_object)
            fields = payload.get("usage")
            if isinstance(fields, dict):
                usage.input_tokens = _count(fields, "prompt_tokens")
                usage.output_tokens = _count(fields, "completion_tokens")
            message = response_message(payload)
        except (AttributeError, KeyError, ValueError, TypeError, IndexError, RecursionError):
            raise ProviderFailure(ErrorCode.MODEL_ERROR) from None
        return Completion(message)

    @staticmethod
    def _message(message: ModelMessage) -> dict:
        wire = {"role": message.role, "content": message.content}
        if message.tool_call_id is not None:
            wire["tool_call_id"] = message.tool_call_id
        if message.tool_calls:
            wire["tool_calls"] = [
                {"id": call.tool_call_id, "type": "function", "function": {
                    "name": call.tool_id, "arguments": call.arguments,
                }}
                for call in message.tool_calls
            ]
        return wire


class MockCompletion:
    async def complete(self, messages, tools, usage) -> Completion:
        last = messages[-1]
        available = {tool.tool_id for tool in tools}
        if last.role == "user" and available:
            text = json_object(last.content).get("query", "")
            clauses = SEPARATORS.split(text.rstrip("。！!？?"))
            calls = [parse_clause(clause.strip()) for clause in clauses[:11]]
            if 0 < len(calls) <= 10 and all(call is not None and call.name in available for call in calls):
                return Completion(ModelMessage(role="assistant", content=None, tool_calls=tuple(
                    ModelToolInvocation(
                        tool_id=call.name, tool_call_id=f"mock_{call.call_id.hex}",
                        arguments=json.dumps(call.arguments, ensure_ascii=False),
                    ) for call in calls
                )))
        return Completion(ModelMessage(role="assistant", content="你好，我可以协助你了解当前座舱能力。"))


@dataclass(slots=True)
class TurnEvidence:
    request_id: UUID
    attempts: list[ModelAttempt] = field(default_factory=list)
    trace: list[EvaluationTrace] = field(default_factory=list)

    def add_trace(self, stage, started: float, *, call_id: UUID | None = None, error_code: ErrorCode | None = None) -> None:
        self.trace.append(EvaluationTrace(
            request_id=self.request_id, stage=stage, latency_ms=round((perf_counter() - started) * 1000),
            call_id=call_id, error_code=error_code,
        ))

    def usage(self) -> TurnUsage:
        def total(values: list[int | None]) -> int | None:
            return None if None in values else sum(value for value in values if value is not None)

        input_tokens = total([attempt.input_tokens for attempt in self.attempts])
        output_tokens = total([attempt.output_tokens for attempt in self.attempts])
        return TurnUsage(
            request_id=self.request_id, attempts=tuple(self.attempts), llm_calls=len(self.attempts),
            successful_calls=sum(attempt.success for attempt in self.attempts),
            input_tokens=input_tokens, output_tokens=output_tokens,
            usage_complete=input_tokens is not None and output_tokens is not None,
        )


class CompletionGateway:
    def __init__(self, settings: GatewaySettings, provider: CompletionProvider) -> None:
        self.settings = settings
        self.provider = provider

    async def complete(
        self, messages: tuple[ModelMessage, ...], tools: tuple[ModelToolSchema, ...], evidence: TurnEvidence,
        remaining: float, *, fault: ErrorCode | None = None,
    ) -> Completion:
        deadline = asyncio.get_running_loop().time() + remaining
        count = min(self.settings.retries + 1, self.settings.max_calls - len(evidence.attempts))
        call_id = uuid4()
        failure = ProviderFailure(ErrorCode.BUDGET_EXCEEDED)
        for index in range(count):
            timeout = min(self.settings.timeout, deadline - asyncio.get_running_loop().time())
            if timeout <= 0:
                break
            # Injected errors represent an isolated adapter failure before any physical provider request.
            if fault is not None:
                raise ProviderFailure(fault)
            started = perf_counter()
            usage = ProviderUsage()
            invocation_id = uuid4()
            error = None
            try:
                async with asyncio.timeout(timeout):
                    completion = await self.provider.complete(messages, tools, usage)
            except TimeoutError:
                failure = ProviderFailure(ErrorCode.MODEL_TIMEOUT, retryable=True)
                error = failure.code
            except ProviderFailure as exc:
                failure = exc
                error = exc.code
            except Exception:
                failure = ProviderFailure(ErrorCode.MODEL_ERROR)
                error = failure.code
            except asyncio.CancelledError:
                error = ErrorCode.MODEL_ERROR
                raise
            finally:
                evidence.attempts.append(ModelAttempt(
                    invocation_id=invocation_id, call_id=call_id, attempt=index + 1,
                    provider=self.settings.provider, model=self.settings.model, messages=messages, tools=tools,
                    success=error is None, latency_ms=round((perf_counter() - started) * 1000),
                    input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
                    error=ErrorDetail(code=error, message="模型请求未成功。") if error else None,
                ))
                evidence.add_trace("model", started, call_id=call_id, error_code=error)
            if error is None:
                return completion
            if not failure.retryable:
                break
        raise failure from None


def json_object(value: str) -> dict:
    decoded = json.loads(value, object_pairs_hook=unique_object)
    if not isinstance(decoded, dict):
        raise ValueError("Function arguments must be a JSON object")
    return decoded
