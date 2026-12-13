"""Versioned rule mutations use the same checkpoint and event idempotency as tasks."""
from typing import Literal
from uuid import UUID

from pydantic import model_validator

from drivemind.contracts import Wire
from drivemind.contracts_v4 import Revision, ScenarioRule


class RuleChange(Wire):
    session_id: UUID
    task_id: UUID
    version: Revision
    request_id: UUID
    action: Literal["replace", "delete"]
    replacement: ScenarioRule | None = None

    @model_validator(mode="after")
    def consistent(self):
        if (self.action == "replace") != (self.replacement is not None):
            raise ValueError("Only a replacement request accepts a rule")
        if self.replacement and self.replacement.session_id != self.session_id:
            raise ValueError("Replacement belongs to another session")
        return self
