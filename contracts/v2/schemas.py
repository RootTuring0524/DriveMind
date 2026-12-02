from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from contracts.schemas import Contract, Identifier, StrictBool, StrictNonnegative, Text
from contracts.v2.context import UIReference
from contracts.v2.core import DomainProfile, ErrorCode, ErrorDetail, EvaluationSandbox, ExecutionProfile
from contracts.v2.events import SpokenReply
from contracts.v2.music import MusicDispatch, MusicStateResult
from contracts.v2.places import LocationContext, PlaceResolution
from contracts.v2.vehicle import VehicleInitialState, VehicleSnapshot
from contracts.v2.tools import CATALOG, MAX_PLAN_STEPS, ExecutionReport, SideEffect, ToolCall, ToolFailed, ToolSucceeded
from contracts.v2.usage import TurnUsage


class ChatRequest(Contract):
    request_id: UUID
    session_id: UUID
    query: Text
    input_source: Literal["text", "edited_transcript"]
    recording_id: UUID | None = None
    ui: UIReference | None = None
    location: LocationContext | None = None

    @model_validator(mode="after")
    def check_input(self) -> Self:
        if (self.recording_id is not None) != (self.input_source == "edited_transcript"):
            raise ValueError("an edited transcript must refer to its recording")
        return self


class ChatResponse(Contract):
    request_id: UUID
    session_id: UUID
    status: Literal["success", "clarify", "partial", "failed"]
    reply: Text
    speech: SpokenReply | None = None
    execution: ExecutionReport | None = None
    error: ErrorDetail | None = None

    @model_validator(mode="after")
    def check_status(self) -> Self:
        outcomes = self.execution.outcomes if self.execution is not None else ()
        completed = any(outcome.status == "succeeded" for outcome in outcomes)
        failure = next((outcome for outcome in outcomes if outcome.status in {"failed", "denied"}), None)
        if failure is not None:
            expected_status = "partial" if completed else "failed"
            if self.status != expected_status or self.error != failure.error:
                raise ValueError("chat status and error must reflect the terminal outcome and any committed results")
        elif self.status == "success":
            if self.error is not None:
                raise ValueError("a successful reply cannot carry an error")
        elif self.status == "clarify":
            if self.error is None or self.error.code not in {
                ErrorCode.CLARIFICATION_REQUIRED, ErrorCode.UI_CONTEXT_INVALID, ErrorCode.LOCATION_UNAVAILABLE,
            }:
                raise ValueError("clarification requires a clarification error")
            if outcomes and not self._unresolved_location():
                raise ValueError("clarification after execution requires unresolved location and read-only outcomes")
        elif self.status != "failed" or outcomes or self.error is None:
            raise ValueError("an error before execution requires failed status and an error")
        for outcome in outcomes:
            if isinstance(outcome, ToolSucceeded):
                result = outcome.result
                if isinstance(result, MusicDispatch) and result.session_id != self.session_id:
                    raise ValueError("music dispatch must belong to the chat session")
                if isinstance(result, MusicStateResult) and result.state.session_id != self.session_id:
                    raise ValueError("music state must belong to the chat session")
        return self

    def _unresolved_location(self) -> bool:
        return self.execution is not None and all(
            CATALOG[step.call.name].side_effect == SideEffect.NONE
            for step, outcome in zip(self.execution.plan.steps, self.execution.outcomes, strict=True)
            if outcome.attempted
        ) and any(
            isinstance(outcome, ToolSucceeded)
            and isinstance(outcome.result, PlaceResolution)
            and outcome.result.status != "resolved"
            for outcome in self.execution.outcomes
        )


class ToolFailureFault(Contract):
    kind: Literal["tool_failure"]
    tool_id: Identifier

    @model_validator(mode="after")
    def check_tool(self) -> Self:
        if self.tool_id not in CATALOG:
            raise ValueError("fault targets must be known candidate tools")
        return self


class ModelTimeoutFault(Contract):
    kind: Literal["model_timeout"]


class ModelErrorFault(Contract):
    kind: Literal["model_error"]


Fault = Annotated[ToolFailureFault | ModelTimeoutFault | ModelErrorFault, Field(discriminator="kind")]


