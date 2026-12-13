"""Explicit simulated occupant preferences, optionally enrolled for local recovery."""
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from drivemind.contracts import Wire
from drivemind.contracts_v4 import Actor


class Preferences(Wire):
    music_genre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)] | None = None
    comfort_temperature_c: int | None = Field(default=None, ge=16, le=30, strict=True)


class PreferenceCommand(Wire):
    session_id: UUID
    speaker: Actor
    operation: Literal["save", "clear"]
    values: Preferences | None = None

    @model_validator(mode="after")
    def expected_values(self):
        if (self.operation == "save") != (self.values is not None):
            raise ValueError("Only explicit save accepts preference values")
        return self
