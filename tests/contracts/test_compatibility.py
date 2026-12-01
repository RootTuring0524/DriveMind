import json

from scripts.contracts.generate_schemas import OUTPUT, artifacts


def test_committed_schemas_match_runtime():
    for path, expected in artifacts().items():
        assert path.read_text(encoding="utf-8") == expected, path


def test_openapi_keeps_stable_routes_and_websocket_model():
    document = json.loads((OUTPUT / "openapi.json").read_text())
    assert set(document["paths"]) == {
        "/api/v1/health", "/api/v1/vehicle/state", "/api/v1/chat", "/api/v1/tools", "/api/v1/traces",
    }
    assert document["paths"]["/api/v1/chat"]["post"]["requestBody"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/AgentRequest",
    }
    assert document["x-websocket"] == {
        "path": "/ws/events", "serverMessage": {"$ref": "#/components/schemas/WebSocketEvent"},
    }
    assert {"Confirmation", "ExecutionPlan", "ModelResponse", "WebSocketEvent"} <= set(document["components"]["schemas"])
