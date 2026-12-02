from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from contracts.schemas import Contract, Identifier, StrictNonnegative, Text
from contracts.v2.core import Entity, Provenance, TrueFlag
from contracts.v2.music import MusicDispatch, MusicStateResult, Playlist, Song
from contracts.v2.places import Coordinates, PlaceResolution, ResolvedPlace, Route, RouteOptions
from contracts.v2.vehicle import VehicleSnapshot


class PlaceCategory(StrEnum):
    FOOD = "food"
    SHOP = "shop"
    HOSPITAL = "hospital"
    FUEL = "fuel"
    CHARGING = "charging"
    PARKING = "parking"


class Place(Entity):
    kind: Literal["place"]
    category: PlaceCategory
    location: Coordinates
    straight_line_m: StrictNonnegative | None = None
    driving_m: StrictNonnegative | None = None
    eta_s: StrictNonnegative | None = None
    available_spaces: StrictNonnegative | None = None
    price_minor: StrictNonnegative | None = None
    currency: Literal["CNY"] | None = None

    @model_validator(mode="after")
    def check_price(self) -> Self:
        if (self.price_minor is None) != (self.currency is None):
            raise ValueError("a reported price must include both minor units and currency")
        return self


class WeatherCondition(StrEnum):
    CLEAR = "clear"
    CLOUDY = "cloudy"
    RAIN = "rain"
    SNOW = "snow"
    FOG = "fog"
    UNKNOWN = "unknown"


class Weather(Entity):
    kind: Literal["weather"]
    condition: WeatherCondition
    temperature_c: Annotated[int, Field(strict=True, ge=-100, le=80)]
    location: Coordinates


class ScheduleItem(Entity):
    kind: Literal["schedule"]
    departure_at: AwareDatetime
    reminder_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_reminder(self) -> Self:
        if self.reminder_at is not None and self.reminder_at > self.departure_at:
            raise ValueError("a departure reminder cannot occur after departure")
        return self


class Contact(Entity):
    kind: Literal["contact"]
    local_only: TrueFlag = True


class TicketOption(Entity):
    kind: Literal["ticket"]
    seats_available: StrictNonnegative
    unit_price_minor: StrictNonnegative
    currency: Literal["CNY"]

    @model_validator(mode="after")
    def require_fixture(self) -> Self:
        if self.provenance.source != "fixture":
            raise ValueError("ticket options must be provided by a fixture")
        return self


class Diagnostic(Entity):
    kind: Literal["diagnostic"]
    severity: Literal["info", "warning", "critical"]
    maintenance_due: StrictBool


BusinessEntity = Annotated[
    Place | ResolvedPlace | Weather | Route | Song | Playlist | ScheduleItem | Contact | TicketOption | Diagnostic,
    Field(discriminator="kind"),
]


class ResultList(Contract):
    kind: Literal["list"]
    provenance: Provenance
    items: tuple[BusinessEntity, ...] = Field(max_length=30)

    @model_validator(mode="after")
    def check_entity_ids(self) -> Self:
        if len({item.entity_id for item in self.items}) != len(self.items):
            raise ValueError("entity IDs must be unique in a result list")
        return self


class VehicleResult(Contract):
    kind: Literal["vehicle"]
    provenance: Provenance
    state: VehicleSnapshot

    @model_validator(mode="after")
    def check_source(self) -> Self:
        if self.provenance.source not in {"simulator", "fixture"}:
            raise ValueError("vehicle results must originate from a simulator or fixture")
        return self


class SimulationReceipt(Contract):
    kind: Literal["simulation"]
    provenance: Provenance
    entity_id: Identifier
    operation: Literal["call", "message", "ticket_quote", "music_preview"]
    price_total_minor: StrictNonnegative | None = None
    currency: Literal["CNY"] | None = None

    @model_validator(mode="after")
    def check_simulation(self) -> Self:
        if self.provenance.source not in {"fixture", "local"}:
            raise ValueError("simulation receipts require a local or fixture source")
        if self.operation == "ticket_quote":
            if self.provenance.source != "fixture" or self.price_total_minor is None or self.currency is None:
                raise ValueError("ticket quotes require a fixture and a priced total")
        elif self.price_total_minor is not None or self.currency is not None:
            raise ValueError("only ticket quotes include a priced total")
        return self


BusinessResult = Annotated[
    VehicleResult | Weather | Place | ResolvedPlace | PlaceResolution | Route | RouteOptions | Song | Playlist | ScheduleItem | Contact | TicketOption
    | Diagnostic | ResultList | SimulationReceipt | MusicDispatch | MusicStateResult,
    Field(discriminator="kind"),
]
