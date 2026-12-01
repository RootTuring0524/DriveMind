import re

from contracts.enums import ModelMode
from contracts.schemas import ExecutionPlan, ModelRequest, ModelResponse, ToolCall


class MockProvider:
    mode = ModelMode.MOCK
    climate = re.compile(r"(?:(?:请)?将|(?:请)?把)?(?:主驾驶)?空调(?:温度)?(?:调(?:整)?|设置)到\s*(-?\d{1,3})\s*(?:度|℃)")

    def __init__(self, name: str) -> None:
        self.name = name

    async def generate(self, request: ModelRequest) -> ModelResponse:
        text = request.message.rstrip("。！!？?")
        match = self.climate.fullmatch(text)
        call = None
        if match:
            call = ToolCall(name="set_driver_temperature", arguments={"temperature_c": int(match[1])})
        elif text in {"查询当前车辆状态", "查询车辆状态", "查看车辆状态"}:
            call = ToolCall(name="get_vehicle_state")
        elif text in {"播放媒体", "暂停媒体"}:
            call = ToolCall(name="set_media_playback", arguments={"playing": text == "播放媒体"})
        plan = ExecutionPlan(calls=[call] if call else [])
        return ModelResponse(model_name=self.name, mode=self.mode, plan=plan)
