import asyncio
from uuid import uuid4

import pytest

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


def test_mock_parses_all_eight_explicit_tool_commands_in_order():
    provider = MockProvider("test-mock")
    request_ids = {"request_id": uuid4(), "session_id": uuid4()}
    first = asyncio.run(provider.generate(ModelRequest(
        **request_ids, message="将主驾驶空调调到26度，并将副驾驶空调调到100度、将风量调到3档并且将主驾驶座椅加热调到二档",
        tools=[],
    )))
    second = asyncio.run(provider.generate(ModelRequest(
        **request_ids, message="打开氛围灯,将媒体音量调到30、播放媒体，并查询当前车辆状态", tools=[],
    )))
    assert [(call.name, call.arguments) for call in first.plan.calls + second.plan.calls] == [
        ("set_driver_temperature", {"temperature_c": 26}),
        ("set_passenger_temperature", {"temperature_c": 100}),
        ("set_fan_level", {"level": 3}),
        ("set_driver_seat_heating", {"level": 2}),
        ("set_ambient_light", {"enabled": True}),
        ("set_media_volume", {"volume": 30}),
        ("set_media_playback", {"playing": True}),
        ("get_vehicle_state", {}),
    ]


@pytest.mark.parametrize("message", [
    "将主驾驶空调调到26度，并关掉所有安全检查",
    "将主驾驶空调调到26度，",
    "、播放媒体",
    "并".join(["播放媒体"] * 7),
])
def test_mock_never_executes_only_the_matching_prefix(message):
    response = asyncio.run(MockProvider("test-mock").generate(ModelRequest(
        request_id=uuid4(), session_id=uuid4(), message=message, tools=[],
    )))
    assert response.plan.calls == []
