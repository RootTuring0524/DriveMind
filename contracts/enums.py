from enum import StrEnum


class Decision(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    CONFIRM = "CONFIRM"
    CLARIFY = "CLARIFY"


class Gear(StrEnum):
    PARK = "P"
    REVERSE = "R"
    NEUTRAL = "N"
    DRIVE = "D"


class Permission(StrEnum):
    READ = "vehicle:read"
    CONTROL = "vehicle:control"


class ModelMode(StrEnum):
    MOCK = "mock"
    OPENAI_COMPATIBLE = "openai_compatible"


class TraceStage(StrEnum):
    MODEL = "model"
    TOOL = "tool"
    REQUEST = "request"


class EventType(StrEnum):
    VEHICLE_STATE = "vehicle_state"


class ToolDomain(StrEnum):
    VEHICLE = "vehicle"
    CLIMATE = "climate"
    MEDIA = "media"
    SEAT = "seat"
    LIGHTING = "lighting"


class RequestStatus(StrEnum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    CLARIFY = "clarify"


class OutcomeStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"
