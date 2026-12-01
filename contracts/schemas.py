from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, StringConstraints

from contracts.enums import Decision, EventType, Gear, ModelMode, Permission, TraceStage
from contracts.errors import ErrorDetail

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")]
ModelName = Annotated[str, StringConstraints(min_length=1, max_length=120, pattern=r"^[a-zA-Z0-9_./:-]+$")]
Temperature = Annotated[int, Field(strict=True, ge=16, le=30)]
Nonnegative = Annotated[int, Field(ge=0)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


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


class ToolSpec(Contract):
    name: Identifier
    description: str
    parameters_schema: dict[str, JsonValue]
    required_permission: Permission
    modifies_state: bool
    requires_confirmation: bool = False


class ToolCall(Contract):
    call_id: UUID = Field(default_factory=uuid4)
    name: Identifier
    arguments: dict[str, JsonValue] = Field(default_factory=dict)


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


class ExecutionPlan(Contract):
    calls: list[ToolCall] = Field(default_factory=list, max_length=1)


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


class WebSocketEvent(Contract):
    type: EventType = EventType.VEHICLE_STATE
    timestamp: AwareDatetime = Field(default_factory=utc_now)
    state: VehicleState
