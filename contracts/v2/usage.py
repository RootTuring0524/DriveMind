from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, JsonValue, StrictBool, StringConstraints, model_validator

from contracts.schemas import Contract, Identifier, ModelName, StrictNonnegative
from contracts.v2.core import ErrorDetail

MAX_MODEL_ATTEMPTS = 12
AuditText = Annotated[str, StringConstraints(min_length=1, max_length=32768)]


class ModelMessage(Contract):
    role: Literal["system", "user", "assistant", "tool"]
    content: AuditText | None
    tool_call_id: Identifier | None = None
    tool_calls: tuple["ModelToolInvocation", ...] = Field(default=(), max_length=10)

    @model_validator(mode="after")
    def check_message_role(self) -> Self:
        if (self.role == "tool") != (self.tool_call_id is not None):
            raise ValueError("tool messages must reference a tool call")
        if self.content is None and not self.tool_calls:
            raise ValueError("messages require content or assistant tool calls")
        if self.tool_calls and self.role != "assistant":
            raise ValueError("only assistant messages can propose tool calls")
        return self


class ModelToolInvocation(Contract):
    tool_call_id: Identifier
    tool_id: Identifier
    arguments: AuditText


class ModelToolSchema(Contract):
    tool_id: Identifier
    description: AuditText
    parameters_schema: dict[str, JsonValue]


class ModelAttempt(Contract):
    """One physical provider invocation. Payload examples use synthetic inputs only."""

    invocation_id: UUID
    call_id: UUID
    attempt: Annotated[int, Field(strict=True, ge=1, le=MAX_MODEL_ATTEMPTS)]
    provider: Identifier
    model: ModelName
    messages: tuple[ModelMessage, ...] = Field(min_length=1, max_length=128)
    tools: tuple[ModelToolSchema, ...] = Field(max_length=64)
    success: StrictBool
    latency_ms: StrictNonnegative
    input_tokens: StrictNonnegative | None
    output_tokens: StrictNonnegative | None
    error: ErrorDetail | None = None

    @model_validator(mode="after")
    def check_attempt(self) -> Self:
        if self.success == (self.error is not None):
            raise ValueError("failed attempts require an error and successful attempts must omit it")
        if 0 in {self.input_tokens, self.output_tokens}:
            raise ValueError("invocation usage is a positive provider count or unknown; zero is reserved for no call")
        if len({tool.tool_id for tool in self.tools}) != len(self.tools):
            raise ValueError("sent tool schemas must have unique IDs")
        return self


class TurnUsage(Contract):
    request_id: UUID
    attempts: tuple[ModelAttempt, ...] = Field(max_length=MAX_MODEL_ATTEMPTS)
    llm_calls: StrictNonnegative
    successful_calls: StrictNonnegative
    input_tokens: StrictNonnegative | None
    output_tokens: StrictNonnegative | None
    usage_complete: StrictBool

    @model_validator(mode="after")
    def check_rollup(self) -> Self:
        invocations = set()
        previous = {}
        for entry in self.attempts:
            prior = previous.get(entry.call_id)
            expected = 1 if prior is None else prior.attempt + 1
            if entry.invocation_id in invocations or entry.attempt != expected or (prior is not None and prior.success):
                raise ValueError("provider invocation IDs and retry sequences must be unique and consistent")
            if prior is not None and (entry.provider, entry.model) != (prior.provider, prior.model):
                raise ValueError("a retry cannot silently change providers or models")
            invocations.add(entry.invocation_id)
            previous[entry.call_id] = entry
        input_tokens = self._total([entry.input_tokens for entry in self.attempts])
        output_tokens = self._total([entry.output_tokens for entry in self.attempts])
        expected = (
            len(self.attempts), sum(entry.success for entry in self.attempts), input_tokens, output_tokens,
            input_tokens is not None and output_tokens is not None,
        )
        actual = (self.llm_calls, self.successful_calls, self.input_tokens, self.output_tokens, self.usage_complete)
        if actual != expected:
            raise ValueError("usage totals must match all physical attempts, including retries and incomplete counts")
        return self

    @staticmethod
    def _total(counts: list[int | None]) -> int | None:
        return None if None in counts else sum(count for count in counts if count is not None)