class EvaluationQuery(ChatRequest):
    action: Literal["query"]
    profile: Literal["live", "contest", "dev"]
    domain_profile: DomainProfile
    sandbox: EvaluationSandbox | None = None
    fault: Fault | None = None

    @model_validator(mode="after")
    def check_isolation(self) -> Self:
        if self.sandbox is not None and self.sandbox.session_id != self.session_id:
            raise ValueError("sandbox and evaluation session must match")
        if self.fault is not None and (self.profile == "live" or self.sandbox is None):
            raise ValueError("fault injection requires a non-live sandbox")
        if isinstance(self.fault, ToolFailureFault) and CATALOG[self.fault.tool_id].domain not in self.domain_profile.domains:
            raise ValueError("fault tool must be within the selected domain profile")
        return self

    def validate_for(self, server_profile: ExecutionProfile, sandbox: EvaluationSandbox | None) -> None:
        if (self.profile, self.domain_profile) != (server_profile.mode, server_profile.domain_profile):
            raise ValueError("evaluation profile must match server configuration")
        if self.sandbox != sandbox:
            raise ValueError("evaluation requires the server-provisioned sandbox")


class EvaluationReset(Contract):
    action: Literal["reset"]
    request_id: UUID
    profile: Literal["contest", "dev"]
    domain_profile: DomainProfile
    sandbox: EvaluationSandbox
    initial_state: VehicleInitialState | None = None

    def validate_for(self, server_profile: ExecutionProfile, sandbox: EvaluationSandbox) -> None:
        if self.sandbox != sandbox or (self.profile, self.domain_profile) != (
            server_profile.mode, server_profile.domain_profile,
        ):
            raise ValueError("reset must be scoped to the server-provisioned non-live sandbox")


EvaluationRequest = Annotated[EvaluationQuery | EvaluationReset, Field(discriminator="action")]


class ActualToolCall(Contract):
    call: ToolCall
    outcome: Annotated[ToolSucceeded | ToolFailed, Field(discriminator="status")]

    @model_validator(mode="after")
    def check_identity(self) -> Self:
        if self.call.call_id != self.outcome.call_id:
            raise ValueError("attempted outcome must refer to the same call")
        return self


class EvaluationTrace(Contract):
    request_id: UUID
    stage: Literal["model", "tool", "request"]
    latency_ms: StrictNonnegative
    call_id: UUID | None = None
    error_code: ErrorCode | None = None


class EvaluationResult(ChatResponse):
    action: Literal["query"]
    actual_calls: tuple[ActualToolCall, ...] = Field(max_length=MAX_PLAN_STEPS)
    input_tokens: StrictNonnegative | None
    output_tokens: StrictNonnegative | None
    llm_calls: StrictNonnegative
    usage_complete: StrictBool
    trace: tuple[EvaluationTrace, ...] = Field(max_length=64)
    latency_ms: StrictNonnegative

    @model_validator(mode="after")
    def check_evidence(self) -> Self:
        attempted = () if self.execution is None else tuple(
            (step.call, outcome)
            for step, outcome in zip(self.execution.plan.steps, self.execution.outcomes, strict=True)
            if outcome.attempted
        )
        if tuple((entry.call, entry.outcome) for entry in self.actual_calls) != attempted:
            raise ValueError("actual_calls must match attempted tool outcomes in order")
        if self.llm_calls == 0 and (
            self.input_tokens != 0 or self.output_tokens != 0 or not self.usage_complete
            or any(event.stage == "model" for event in self.trace)
        ):
            raise ValueError("no model calls must report complete zero usage and no model invocation trace")
        if self.usage_complete != (self.input_tokens is not None and self.output_tokens is not None):
            raise ValueError("usage completeness must reflect both provider token counts")
        if any(event.request_id != self.request_id for event in self.trace):
            raise ValueError("trace entries must belong to the evaluation request")
        return self

    def validate_usage(self, ledger: TurnUsage) -> None:
        if self.llm_calls != len(ledger.attempts):
            raise ValueError("evaluation call count must match the actual turn ledger attempts")
        if (self.request_id, self.input_tokens, self.output_tokens, self.llm_calls, self.usage_complete) != (
            ledger.request_id, ledger.input_tokens, ledger.output_tokens, ledger.llm_calls, ledger.usage_complete,
        ):
            raise ValueError("evaluation usage must match the actual turn ledger")


class EvaluationResetResult(Contract):
    action: Literal["reset"]
    request_id: UUID
    sandbox: EvaluationSandbox
    state: VehicleSnapshot


EvaluationResponse = Annotated[EvaluationResult | EvaluationResetResult, Field(discriminator="action")]
