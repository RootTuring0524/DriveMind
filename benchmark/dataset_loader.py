"""Read the internal Step 1 evaluation format."""
import json
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, StrictBool, StrictFloat, StrictInt, model_validator

from contracts.enums import Decision, OutcomeStatus, RequestStatus
from contracts.schemas import Contract, Identifier, StrictNonnegative, Text, UIContext, VehicleState

Tool = Literal[
    "get_vehicle_state", "set_driver_temperature", "set_passenger_temperature",
    "set_fan_level", "set_driver_seat_heating", "set_ambient_light",
    "set_media_playback", "set_media_volume",
]


class Expectation(Contract):
    status: RequestStatus
    tools: list[Tool | None]
    outcomes: list[OutcomeStatus]
    decisions: list[Decision | None]
    state: dict[str, StrictBool | StrictInt | StrictFloat | str]
    version_delta: StrictNonnegative
    error_code: Identifier | None = None

    @model_validator(mode="after")
    def check_expectation(self) -> Self:
        attempted = [outcome for outcome in self.outcomes if outcome != OutcomeStatus.SKIPPED]
        if len(self.tools) != len(self.decisions) or len(self.tools) != len(attempted):
            raise ValueError("tools and decisions must describe each attempted outcome")
        if any(decision is None and outcome != OutcomeStatus.FAILED
               for outcome, decision in zip(attempted, self.decisions, strict=True)):
            raise ValueError("only a failed attempt may have an unavailable decision")
        if not self.state or self.state.keys() - (VehicleState.model_fields.keys() - {"version", "timestamp"}):
            raise ValueError("state must contain declared vehicle fields other than version and timestamp")
        normalized = VehicleState.model_validate(self.state).model_dump(mode="json")
        for field, value in self.state.items():
            if value != normalized[field] or (type(value) is not type(normalized[field]) and field != "speed_kph"):
                raise ValueError(f"invalid expected value for {field}")
        return self


class Turn(Contract):
    message: Text
    session: Identifier = "s1"
    ui_context: UIContext | None = None
    expect: Expectation


class Case(Contract):
    id: Identifier
    category: Identifier
    scenario: Literal["default", "read_only"] = "default"
    turns: list[Turn] = Field(min_length=1)


def unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate field {key!r}")
        result[key] = value
    return result


def load_dataset(path: Path) -> list[Case]:
    cases = []
    ids = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            case = Case.model_validate(json.loads(line, object_pairs_hook=unique_object))
            if case.id in ids:
                raise ValueError(f"duplicate case ID {case.id!r}")
        except ValueError as exc:
            raise ValueError(f"{path}:{line_number}: {exc}") from exc
        ids.add(case.id)
        cases.append(case)
    if not cases:
        raise ValueError(f"{path}: no evaluation cases")
    return cases
