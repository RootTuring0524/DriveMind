from dataclasses import dataclass
from enum import StrEnum
from functools import reduce
from operator import or_
from types import MappingProxyType
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, JsonValue, StrictBool, create_model, model_validator

from contracts.schemas import (
    AmbientLightArguments, Contract, FanLevelArguments, Identifier, MediaPlaybackArguments,
    MediaVolumeArguments, SeatHeatingArguments, StrictNonnegative, TemperatureArguments, Text,
    VehicleStateArguments,
)
from contracts.v2.core import DomainId, DomainProfile, ErrorCode, ErrorDetail, FalseFlag, TrueFlag
from contracts.v2.music import MusicAction, MusicDispatch
from contracts.v2.places import LocationSelector, PlaceResolution, ResolvePlaceArguments, RouteArguments, RouteOptions
from contracts.v2.results import BusinessResult, PlaceCategory, ResultList, SimulationReceipt, VehicleResult, WeatherCondition
from contracts.v2.vehicle import VehicleCursor

MAX_PLAN_STEPS = 10
MAX_CALL_ATTEMPTS = MAX_PLAN_STEPS
MAX_DEADLINE_MS = 60_000


class Permission(StrEnum):
    VEHICLE_READ = "vehicle:read"
    VEHICLE_CONTROL = "vehicle:control"
    INFORMATION_READ = "information:read"
    MUSIC_READ = "music:read"
    MUSIC_PREVIEW = "music:preview"
    MUSIC_CONTROL = "music:control"
    NAVIGATION_READ = "navigation:read"
    ENERGY_READ = "energy:read"
    PARKING_READ = "parking:read"
    SCHEDULE_READ = "schedule:read"
    COMMUNICATION_SIMULATE = "communication:simulate"
    TICKETING_SIMULATE = "ticketing:simulate"
    DIAGNOSTICS_READ = "diagnostics:read"


class SideEffect(StrEnum):
    NONE = "none"
    VEHICLE_WRITE = "vehicle_write"
    MEDIA_CONTROL = "media_control"
    LOCAL_SIMULATION = "local_simulation"


class NetworkPolicy(StrEnum):
    NONE = "none"
    AUTHORIZED_LIVE = "authorized_live"


class Availability(StrEnum):
    EXISTING_SIMULATOR = "existing_simulator"
    STEP2_PROPOSED = "step2_proposed"
    AUTHORIZATION_PENDING = "authorization_pending"
    FUTURE = "future"


class RelativeTemperatureArguments(Contract):
    delta_c: Annotated[int, Field(strict=True, ge=-14, le=14)]

    @model_validator(mode="after")
    def check_delta(self) -> Self:
        if self.delta_c == 0:
            raise ValueError("a relative temperature change must have a nonzero delta")
        return self


class SwitchArguments(Contract):
    enabled: StrictBool


class WindowArguments(Contract):
    open_percent: Annotated[int, Field(strict=True, ge=0, le=100)]


class LocationArguments(Contract):
    location: LocationSelector


class PlaceSearchArguments(Contract):
    location: LocationSelector
    category: Literal[PlaceCategory.FOOD, PlaceCategory.SHOP, PlaceCategory.HOSPITAL]
    radius_m: Annotated[int, Field(strict=True, ge=50, le=20_000)] = 3000
    limit: Annotated[int, Field(strict=True, ge=1, le=20)] = 5


class SearchArguments(Contract):
    query: Text
    limit: Annotated[int, Field(strict=True, ge=1, le=20)] = 5


class EntityArguments(Contract):
    entity_id: Identifier


class EnergySearchArguments(Contract):
    location: LocationSelector
    category: Literal[PlaceCategory.FUEL, PlaceCategory.CHARGING]
    sort: Literal["distance", "eta"]
    limit: Annotated[int, Field(strict=True, ge=1, le=20)] = 5


class ParkingSearchArguments(Contract):
    location: LocationSelector
    sort: Literal["distance", "price"]
    limit: Annotated[int, Field(strict=True, ge=1, le=20)] = 5


class ScheduleArguments(Contract):
    start_at: AwareDatetime
    end_at: AwareDatetime

    @model_validator(mode="after")
    def check_interval(self) -> Self:
        if self.end_at <= self.start_at:
            raise ValueError("schedule interval requires start_at < end_at")
        return self


