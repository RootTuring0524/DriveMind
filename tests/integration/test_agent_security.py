from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.providers.adapters.mock import MockProvider
from backend.providers.config import ModelConfig
from backend.tools.domains import climate
from contracts.enums import ModelMode
from contracts.schemas import ExecutionPlan, ModelResponse, ToolCall


def test_unregistered_model_proposal_stops_in_driveguard_and_is_redacted(monkeypatch):
    async def untrusted_proposal(self, request):
        return ModelResponse(model_name=self.name, mode=ModelMode.MOCK, plan=ExecutionPlan(
            calls=[ToolCall(name="untrusted_identifier", arguments={"untrusted": request.message})],
        ))

    monkeypatch.setattr(MockProvider, "generate", untrusted_proposal)
    with TestClient(create_app(ModelConfig()), base_url="http://127.0.0.1") as client:
        before = client.get("/api/v1/vehicle/state").json()
        session = str(uuid4())
        response = client.post("/api/v1/chat", json={"session_id": session, "message": "fake-secret-payload"})
        assert response.json()["error"]["code"] == "unknown_tool"
        assert client.get("/api/v1/vehicle/state").json() == before
        traces = client.get("/api/v1/traces", params={"session_id": session}).text
        assert "unknown_tool" in traces
        assert "fake-secret-payload" not in traces and "untrusted_identifier" not in traces


@pytest.mark.parametrize("defect", ["exception", "invalid_candidate"])
def test_tool_failure_does_not_report_success_or_commit(monkeypatch, defect):
    def failing_tool(state, _arguments):
        if defect == "exception":
            raise RuntimeError("private upstream detail")
        return state

    monkeypatch.setattr(
        climate, "SET_DRIVER_TEMPERATURE", replace(climate.SET_DRIVER_TEMPERATURE, handler=failing_tool),
    )
    with TestClient(create_app(ModelConfig()), base_url="http://127.0.0.1") as client:
        before = client.get("/api/v1/vehicle/state").json()
        session = str(uuid4())
        result = client.post("/api/v1/chat", json={"session_id": session, "message": "将主驾驶空调调到26度"})
        assert result.json()["success"] is False
        assert result.json()["error"]["code"] == "execution_failed"
        assert "private upstream detail" not in result.text
        assert client.get("/api/v1/vehicle/state").json() == before
        traces = client.get("/api/v1/traces", params={"session_id": session}).text
        assert "execution_failed" in traces and "private upstream detail" not in traces
