import argparse
import json
import re
from pathlib import Path

from pydantic.json_schema import models_json_schema

from backend.main import create_app
from contracts.schemas import (
    AgentRequest, AgentResponse, AmbientLightArguments, Confirmation, ContextSnapshot, ExecutionPlan,
    FanLevelArguments, MediaPlaybackArguments, MediaVolumeArguments, ModelRequest, ModelResponse,
    SeatHeatingArguments, SecurityDecision, TemperatureArguments, ToolCall, ToolOutcome, ToolResult,
    ToolSpec, TraceEvent, UIContext, VehicleState, VehicleStateArguments, WebSocketEvent,
)

from scripts.contracts.candidate import candidate_artifacts

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "contracts/generated"
MODELS = (
    AgentRequest, AgentResponse, AmbientLightArguments, Confirmation, ContextSnapshot, ExecutionPlan,
    FanLevelArguments, MediaPlaybackArguments, MediaVolumeArguments, ModelRequest, ModelResponse,
    SeatHeatingArguments, SecurityDecision, TemperatureArguments, ToolCall, ToolOutcome, ToolResult,
    ToolSpec, TraceEvent, UIContext, VehicleState, VehicleStateArguments, WebSocketEvent,
)


def artifacts() -> dict[Path, str]:
    documents = {}
    for model in MODELS:
        name = model.__name__.replace("WebSocket", "Websocket")
        name = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
        name = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", name).lower()
        schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", **model.model_json_schema()}
        documents[OUTPUT / f"{name}.schema.json"] = schema
    openapi = create_app().openapi()
    _, definitions = models_json_schema(
        [(model, "serialization") for model in MODELS], ref_template="#/components/schemas/{model}",
    )
    schemas = openapi["components"]["schemas"]
    for name, definition in definitions["$defs"].items():
        schemas.setdefault(name, definition)
    openapi["x-websocket"] = {
        "path": "/ws/events",
        "serverMessage": {"$ref": "#/components/schemas/WebSocketEvent"},
    }
    documents[OUTPUT / "openapi.json"] = openapi
    documents.update(candidate_artifacts(OUTPUT / "v2"))
    return {
        path: json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        for path, document in documents.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    mismatches = []
    for path, contents in artifacts().items():
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != contents:
                mismatches.append(str(path.relative_to(ROOT)))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents, encoding="utf-8", newline="\n")
    if mismatches:
        raise SystemExit("Regenerate stale contracts: " + ", ".join(mismatches))


if __name__ == "__main__":
    main()
