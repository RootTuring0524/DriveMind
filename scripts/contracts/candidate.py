from pathlib import Path
from typing import get_args

from pydantic import TypeAdapter
from pydantic.json_schema import models_json_schema

from contracts.schemas import Identifier
from contracts.v2 import CANDIDATE_VERSION
from contracts.v2.context import ContextSnapshot, ServerResultSet, UIReference
from contracts.v2.core import ErrorDetail, EvaluationSandbox, ExecutionProfile, ScoringThresholds, ServiceGrant
from contracts.v2.events import (
    AudioUpload, CancelRecording, MediaEvent, PlaybackControl, PlaybackReceipt, SpeechEvent, UIEvent, VehicleEvent, VehicleSubscribe,
)
from contracts.v2.music import MusicControlRequest, MusicDispatch, MusicPlayerReceipt, MusicPlayerState, MusicSubscribe
from contracts.v2.results import BusinessEntity, BusinessResult
from contracts.v2.schemas import (
    ChatRequest, ChatResponse, EvaluationQuery, EvaluationReset, EvaluationResetResult, EvaluationResult,
)
from contracts.v2.tools import (
    CATALOG, PROPOSED_CALL_MODELS, AuthorizedCall, ExecutionBudget, ExecutionPlan, ExecutionReport, ToolSpec,
)
from contracts.v2.usage import TurnUsage
from contracts.v2.vehicle import VehicleHistory, VehicleSnapshot

MODELS = (
    ChatRequest, ChatResponse, ToolSpec, AuthorizedCall, ExecutionBudget, ExecutionPlan, ExecutionReport, ContextSnapshot,
    UIReference, ServerResultSet, ExecutionProfile, ServiceGrant, EvaluationSandbox, ScoringThresholds, TurnUsage,
    AudioUpload, CancelRecording, SpeechEvent, PlaybackControl, PlaybackReceipt, VehicleEvent, UIEvent, MediaEvent,
    EvaluationQuery, EvaluationReset, EvaluationResult, EvaluationResetResult, ErrorDetail,
    VehicleSubscribe, VehicleSnapshot, VehicleHistory,
    MusicSubscribe, MusicControlRequest, MusicDispatch, MusicPlayerState, MusicPlayerReceipt,
)


def _schemas(prefix):
    models, definitions = models_json_schema(
        [(model, mode) for model in MODELS for mode in ("validation", "serialization")], ref_template=f"{prefix}{{model}}",
    )
    return models, definitions["$defs"]


def _metadata():
    return {
        "version": CANDIDATE_VERSION, "status": "candidate", "implemented": False,
        "operation": "S2-A0", "legacy_version": "0.2.0",
    }


def _catalog(definitions):
    base = "./contracts.schema.json#/$defs/"
    result_models = {model.model_fields["kind"].annotation.__args__[0]: model for model in (
        *get_args(get_args(BusinessResult)[0]), *get_args(get_args(BusinessEntity)[0]),
    )}

    def schema_name(model):
        name = model.__name__
        return name if name in definitions else f"{name}-Input"

    def ref(model):
        name = schema_name(model)
        if name not in definitions:
            raise ValueError(f"Missing catalog schema for {model.__name__}")
        return {"$ref": base + name}

    for name, definition in CATALOG.items():
        # A candidate catalog is metadata, so use the validation schema for both directions.
        result = ref(result_models[definition.result_kind])
        if definition.item_kind is not None:
            result = {"allOf": [result, {"properties": {"items": {"items": ref(result_models[definition.item_kind])}}}]}
        if definition.operation is not None:
            result = {"allOf": [result, {"properties": {"operation": {"const": definition.operation}}}]}
        yield ToolSpec(
            tool_id=name, domain_id=definition.domain, description=name.replace("_", " "),
            parameters_schema={"$ref": f"{base}{schema_name(PROPOSED_CALL_MODELS[name])}/properties/arguments"},
            result_schema=result, required_permission=definition.permission, side_effect=definition.side_effect,
            network=definition.network, availability=definition.availability,
        ).model_dump(mode="json")