class CommunicationArguments(Contract):
    entity_id: Identifier
    operation: Literal["call", "message"]
    message: Text | None = None

    @model_validator(mode="after")
    def check_message(self) -> Self:
        if (self.operation == "message") != (self.message is not None):
            raise ValueError("only a simulated message requires message text")
        return self


class QuoteArguments(Contract):
    entity_id: Identifier
    seats: Annotated[int, Field(strict=True, ge=1, le=10)]


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    domain: DomainId
    arguments: object
    result_kind: str
    permission: Permission
    availability: Availability
    side_effect: SideEffect = SideEffect.NONE
    network: NetworkPolicy = NetworkPolicy.NONE
    item_kind: str | None = None
    operation: str | None = None
    switch_field: str | None = None


D = DomainId
P = Permission
A = Availability
S = SideEffect
N = NetworkPolicy
TEMPERATURE_ARGUMENTS = TemperatureArguments | RelativeTemperatureArguments

CATALOG = MappingProxyType({
    "get_vehicle_state": ToolDefinition(D.VEHICLE, VehicleStateArguments, "vehicle", P.VEHICLE_READ, A.EXISTING_SIMULATOR),
    "set_driver_temperature": ToolDefinition(
        D.VEHICLE, TEMPERATURE_ARGUMENTS, "vehicle", P.VEHICLE_CONTROL, A.EXISTING_SIMULATOR, S.VEHICLE_WRITE,
    ),
    "set_passenger_temperature": ToolDefinition(
        D.VEHICLE, TEMPERATURE_ARGUMENTS, "vehicle", P.VEHICLE_CONTROL, A.EXISTING_SIMULATOR, S.VEHICLE_WRITE,
    ),
    "set_media_playback": ToolDefinition(
        D.VEHICLE, MediaPlaybackArguments, "vehicle", P.VEHICLE_CONTROL, A.EXISTING_SIMULATOR, S.VEHICLE_WRITE,
    ),
    "set_fan_level": ToolDefinition(
        D.VEHICLE, FanLevelArguments, "vehicle", P.VEHICLE_CONTROL, A.EXISTING_SIMULATOR, S.VEHICLE_WRITE,
    ),
    "set_driver_seat_heating": ToolDefinition(
        D.VEHICLE, SeatHeatingArguments, "vehicle", P.VEHICLE_CONTROL, A.EXISTING_SIMULATOR, S.VEHICLE_WRITE,
    ),
    "set_ambient_light": ToolDefinition(
        D.VEHICLE, AmbientLightArguments, "vehicle", P.VEHICLE_CONTROL, A.EXISTING_SIMULATOR, S.VEHICLE_WRITE,
    ),
    "set_media_volume": ToolDefinition(
        D.VEHICLE, MediaVolumeArguments, "vehicle", P.VEHICLE_CONTROL, A.EXISTING_SIMULATOR, S.VEHICLE_WRITE,
    ),
    "set_air_conditioning": ToolDefinition(
        D.VEHICLE, SwitchArguments, "vehicle", P.VEHICLE_CONTROL, A.STEP2_PROPOSED, S.VEHICLE_WRITE,
        switch_field="air_conditioning_on",
    ),
    "set_dehumidification": ToolDefinition(
        D.VEHICLE, SwitchArguments, "vehicle", P.VEHICLE_CONTROL, A.STEP2_PROPOSED, S.VEHICLE_WRITE,
        switch_field="dehumidification_on",
    ),
    "set_defog": ToolDefinition(
        D.VEHICLE, SwitchArguments, "vehicle", P.VEHICLE_CONTROL, A.STEP2_PROPOSED, S.VEHICLE_WRITE,
        switch_field="defog_on",
    ),
    "set_window": ToolDefinition(
        D.VEHICLE, WindowArguments, "vehicle", P.VEHICLE_CONTROL, A.FUTURE, S.VEHICLE_WRITE,
    ),
    "get_weather": ToolDefinition(
        D.INFORMATION, LocationArguments, "weather", P.INFORMATION_READ, A.STEP2_PROPOSED, network=N.AUTHORIZED_LIVE,
    ),
    "find_places": ToolDefinition(
        D.INFORMATION, PlaceSearchArguments, "list", P.INFORMATION_READ, A.STEP2_PROPOSED,
        network=N.AUTHORIZED_LIVE, item_kind="place",
    ),
    "find_songs": ToolDefinition(
        D.ENTERTAINMENT, SearchArguments, "list", P.MUSIC_READ, A.STEP2_PROPOSED, item_kind="song",
    ),
    "find_playlists": ToolDefinition(
        D.ENTERTAINMENT, SearchArguments, "list", P.MUSIC_READ, A.STEP2_PROPOSED, item_kind="playlist",
    ),
    "preview_song": ToolDefinition(
        D.ENTERTAINMENT, EntityArguments, "simulation", P.MUSIC_PREVIEW, A.AUTHORIZATION_PENDING,
        S.LOCAL_SIMULATION, operation="music_preview",
    ),
    "get_music_state": ToolDefinition(
        D.ENTERTAINMENT, VehicleStateArguments, "music_state", P.MUSIC_READ, A.STEP2_PROPOSED,
    ),
    "control_music": ToolDefinition(
        D.ENTERTAINMENT, MusicAction, "music_dispatch", P.MUSIC_CONTROL, A.STEP2_PROPOSED, S.MEDIA_CONTROL,
    ),
    "resolve_place": ToolDefinition(
        D.NAVIGATION, ResolvePlaceArguments, "place_resolution", P.NAVIGATION_READ, A.STEP2_PROPOSED, network=N.AUTHORIZED_LIVE,
    ),
    "plan_route": ToolDefinition(
        D.NAVIGATION, RouteArguments, "route_options", P.NAVIGATION_READ, A.STEP2_PROPOSED, network=N.AUTHORIZED_LIVE,
    ),
    "find_energy_stations": ToolDefinition(
        D.ENERGY, EnergySearchArguments, "list", P.ENERGY_READ, A.STEP2_PROPOSED,
        network=N.AUTHORIZED_LIVE, item_kind="place",
    ),
    "find_parking": ToolDefinition(
        D.PARKING, ParkingSearchArguments, "list", P.PARKING_READ, A.FUTURE,
        network=N.AUTHORIZED_LIVE, item_kind="place",
    ),
    "list_schedule": ToolDefinition(
        D.SCHEDULE, ScheduleArguments, "list", P.SCHEDULE_READ, A.FUTURE, item_kind="schedule",
    ),
    "find_contacts": ToolDefinition(
        D.COMMUNICATION, SearchArguments, "list", P.COMMUNICATION_SIMULATE, A.FUTURE, item_kind="contact",
    ),
    "simulate_communication": ToolDefinition(
        D.COMMUNICATION, CommunicationArguments, "simulation", P.COMMUNICATION_SIMULATE, A.FUTURE, S.LOCAL_SIMULATION,
    ),
    "find_tickets": ToolDefinition(
        D.TICKETING, SearchArguments, "list", P.TICKETING_SIMULATE, A.FUTURE, item_kind="ticket",
    ),
    "quote_tickets": ToolDefinition(
        D.TICKETING, QuoteArguments, "simulation", P.TICKETING_SIMULATE, A.FUTURE,
        S.LOCAL_SIMULATION, operation="ticket_quote",
    ),
    "list_diagnostics": ToolDefinition(
        D.DIAGNOSTICS, VehicleStateArguments, "list", P.DIAGNOSTICS_READ, A.FUTURE, item_kind="diagnostic",
    ),
})


