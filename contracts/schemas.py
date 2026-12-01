from datetime import datetime, timezone
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, StrictBool, StringConstraints, model_validator,
)

from contracts.enums import (
    Decision, EventType, Gear, ModelMode, OutcomeStatus, Permission, RequestStatus, ToolDomain, TraceStage,
)
from contracts.errors import ErrorDetail

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")]
ModelName = Annotated[str, StringConstraints(min_length=1, max_length=120, pattern=r"^[a-zA-Z0-9_./:-]+$")]
Temperature = Annotated[int, Field(strict=True, ge=16, le=30)]
FanLevel = Annotated[int, Field(strict=True, ge=0, le=5)]
SeatHeatingLevel = Annotated[int, Field(strict=True, ge=0, le=3)]
MediaVolume = Annotated[int, Field(strict=True, ge=0, le=100)]
Nonnegative = Annotated[int, Field(ge=0)]
StrictNonnegative = Annotated[int, Field(strict=True, ge=0)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
MAX_PLAN_STEPS = 6


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Contract(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, json_schema_serialization_defaults_required=True,
    )


class UIContext(Contract):
    screen: Identifier | None = None
    selected_entity: Identifier | None = None


class AgentRequest(Contract):
    request_id: UUID = Field(default_factory=uuid4)
    session_id: UUID
    message: Text
    ui_context: UIContext | None = None


class VehicleState(Contract):
    speed_kph: float = Field(default=0, ge=0, le=300)
    gear: Gear = Gear.PARK
    battery_percent: int = Field(default=85, ge=0, le=100)
    driver_temperature_c: Temperature = 22
    media_playing: bool = False
    version: Nonnegative = 0
    timestamp: AwareDatetime = Field(default_factory=utc_now)
    passenger_temperature_c: Temperature = 22
    fan_level: FanLevel = 2
    driver_seat_heating_level: SeatHeatingLevel = 0
    ambient_light_on: StrictBool = False
    media_volume: MediaVolume = 30


class ContextSnapshot(Contract):
    temperature_reference: Literal["driver", "passenger"] | None = None
    vehicle_state: VehicleState | None = None


class ToolSpec(Contract):
    name: Identifier
    description: str
    parameters_schema: dict[str, JsonValue]
    required_permission: Permission
    modifies_state: bool
    requires_confirmation: bool = False
    domain: ToolDomain = ToolDomain.VEHICLE


class VehicleStateArguments(Contract):
    """Arguments for get_vehicle_state."""


class TemperatureArguments(Contract):
    """Arguments for set_driver_temperature and set_passenger_temperature."""

    temperature_c: Temperature


class MediaPlaybackArguments(Contract):
    """Arguments for set_media_playback."""

    playing: StrictBool


class FanLevelArguments(Contract):
    """Arguments for set_fan_level."""

    level: FanLevel


class SeatHeatingArguments(Contract):
    """Arguments for set_driver_seat_heating."""

    level: SeatHeatingLevel


class AmbientLightArguments(Contract):
    """Arguments for set_ambient_light."""

    enabled: StrictBool


class MediaVolumeArguments(Contract):
    """Arguments for set_media_volume."""

    volume: MediaVolume


class ToolCall(Contract):
    call_id: UUID = Field(default_factory=uuid4)
    name: Identifier
    arguments: dict[str, JsonValue] = Field(default_factory=dict)
    expected_state_version: StrictNonnegative | None = Field(
        default=None, description="Server-bound version for a relative command.",
    )


class SecurityDecision(Contract):
    decision: Decision
    code: Identifier
    state_version: Nonnegative


class ToolResult(Contract):
    call_id: UUID
    name: Identifier
    success: bool
    decision: SecurityDecision
    state: VehicleState | None = None
    error: ErrorDetail | None = None


class ToolOutcome(Contract):
    call_id: UUID
    tool_name: Identifier | None = None
    status: OutcomeStatus
    result: ToolResult | None = None
    error: ErrorDetail | None = None

    @model_validator(mode="after")
    def check_outcome(self) -> Self:
        if self.status == OutcomeStatus.SKIPPED:
            if self.result is not None or self.error is None or self.error.code != "prior_step_failed":
                raise ValueError("Skipped tools require prior_step_failed and no result")
            return self

        if self.result is not None and (
            self.result.call_id != self.call_id or self.tool_name not in {None, self.result.name}
        ):
            raise ValueError("Tool outcome and result must identify the same call")
        if self.status == OutcomeStatus.SUCCEEDED:
            if self.result is None or not self.result.success or self.error is not None:
                raise ValueError("Successful tools require a successful result and no error")
        elif self.error is None or (self.result is not None and self.result.success):
            raise ValueError("Failed tools require an error and cannot have a successful result")
        return self


class ExecutionPlan(Contract):
    calls: list[ToolCall] = Field(
        default_factory=list, max_length=MAX_PLAN_STEPS,
        description="Calls in execution order. Each call_id must be unique within the plan.",
    )

    @model_validator(mode="after")
    def check_call_ids(self) -> Self:
        if len({call.call_id for call in self.calls}) != len(self.calls):
            raise ValueError("Execution plan call_id values must be unique")
        return self


class Confirmation(Contract):
    confirmation_id: UUID = Field(default_factory=uuid4)
    request_id: UUID
    session_id: UUID
    call_id: UUID
    state_version: Nonnegative
    expires_at: AwareDatetime


class ModelRequest(Contract):
    request_id: UUID
    session_id: UUID
    message: Text
    tools: list[ToolSpec]
    ui_context: UIContext | None = None
    context: ContextSnapshot | None = None


class ModelResponse(Contract):
    model_name: ModelName
    mode: ModelMode
    plan: ExecutionPlan
    prompt_tokens: Nonnegative | None = None
    completion_tokens: Nonnegative | None = None


class AgentResponse(Contract):
    request_id: UUID
    session_id: UUID
    success: bool
    message: str
    model: ModelMode
    timestamp: AwareDatetime = Field(default_factory=utc_now)
    tool_result: ToolResult | None = None
    error: ErrorDetail | None = None
    status: RequestStatus | None = None
    outcomes: list[ToolOutcome] = Field(default_factory=list, max_length=MAX_PLAN_STEPS)

    @model_validator(mode="after")
    def check_status(self) -> Self:
        if self.status is None:
            return self
        if self.success != (self.status == RequestStatus.SUCCESS):
            raise ValueError("success must agree with the request status")
        if not self.outcomes:
            if self.status not in {RequestStatus.FAILED, RequestStatus.CLARIFY} or self.error is None or self.tool_result:
                raise ValueError("Responses without outcomes must report a request error or clarification")
            return self

        first_failure = next(
            (index for index, outcome in enumerate(self.outcomes) if outcome.status != OutcomeStatus.SUCCEEDED),
            None,
        )
        if first_failure is None:
            expected_status = RequestStatus.SUCCESS
            last_attempt = self.outcomes[-1]
        else:
            last_attempt = self.outcomes[first_failure]
            if last_attempt.status != OutcomeStatus.FAILED or any(
                outcome.status != OutcomeStatus.SKIPPED for outcome in self.outcomes[first_failure + 1:]
            ):
                raise ValueError("Only skipped steps may follow the first failed tool")
            expected_status = RequestStatus.PARTIAL if first_failure else RequestStatus.FAILED
        if self.status != expected_status or self.tool_result != last_attempt.result or self.error != last_attempt.error:
            raise ValueError("Request status, tool_result and error must reflect the actual outcomes")
        return self


class TraceEvent(Contract):
    request_id: UUID
    session_id: UUID
    timestamp: AwareDatetime = Field(default_factory=utc_now)
    stage: TraceStage
    model_name: ModelName
    mode: ModelMode
    duration_ms: float = Field(ge=0)
    success: bool
    tool_name: Identifier | None = None
    decision: Decision | None = None
    error_code: Identifier | None = None
    prompt_tokens: Nonnegative | None = None
    completion_tokens: Nonnegative | None = None
    call_id: UUID | None = None
    step_index: StrictNonnegative | None = Field(default=None, description="Zero-based plan step index.")


class WebSocketEvent(Contract):
    type: EventType = EventType.VEHICLE_STATE
    timestamp: AwareDatetime = Field(default_factory=utc_now)
    state: VehicleState
