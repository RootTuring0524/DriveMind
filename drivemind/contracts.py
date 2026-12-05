"""Shared V3 wire models for the product and evaluation adapter."""

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


class Wire(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Mode(StrEnum):
    DEV = "dev"
    LIVE = "live"
    CONTEST = "contest"


class Domain(StrEnum):
    VEHICLE = "vehicle"
    WEATHER = "weather"
    MUSIC = "music"
    NAVIGATION = "navigation"
    DINING = "dining"
    ENERGY = "energy"
    CINEMA = "cinema"
    PARKING = "parking"
    TRIP = "trip"
    MANUAL = "manual"


BASE_DOMAINS = frozenset((Domain.VEHICLE, Domain.WEATHER, Domain.MUSIC))

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
WeatherCondition = Literal["rain", "clear", "cloudy", "snow", "unknown"]


class ViewReference(Wire):
    view_id: UUID
    revision: int = Field(ge=1, strict=True)
    visible_ids: tuple[Identifier, ...] = Field(max_length=100)
    selected_id: Identifier | None = None


class TurnRequest(Wire):
    query: str = Field(min_length=1, max_length=1000)
    session_id: UUID | None = None
    speaker: Literal["driver", "passenger"] = "driver"
    input_source: Literal["text", "transcript"] = "text"
    ui: ViewReference | None = None


class Condition(Wire):
    step_id: Identifier
    is_weather: Literal["rain", "clear", "cloudy", "snow"]
    negate: bool = False


class Step(Wire):
    id: Identifier
    tool: Identifier
    arguments: dict[str, object]
    requires: tuple[Identifier, ...] = Field(default=(), max_length=8)
    condition: Condition | None = None


class Plan(Wire):
    steps: tuple[Step, ...] = Field(default=(), max_length=8)
    message: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def check_order(self):
        earlier = {}
        for step in self.steps:
            if step.id in earlier or any(key not in earlier for key in step.requires):
                raise ValueError("Each step needs a unique ID and can only require earlier steps.")
            if step.condition and earlier.get(step.condition.step_id) != "weather_lookup":
                raise ValueError("A condition must reference an earlier weather step.")
            earlier[step.id] = step.tool
        return self


class Vehicle(Wire):
    revision: int = 0
    temperature_c: int = Field(default=22, ge=16, le=30, strict=True)
    volume: int = Field(default=30, ge=0, le=100, strict=True)
    climate: Literal["comfort", "fan", "dry"] = "comfort"
    playing: bool = False


class Operation(Wire):
    turn_id: UUID
    step_id: Identifier
    tool: Identifier
    speaker: Literal["driver", "passenger"]
    before: Vehicle
    after: Vehicle


class ToolResult(Wire):
    source: Literal["simulator", "mock", "real", "cache"]
    title: str
    text: str
    weather: WeatherCondition | None = None
    degraded: bool = False
    detail: str | None = None


class Outcome(Wire):
    step_id: Identifier
    tool: Identifier
    arguments: dict[str, object]
    status: Literal["succeeded", "failed", "skipped"]
    invoked: bool = False
    injected: bool = False
    code: str | None = None
    result: ToolResult | None = None


class Usage(Wire):
    input_tokens: int | None = None
    output_tokens: int | None = None
    llm_calls: int = 0
    model_attempts: int = 0


class ResultView(Wire):
    view_id: UUID
    revision: int = Field(ge=1)
    cards: dict[Identifier, ToolResult]


class TurnResult(Wire):
    turn_id: UUID
    session_id: UUID
    mode: Mode
    path: Literal["fast", "slow", "fallback"]
    status: Literal["success", "partial", "failed", "clarify"]
    reply: str
    speech: str
    vehicle: Vehicle
    outcomes: tuple[Outcome, ...]
    actual_calls: tuple[Outcome, ...]
    operations: tuple[Operation, ...]
    view: ResultView | None = None
    error: str | None = None
    usage: Usage
    latency_ms: float


class Fault(Wire):
    kind: Literal["tool_failure", "model_timeout", "model_error"]
    tool: Identifier | None = None

    @model_validator(mode="after")
    def check_target(self):
        if (self.kind == "tool_failure") != (self.tool is not None):
            raise ValueError("tool_failure requires a tool; model faults do not accept a tool.")
        return self