class ToolSpec(Contract):
    tool_id: Identifier
    domain_id: DomainId
    description: Text
    parameters_schema: dict[str, JsonValue]
    result_schema: dict[str, JsonValue]
    required_permission: Permission
    side_effect: SideEffect
    network: NetworkPolicy
    availability: Availability

    @model_validator(mode="after")
    def check_catalog_policy(self) -> Self:
        definition = CATALOG.get(self.tool_id)
        if definition is None or (
            self.domain_id, self.required_permission, self.side_effect, self.network, self.availability
        ) != (definition.domain, definition.permission, definition.side_effect, definition.network, definition.availability):
            raise ValueError("tool security metadata must match the trusted catalog")
        return self


class _CallEnvelope(Contract):
    call_id: UUID


def _proposed_calls() -> dict[str, type[_CallEnvelope]]:
    # Each fixed catalog entry gets its own closed parameters schema in JSON Schema and TypeScript.
    return {
        tool_id: create_model(
            "".join(word.capitalize() for word in tool_id.split("_")) + "Call",
            __base__=_CallEnvelope, __module__=__name__,
            name=(Literal[tool_id], ...), arguments=(definition.arguments, ...),
        )
        for tool_id, definition in CATALOG.items()
    }


PROPOSED_CALL_MODELS = MappingProxyType(_proposed_calls())
ToolCall = Annotated[reduce(or_, PROPOSED_CALL_MODELS.values()), Field(discriminator="name")]


