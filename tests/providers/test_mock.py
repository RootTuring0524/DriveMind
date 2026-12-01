import asyncio
from uuid import uuid4

from backend.providers.adapters.mock import MockProvider
from contracts.enums import ModelMode
from contracts.schemas import ModelRequest


def test_mock_proposes_known_climate_command_without_guessed_tokens():
    response = asyncio.run(MockProvider("test-mock").generate(ModelRequest(
        request_id=uuid4(), session_id=uuid4(), message="将主驾驶空调调到26度。", tools=[],
    )))
    assert response.mode == ModelMode.MOCK
    assert response.plan.calls[0].name == "set_driver_temperature"
    assert response.plan.calls[0].arguments == {"temperature_c": 26}
    assert response.prompt_tokens is None
    assert response.completion_tokens is None
