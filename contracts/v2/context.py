from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from contracts.schemas import Contract, Identifier, StrictNonnegative, Text
from contracts.v2.results import BusinessEntity, VehicleSnapshot


class ActorRole(StrEnum):
    DRIVER = "driver"
    PASSENGER = "passenger"
    ASSISTANT = "assistant"
    SERVICE = "service"


class ContextRecord(Contract):
    session_id: UUID
    recorded_at: AwareDatetime


class RecentTurn(ContextRecord):
    turn_id: UUID
    role: ActorRole
    text: Text


class Fact(ContextRecord):
    key: Identifier
    value: Text
    role: ActorRole
    source: Literal["user", "model", "service", "simulator"]
    source_id: Identifier
    trust: Literal["hint", "observed"]

    @model_validator(mode="after")
    def check_trust(self) -> Self:
        if self.source in {"user", "model"} and self.trust != "hint":
            raise ValueError("user and model facts are hints")
        return self


class RememberedEntity(ContextRecord):
    entity: BusinessEntity


class RememberedTask(ContextRecord):
    task_id: UUID
    summary: Text
    status: Literal["pending", "completed", "failed", "cancelled"]


class VehicleTransition(ContextRecord):
    call_id: UUID
    before: VehicleSnapshot
    after: VehicleSnapshot

    @model_validator(mode="after")
    def check_versions(self) -> Self:
        if self.after.version <= self.before.version or self.after.timestamp < self.before.timestamp:
            raise ValueError("committed vehicle transitions must advance version and preserve time order")
        return self


class Preference(ContextRecord):
    role: Literal[ActorRole.DRIVER, ActorRole.PASSENGER]
    key: Identifier
    value: Text
    source_turn_id: UUID


class ContextBudget(Contract):
    max_records: Annotated[int, Field(strict=True, ge=1, le=128)]
    ttl_seconds: Annotated[int, Field(strict=True, ge=1, le=86_400)]


class ContextSnapshot(Contract):
    session_id: UUID
    captured_at: AwareDatetime
    budget: ContextBudget
    recent_turns: tuple[RecentTurn, ...] = Field(max_length=30)
    facts: tuple[Fact, ...] = Field(max_length=30)
    entities: tuple[RememberedEntity, ...] = Field(max_length=30)
    tasks: tuple[RememberedTask, ...] = Field(max_length=20)
    transitions: tuple[VehicleTransition, ...] = Field(max_length=20)
    preferences: tuple[Preference, ...] = Field(max_length=20)

    @model_validator(mode="after")
    def check_scope(self) -> Self:
        records = (*self.recent_turns, *self.facts, *self.entities, *self.tasks, *self.transitions, *self.preferences)
        if len(records) > self.budget.max_records:
            raise ValueError("context exceeds its record budget")
        for record in records:
            age = (self.captured_at - record.recorded_at).total_seconds()
            if record.session_id != self.session_id or not 0 <= age < self.budget.ttl_seconds:
                raise ValueError("context records must belong to the session and be within their TTL")
        return self


class UIReference(Contract):
    result_set_id: UUID
    view_id: UUID
    revision: StrictNonnegative
    position: Annotated[int, Field(strict=True, ge=1, le=30)]
    entity_id: Identifier


class VisibleEntity(Contract):
    entity_id: Identifier
    label: Text
    properties: frozenset[Literal["name", "distance", "eta", "price", "artist", "category"]]


class ServerResultSet(Contract):
    session_id: UUID
    result_set_id: UUID
    view_id: UUID
    revision: StrictNonnegative
    created_at: AwareDatetime
    expires_at: AwareDatetime
    visible: tuple[VisibleEntity, ...] = Field(max_length=30)

    @model_validator(mode="after")
    def check_view(self) -> Self:
        if self.created_at >= self.expires_at:
            raise ValueError("result set must have a positive TTL")
        if len({row.entity_id for row in self.visible}) != len(self.visible):
            raise ValueError("visible IDs must be unique")
        return self

    def resolve(self, session_id: UUID, reference: UIReference, at: datetime) -> VisibleEntity:
        scope = (session_id, reference.result_set_id, reference.view_id, reference.revision)
        if scope != (self.session_id, self.result_set_id, self.view_id, self.revision):
            raise ValueError("ui_context_invalid: result set scope or revision does not match")
        if at.tzinfo is None or not self.created_at <= at < self.expires_at:
            raise ValueError("ui_context_invalid: result set has expired or is not yet valid")
        if reference.position > len(self.visible) or self.visible[reference.position - 1].entity_id != reference.entity_id:
            raise ValueError("ui_context_invalid: visible position and entity do not match")
        return self.visible[reference.position - 1]