class AuthorizedCall(Contract):
    """Internal execution envelope. Authority and versions come from the server."""

    proposal: ToolCall
    permissions: frozenset[Permission]
    expected_vehicle: VehicleCursor | None = None

    @model_validator(mode="after")
    def check_server_binding(self) -> Self:
        definition = CATALOG[self.proposal.name]
        if definition.permission not in self.permissions:
            raise ValueError("the server grant does not authorize the tool")
        if self.expected_vehicle is not None and definition.side_effect != SideEffect.VEHICLE_WRITE:
            raise ValueError("only vehicle writes accept a server-bound state version")
        if isinstance(self.proposal.arguments, RelativeTemperatureArguments) and self.expected_vehicle is None:
            raise ValueError("relative temperature writes require a server-bound state version and stream")
        return self


class WeatherConditionPredicate(Contract):
    kind: Literal["weather_condition"]
    source_call_id: UUID
    operator: Literal["eq", "ne"]
    value: Literal["clear", "cloudy", "rain", "snow", "fog"]


class WeatherTemperaturePredicate(Contract):
    kind: Literal["weather_temperature_c"]
    source_call_id: UUID
    operator: Literal["lt", "lte", "eq", "gte", "gt"]
    value: Annotated[int, Field(strict=True, ge=-100, le=80)]


Condition = Annotated[WeatherConditionPredicate | WeatherTemperaturePredicate, Field(discriminator="kind")]


class PlanStep(Contract):
    call: ToolCall
    depends_on: tuple[UUID, ...] = Field(default=(), max_length=MAX_PLAN_STEPS - 1)
    condition: Condition | None = None


class ExecutionBudget(Contract):
    max_steps: Annotated[int, Field(strict=True, ge=1, le=MAX_PLAN_STEPS)]
    max_tool_calls: Annotated[int, Field(strict=True, ge=1, le=MAX_CALL_ATTEMPTS)]
    deadline_ms: Annotated[int, Field(strict=True, ge=1, le=MAX_DEADLINE_MS)]


class ExecutionPlan(Contract):
    """Validate the complete graph before executing any step."""

    steps: tuple[PlanStep, ...] = Field(max_length=MAX_PLAN_STEPS)

    @model_validator(mode="after")
    def check_dependencies(self) -> Self:
        earlier = {}
        for step in self.steps:
            call_id = step.call.call_id
            if call_id in earlier:
                raise ValueError("plan call IDs must be unique")
            if len(set(step.depends_on)) != len(step.depends_on) or not set(step.depends_on) <= earlier.keys():
                raise ValueError("dependencies must be unique and refer to earlier plan steps")
            if step.condition is not None:
                source_id = step.condition.source_call_id
                if source_id not in step.depends_on or earlier[source_id] != "get_weather":
                    raise ValueError("weather predicates require an earlier weather dependency")
            earlier[call_id] = step.call.name
        return self

    def validate_for(self, domain_profile: DomainProfile, budget: ExecutionBudget) -> None:
        if len(self.steps) > min(budget.max_steps, budget.max_tool_calls):
            raise ValueError("plan exceeds the server's execution budget")
        if any(CATALOG[step.call.name].domain not in domain_profile.domains for step in self.steps):
            raise ValueError("plan contains a tool outside the server's domain profile")


class ToolSucceeded(Contract):
    status: Literal["succeeded"]
    attempted: TrueFlag
    call_id: UUID
    result: BusinessResult


class ToolFailed(Contract):
    status: Literal["failed"]
    attempted: TrueFlag
    call_id: UUID
    error: ErrorDetail
    write_effect: Literal["none", "unknown"]


class ToolDenied(Contract):
    status: Literal["denied"]
    attempted: FalseFlag
    call_id: UUID
    error: ErrorDetail

    @model_validator(mode="after")
    def check_policy_error(self) -> Self:
        if self.error.code not in {
            ErrorCode.PERMISSION_DENIED, ErrorCode.CONFIRMATION_REQUIRED, ErrorCode.STATE_VERSION_CONFLICT,
        }:
            raise ValueError("denial requires a security decision error")
        return self


class ToolSkipped(Contract):
    status: Literal["condition_false", "dependency_failed"]
    attempted: FalseFlag
    call_id: UUID


ToolOutcome = Annotated[ToolSucceeded | ToolFailed | ToolDenied | ToolSkipped, Field(discriminator="status")]


