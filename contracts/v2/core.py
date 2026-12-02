from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BeforeValidator, Field, model_validator

from contracts.schemas import Contract, Identifier, StrictNonnegative, Text


def _require_boolean(value: object) -> bool:
    if not isinstance(value, bool):
        raise ValueError("expected a JSON boolean")
    return value


TrueFlag = Annotated[Literal[True], BeforeValidator(_require_boolean)]
FalseFlag = Annotated[Literal[False], BeforeValidator(_require_boolean)]


class Provenance(Contract):
    provider: Identifier
    source: Literal["simulator", "live", "fixture", "local"]
    observed_at: AwareDatetime
    fixture_id: Identifier | None = None
    cache_age_ms: StrictNonnegative | None = None

    @model_validator(mode="after")
    def check_fixture_id(self) -> Self:
        if (self.source == "fixture") != (self.fixture_id is not None):
            raise ValueError("fixture provenance requires a fixture ID")
        return self


class Entity(Contract):
    entity_id: Identifier
    name: Text
    provenance: Provenance


class ErrorCode(StrEnum):
    INVALID_PLAN = "invalid_plan"
    INVALID_ARGUMENTS = "invalid_arguments"
    TOOL_UNAVAILABLE = "tool_unavailable"
    PERMISSION_DENIED = "permission_denied"
    CONFIRMATION_REQUIRED = "confirmation_required"
    STATE_VERSION_CONFLICT = "state_version_conflict"
    WRITE_OUTCOME_UNKNOWN = "write_outcome_unknown"
    BUDGET_EXCEEDED = "budget_exceeded"
    MODEL_TIMEOUT = "model_timeout"
    MODEL_ERROR = "model_error"
    PROVIDER_TIMEOUT = "provider_timeout"
    PROVIDER_ERROR = "provider_error"
    QUOTA_EXCEEDED = "quota_exceeded"
    NOT_FOUND = "not_found"
    NO_ROUTE = "no_route"
    LOCATION_UNAVAILABLE = "location_unavailable"
    VEHICLE_STREAM_CHANGED = "vehicle_stream_changed"
    HISTORY_CURSOR_EXPIRED = "history_cursor_expired"
    TOOL_FAILURE = "tool_failure"
    CLARIFICATION_REQUIRED = "clarification_required"
    UI_CONTEXT_INVALID = "ui_context_invalid"
    AUDIO_PERMISSION_DENIED = "audio_permission_denied"
    AUDIO_TOO_LARGE = "audio_too_large"
    AUDIO_UNSUPPORTED = "audio_unsupported"
    AUDIO_TIMEOUT = "audio_timeout"
    ASR_ERROR = "asr_error"
    PLAYBACK_ERROR = "playback_error"


class ErrorDetail(Contract):
    code: ErrorCode
    message: Text


class DomainId(StrEnum):
    VEHICLE = "D01"
    INFORMATION = "D02"
    ENTERTAINMENT = "D03"
    NAVIGATION = "D04"
    ENERGY = "D05"
    PARKING = "D06"
    SCHEDULE = "D07"
    COMMUNICATION = "D08"
    TICKETING = "D09"
    DIAGNOSTICS = "D10"


class DomainProfile(StrEnum):
    BASE3 = "base3"
    STEP2_EXTENSION = "step2_extension"
    EXPANDED10 = "expanded10"

    @property
    def domains(self) -> frozenset[DomainId]:
        domain_count = {
            DomainProfile.BASE3: 3, DomainProfile.STEP2_EXTENSION: 5, DomainProfile.EXPANDED10: 10,
        }[self]
        return frozenset(tuple(DomainId)[:domain_count])


class RunMode(StrEnum):
    LIVE = "live"
    CONTEST = "contest"
    DEV = "dev"


class ExecutionProfile(Contract):
    """Resolved server configuration. Neither chat nor media requests accept these fields."""

    mode: RunMode
    domain_profile: DomainProfile
    model_backend: Literal["real", "mock"]
    business_backend: Literal["authorized", "fixture"]
    map_tiles: Literal["authorized", "synthetic"]

    @model_validator(mode="after")
    def check_mode_policy(self) -> Self:
        policy = {
            RunMode.LIVE: ("real", "authorized", "authorized"),
            RunMode.CONTEST: ("real", "fixture", "synthetic"),
            RunMode.DEV: ("mock", "fixture", "synthetic"),
        }
        if (self.model_backend, self.business_backend, self.map_tiles) != policy[self.mode]:
            raise ValueError("backends and map tiles must match the selected mode")
        return self


class ServiceGrant(Contract):
    """Internal server-issued grant before any authorized business network request."""

    provider: Identifier
    https_hosts: tuple[Annotated[str, Field(pattern=r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$", max_length=253)],
                       ...] = Field(min_length=1, max_length=16)


class EvaluationSandbox(Contract):
    """Server-provisioned isolated instance identity, scoped to a session."""

    sandbox_id: UUID
    session_id: UUID


class ScoringThresholds(Contract):
    """Optional proposed evaluator settings. Null means the official value is unknown."""

    t: StrictNonnegative | None = None
    t0: StrictNonnegative | None = None
    t2: StrictNonnegative | None = None
