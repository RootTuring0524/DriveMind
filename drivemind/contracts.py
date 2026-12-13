"""Shared V3 wire models for the product and evaluation adapter."""

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, FiniteFloat, StrictBool, StrictInt, StrictStr, StringConstraints, model_validator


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
ViewEntryId = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,64}(\.[a-zA-Z0-9_-]{1,64})?$")]
Source = Literal["simulator", "mock", "real", "cache"]
WeatherCondition = Literal["rain", "clear", "cloudy", "snow", "unknown"]


class ViewSelection(Wire):
    visible_ids: tuple[ViewEntryId, ...] = Field(max_length=800)
    selected_id: ViewEntryId | None = None


class ViewReference(ViewSelection):
    view_id: UUID
    revision: int = Field(ge=1, strict=True)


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
    message_kind: Literal["answer", "clarification"] | None = None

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


class CabinControls(Wire):
    passenger_temperature_c: int | None = Field(default=None, ge=16, le=30, strict=True)
    climate_on: StrictBool | None = None
    fan_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    circulation: Literal["fresh", "recirculate", "auto"] | None = None
    driver_heat_level: int | None = Field(default=None, ge=0, le=3, strict=True)
    passenger_heat_level: int | None = Field(default=None, ge=0, le=3, strict=True)
    driver_vent_level: int | None = Field(default=None, ge=0, le=3, strict=True)
    passenger_vent_level: int | None = Field(default=None, ge=0, le=3, strict=True)
    driver_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    passenger_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    rear_left_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    rear_right_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    ambient_light_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    ambient_color: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")] | None = None


ControlField = Literal[
    "temperature_c",
    "volume",
    "climate",
    "playing",
    "cabin.passenger_temperature_c",
    "cabin.climate_on",
    "cabin.fan_pct",
    "cabin.circulation",
    "cabin.driver_heat_level",
    "cabin.passenger_heat_level",
    "cabin.driver_vent_level",
    "cabin.passenger_vent_level",
    "cabin.driver_window_pct",
    "cabin.passenger_window_pct",
    "cabin.rear_left_window_pct",
    "cabin.rear_right_window_pct",
    "cabin.ambient_light_pct",
    "cabin.ambient_color",
]


class Vehicle(Wire):
    revision: int = 0
    temperature_c: int = Field(default=22, ge=16, le=30, strict=True)
    volume: int = Field(default=30, ge=0, le=100, strict=True)
    climate: Literal["comfort", "fan", "dry"] = "comfort"
    playing: bool = False
    cabin: CabinControls | None = Field(default=None, exclude_if=lambda value: value is None)


    def control_value(self, field: ControlField):
        prefix, dot, name = field.partition(".")
        if not dot:
            return getattr(self, prefix)
        return getattr(self.cabin, name) if self.cabin else None

    def control_patch(self, changes: dict[ControlField, object]) -> dict[str, object]:
        cabin = {field.removeprefix("cabin."): value for field, value in changes.items() if field.startswith("cabin.")}
        top = {field: value for field, value in changes.items() if not field.startswith("cabin.")}
        if cabin:
            existing = self.cabin.model_dump() if self.cabin else {}
            value = CabinControls.model_validate(existing | cabin)
            top["cabin"] = value if any(field is not None for field in value.model_dump().values()) else None
        return top


class Operation(Wire):
    turn_id: UUID
    step_id: Identifier
    tool: Identifier
    speaker: Literal["driver", "passenger"]
    before: Vehicle
    after: Vehicle


class Coordinate(Wire):
    longitude: float = Field(ge=-180, le=180, strict=True)
    latitude: float = Field(ge=-90, le=90, strict=True)


class Location(Coordinate):
    crs: Literal["wgs84", "gcj02"]


class RouteGeometry(Wire):
    crs: Literal["wgs84", "gcj02"]
    points: tuple[Coordinate, ...] = Field(min_length=2, max_length=5000)


AttributeValue = StrictStr | StrictInt | Annotated[FiniteFloat, Field(strict=True)] | StrictBool | None


class Provenance(Wire):
    kind: Literal["real", "simulated", "estimated", "cached", "unavailable"]
    provider: Identifier | None = None
    observed_at: AwareDatetime | None = None
    valid_until: AwareDatetime | None = None
    degraded: StrictBool = False
    unknowns: tuple[Identifier, ...] = Field(default=(), max_length=32)

    @model_validator(mode="after")
    def time_order(self):
        if self.valid_until is not None and (self.observed_at is None or self.valid_until <= self.observed_at):
            raise ValueError("valid_until requires an earlier observed_at")
        if len(set(self.unknowns)) != len(self.unknowns):
            raise ValueError("Duplicate unknown field")
        return self


class Item(Wire):
    id: Identifier
    label: str = Field(min_length=1, max_length=120)
    source: Source
    provider: Identifier
    provenance: Provenance | None = Field(default=None, exclude_if=lambda value: value is None)
    attributes: dict[Identifier, AttributeValue] = Field(default_factory=dict, max_length=24)


    @model_validator(mode="after")
    def consistent_source(self):
        legacy = {"real": "real", "mock": "simulated", "simulator": "simulated", "cache": "cached"}
        if self.provenance:
            if self.provenance.kind != legacy[self.source]:
                raise ValueError("Item provenance contradicts source")
            if any(self.attributes.get(name) is not None for name in self.provenance.unknowns):
                raise ValueError("An unknown attribute cannot have a value")
        return self