class ExecutionReport(Contract):
    plan: ExecutionPlan
    outcomes: tuple[ToolOutcome, ...] = Field(max_length=MAX_PLAN_STEPS)

    @model_validator(mode="after")
    def check_sequence(self) -> Self:
        if tuple(step.call.call_id for step in self.plan.steps) != tuple(outcome.call_id for outcome in self.outcomes):
            raise ValueError("outcomes must cover the plan in order")
        stopped = False
        prior = {}
        for step, outcome in zip(self.plan.steps, self.outcomes, strict=True):
            definition = CATALOG[step.call.name]
            dependency_failed = any(self._unusable_dependency(prior[call_id]) for call_id in step.depends_on)
            if isinstance(step.condition, WeatherConditionPredicate) and not dependency_failed:
                source = prior[step.condition.source_call_id]
                dependency_failed = source.result.condition == WeatherCondition.UNKNOWN
            if stopped or dependency_failed:
                if outcome.status != "dependency_failed":
                    raise ValueError("steps after failure or with a failed prerequisite must be skipped")
            elif outcome.status == "dependency_failed":
                raise ValueError("a dependency skip needs a failed or skipped prerequisite")
            elif outcome.status == "condition_false" and step.condition is None:
                raise ValueError("condition_false requires a predicate")
            if step.condition is not None and not (stopped or dependency_failed):
                self._check_predicate(step.condition, prior[step.condition.source_call_id], outcome)
            if isinstance(outcome, ToolSucceeded):
                self._check_result(definition, outcome.result, step.call)
            if isinstance(outcome, ToolFailed):
                unknown_write = outcome.write_effect == "unknown"
                if unknown_write != (outcome.error.code == ErrorCode.WRITE_OUTCOME_UNKNOWN) or (
                    unknown_write and definition.side_effect not in {SideEffect.VEHICLE_WRITE, SideEffect.MEDIA_CONTROL}
                ):
                    raise ValueError("unknown write effect is valid only for vehicle writes or media control with the matching error")
            stopped = stopped or outcome.status in {"failed", "denied"}
            prior[outcome.call_id] = outcome
        return self

    @staticmethod
    def _unusable_dependency(outcome: ToolOutcome) -> bool:
        return not isinstance(outcome, ToolSucceeded) or (
            isinstance(outcome.result, PlaceResolution) and outcome.result.status != "resolved"
        )

    @staticmethod
    def _check_predicate(condition: Condition, source: ToolSucceeded, outcome: ToolOutcome) -> None:
        weather = source.result
        if condition.kind == "weather_condition":
            matches = (weather.condition == condition.value) == (condition.operator == "eq")
        else:
            temperature = weather.temperature_c
            matches = {
                "lt": temperature < condition.value, "lte": temperature <= condition.value,
                "eq": temperature == condition.value, "gte": temperature >= condition.value,
                "gt": temperature > condition.value,
            }[condition.operator]
        if matches == (outcome.status == "condition_false"):
            raise ValueError("outcome must agree with the typed condition and its observation")

    @staticmethod
    def _check_result(definition: ToolDefinition, result: BusinessResult, call: ToolCall) -> None:
        if result.kind != definition.result_kind:
            raise ValueError("result kind must match the catalog")
        if isinstance(result, VehicleResult) and definition.switch_field is not None:
            if getattr(result.state, definition.switch_field) != call.arguments.enabled:
                raise ValueError("authoritative state must reflect the requested climate switch")
        if isinstance(result, MusicDispatch) and result.command != call.arguments:
            raise ValueError("dispatched music command must match the proposed action")
        if isinstance(result, RouteOptions) and len(result.routes) > call.arguments.max_routes:
            raise ValueError("route result exceeds the requested number of alternatives")
        if isinstance(result, ResultList):
            if any(item.kind != definition.item_kind for item in result.items):
                raise ValueError("list item kind must match the catalog")
            if definition.item_kind in {"song", "playlist"} and result.provenance.source not in {"fixture", "local"}:
                raise ValueError("music lists must use fixture or licensed local provenance")
        if isinstance(result, SimulationReceipt):
            if definition.availability == Availability.AUTHORIZATION_PENDING and result.provenance.source != "fixture":
                raise ValueError("pending music previews must use fixture provenance")
            operation = definition.operation or call.arguments.operation
            if (result.operation, result.entity_id) != (operation, call.arguments.entity_id):
                raise ValueError("simulation receipt must match the proposed operation and entity")