def candidate_artifacts(output: Path) -> dict[Path, dict]:
    _, json_schema_definitions = _schemas("#/$defs/")
    root = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "DriveMind 0.3.0 candidate model definitions", "$defs": json_schema_definitions,
        "x-contract": _metadata(),
    }
    models, definitions = _schemas("#/components/schemas/")

    def input_schema(model):
        return models[model, "validation"]

    def output_schema(model):
        return models[model, "serialization"]

    def response(schema):
        return {"description": "Proposed candidate response", "content": {"application/json": {"schema": schema}}}

    def post(operation, summary, request, result=None, content_type="application/json", success_status="200"):
        responses = {"400": response(output_schema(ErrorDetail))}
        if result is None:
            responses["204"] = {"description": "Proposed acknowledgement"}
        else:
            responses[success_status] = response(result)
        return {"post": {
            "operationId": operation, "summary": summary, "x-implemented": False,
            "requestBody": {"required": True, "content": {content_type: {"schema": request}}},
            "responses": responses,
        }}

    def parameter(name, schema, location="query", required=True):
        return {"name": name, "in": location, "required": required, "schema": schema}

    def get(operation, summary, result, parameters=(), conflicts=False):
        responses = {"400": response(output_schema(ErrorDetail)), "200": result}
        if conflicts:
            responses["409"] = response(output_schema(ErrorDetail))
        return {"get": {
            "operationId": operation, "summary": summary, "x-implemented": False,
            "parameters": list(parameters), "responses": responses,
        }}

    uuid = {"type": "string", "format": "uuid"}
    session = parameter("session_id", uuid)

    openapi = {
        "openapi": "3.1.0",
        "info": {
            "title": "DriveMind v2 candidate contract", "version": CANDIDATE_VERSION,
            "description": "Proposal only. These operations and streams are not registered in the application.",
        },
        "x-contract": _metadata(),
        "components": {"schemas": definitions},
        "paths": {
            "/api/v2/chat": post("candidateChat", "Query the runtime", input_schema(ChatRequest), output_schema(ChatResponse)),
            "/api/v2/vehicle/state": get(
                "candidateVehicleSnapshot", "Read the authoritative v2 snapshot", response(output_schema(VehicleSnapshot)),
            ),
            "/api/v2/vehicle/history": get(
                "candidateVehicleHistory", "Read a page of committed vehicle operations", response(output_schema(VehicleHistory)),
                (parameter("stream_id", uuid), parameter("after_version", {"type": "integer", "minimum": 0}),
                 parameter("limit", {"type": "integer", "minimum": 1, "maximum": 100, "default": 20}, required=False)),
                conflicts=True,
            ),
            "/api/v2/music/state": get(
                "candidateMusicState", "Read the observed music player state", response(output_schema(MusicPlayerState)),
                (session,),
            ),
            "/api/v2/music/control": post(
                "candidateMusicControl", "Dispatch a music command and wait for a client receipt on WS",
                input_schema(MusicControlRequest), output_schema(MusicDispatch), success_status="202",
            ),
            "/api/v2/music/assets/{asset_id}": get(
                "candidateMusicAsset", "Read a session-authorized local or synthetic asset",
                {
                    "description": "Proposed audio response",
                    "content": {
                        mime: {"schema": {"type": "string", "format": "binary"}}
                        for mime in ("audio/wav", "audio/ogg", "audio/mpeg")
                    },
                },
                (parameter("asset_id", TypeAdapter(Identifier).json_schema(), "path"),
                 session),
            ),
            "/api/v2/evaluation": post(
                "candidateEvaluation", "Query or reset an isolated evaluation instance",
                {"oneOf": [input_schema(EvaluationQuery), input_schema(EvaluationReset)]},
                {"oneOf": [output_schema(EvaluationResult), output_schema(EvaluationResetResult)]},
            ),
            "/api/v2/speech/transcriptions": post(
                "candidateTranscribe", "Submit bounded audio",
                {
                    "type": "object", "required": ["metadata", "audio"], "additionalProperties": False,
                    "properties": {"metadata": input_schema(AudioUpload), "audio": {"type": "string", "format": "binary"}},
                },
                output_schema(SpeechEvent), "multipart/form-data",
            ),
            "/api/v2/speech/transcriptions/cancel": post(
                "candidateCancelRecording", "Cancel a recording", input_schema(CancelRecording), output_schema(SpeechEvent),
            ),
            "/api/v2/speech/playback/control": post(
                "candidatePlaybackControl", "Stop or interrupt playback", input_schema(PlaybackControl),
            ),
        },
        "x-websocket": {
            "path": "/ws/v2/events", "implemented": False,
            "serverMessage": {"oneOf": [output_schema(model) for model in (VehicleEvent, UIEvent, MediaEvent, SpeechEvent)]},
            "clientMessage": {
                "oneOf": [input_schema(model) for model in (VehicleSubscribe, MusicSubscribe, MusicPlayerReceipt, PlaybackReceipt)]
            },
        },
    }
    return {
        output / "contracts.schema.json": root,
        output / "openapi.json": openapi,
        output / "tool_catalog.json": {"x-contract": _metadata(), "tools": list(_catalog(json_schema_definitions))},
    }