class ListItem(Item):
    kind: Literal["item"]


class PlaceItem(Item):
    kind: Literal["poi", "dining"]
    location: Location
    address: str | None = Field(default=None, max_length=240)


class RouteItem(Item):
    kind: Literal["route"]
    geometry: RouteGeometry
    distance_m: int = Field(ge=0, strict=True)
    duration_s: int = Field(ge=0, strict=True)


class SeatItem(Item):
    kind: Literal["seat"]
    row: str = Field(min_length=1, max_length=16)
    number: int = Field(ge=1, strict=True)
    available: bool = Field(strict=True)


BusinessItem = Annotated[ListItem | PlaceItem | RouteItem | SeatItem, Field(discriminator="kind")]


class BusinessData(Wire):
    items: tuple[BusinessItem, ...] = Field(max_length=100)

    @model_validator(mode="after")
    def unique_item_ids(self):
        if len({item.id for item in self.items}) != len(self.items):
            raise ValueError("Business item IDs must be unique in the result.")
        return self


class ToolResult(Wire):
    temperature_c: int | None = Field(default=None, strict=True, ge=16, le=30, exclude_if=lambda v: v is None)
    source: Source
    title: str
    text: str
    provenance: Provenance | None = Field(default=None, exclude_if=lambda value: value is None)
    weather: WeatherCondition | None = None
    degraded: bool = False
    detail: str | None = None
    data: BusinessData | None = None


    @model_validator(mode="after")
    def consistent_source(self):
        legacy = {"real": "real", "mock": "simulated", "simulator": "simulated", "cache": "cached"}
        if self.provenance and (self.provenance.kind != legacy[self.source]
                                or self.provenance.degraded != self.degraded):
            raise ValueError("Tool result provenance contradicts source or degraded flag")
        if self.provenance and "weather" in self.provenance.unknowns and self.weather not in (None, "unknown"):
            raise ValueError("Unknown weather cannot have a value")
        return self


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


class ViewEntry(Wire):
    id: ViewEntryId
    label: str
    source: Source
    item: BusinessItem | None = None


class ResultView(Wire):
    view_id: UUID
    revision: int = Field(ge=1)
    cards: dict[Identifier, ToolResult]

    def entries(self) -> dict[str, ViewEntry]:
        entries = {}
        for step_id, card in self.cards.items():
            if card.data is None:
                entries[step_id] = ViewEntry(id=step_id, label=card.title, source=card.source)
                continue
            for item in card.data.items:
                entry_id = f"{step_id}.{item.id}"
                entries[entry_id] = ViewEntry(id=entry_id, label=item.label, source=item.source, item=item)
        return entries


class ConditionEvidence(Wire):
    condition: Condition
    city: str
    observed_weather: WeatherCondition
    source: Source
    satisfied: Literal[True] = True


class TurnConfirmation(Wire):
    confirmation_id: UUID
    session_id: UUID
    turn_id: UUID
    speaker: Literal["driver", "passenger"]
    step_id: Identifier
    tool: Identifier
    target: Literal["driver_temperature", "cabin_volume", "cabin_climate", "cabin_media", "cabin_control"]
    arguments: dict[str, AttributeValue]
    final_value: AttributeValue
    impact: str
    vehicle_revision: int
    expires_at: AwareDatetime
    permission: Literal["explicit_confirmation"] = "explicit_confirmation"
    requires: tuple[Identifier, ...]
    condition: ConditionEvidence | None = None


class TurnResult(Wire):
    turn_id: UUID
    session_id: UUID
    mode: Mode
    path: Literal["fast", "slow", "fallback", "ui"]
    status: Literal["success", "partial", "failed", "clarify"]
    reply: str
    speech: str
    vehicle: Vehicle
    outcomes: tuple[Outcome, ...]
    actual_calls: tuple[Outcome, ...]
    operations: tuple[Operation, ...]
    view: ResultView | None = None
    ui_target: ViewEntry | None = None
    error: str | None = None
    usage: Usage
    latency_ms: float
    confirmation: TurnConfirmation | None = Field(default=None, exclude_if=lambda value: value is None)
    snapshot_cursor: int | None = Field(default=None, exclude_if=lambda value: value is None)


class Fault(Wire):
    kind: Literal["tool_failure", "model_timeout", "model_error"]
    tool: Identifier | None = None

    @model_validator(mode="after")
    def check_target(self):
        if (self.kind == "tool_failure") != (self.tool is not None):
            raise ValueError("tool_failure requires a tool; model faults do not accept a tool.")
        return self


class MapConfig(Wire):
    status: Literal["available", "unavailable"]
    provider: Literal["amap"] = "amap"
    js_key: str | None = None
    security_service_url: str | None = None


class SpeechRequest(Wire):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class SpeechTranscript(Wire):
    status: Literal["ok"] = "ok"
    provider: Literal["bailian"] = "bailian"
    transcript: str


class SpeechUnavailable(Wire):
    status: Literal["unavailable"] = "unavailable"
    provider: Literal["bailian"] = "bailian"
    reason: Literal[
        "not_configured", "request_too_large", "unsupported_format", "service_unavailable",
        "service_timeout", "cross_origin",
    ]
