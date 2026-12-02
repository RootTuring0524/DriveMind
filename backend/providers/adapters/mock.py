import re

from backend.context.reference import UNSIGNED_INTEGER, parse_integer
from contracts.enums import ModelMode
from contracts.schemas import MAX_PLAN_STEPS, ExecutionPlan, ModelRequest, ModelResponse, ToolCall

SEPARATORS = re.compile(r"[，,、]\s*(?:并且|并)?|并且|并")
PREFIX = r"(?:(?:请)?(?:将|把))?"
INTEGER = rf"(?:-[0-9]{{1,3}}|{UNSIGNED_INTEGER})"
CLIMATE = re.compile(
    rf"{PREFIX}(主驾驶|副驾驶)?空调(?:温度)?(?:调(?:整)?|设置)到\s*({INTEGER})\s*(?:度|℃)"
)
LEVEL_PATTERNS = (
    (re.compile(rf"{PREFIX}风量(?:调(?:整)?|设置)到\s*({INTEGER})\s*档"), "set_fan_level", "level"),
    (re.compile(rf"{PREFIX}主驾驶座椅加热(?:调(?:整)?|设置)到\s*({INTEGER})\s*档"),
     "set_driver_seat_heating", "level"),
    (re.compile(rf"{PREFIX}媒体音量(?:调(?:整)?|设置)到\s*({INTEGER})"), "set_media_volume", "volume"),
)
SIMPLE_COMMANDS = {
    "播放媒体": ("set_media_playback", {"playing": True}),
    "暂停媒体": ("set_media_playback", {"playing": False}),
    "打开氛围灯": ("set_ambient_light", {"enabled": True}),
    "关闭氛围灯": ("set_ambient_light", {"enabled": False}),
    "查询当前车辆状态": ("get_vehicle_state", {}),
    "查询车辆状态": ("get_vehicle_state", {}),
    "查看车辆状态": ("get_vehicle_state", {}),
}


def parse_clause(text: str) -> ToolCall | None:
    if text in SIMPLE_COMMANDS:
        name, args = SIMPLE_COMMANDS[text]
        return ToolCall(name=name, arguments=args)
    climate = CLIMATE.fullmatch(text)
    if climate:
        target = "passenger" if climate[1] == "副驾驶" else "driver"
        return ToolCall(name=f"set_{target}_temperature", arguments={"temperature_c": parse_integer(climate[2])})
    for pattern, name, key in LEVEL_PATTERNS:
        if match := pattern.fullmatch(text):
            return ToolCall(name=name, arguments={key: parse_integer(match[1])})
    return None


class MockProvider:
    mode = ModelMode.MOCK

    def __init__(self, name: str) -> None:
        self.name = name

    async def generate(self, request: ModelRequest) -> ModelResponse:
        clauses = SEPARATORS.split(request.message.rstrip("。！!？?"))
        calls = []
        if len(clauses) <= MAX_PLAN_STEPS:
            for clause in clauses:
                call = parse_clause(clause.strip())
                if call is None:
                    calls.clear()
                    break
                calls.append(call)
        return ModelResponse(model_name=self.name, mode=self.mode, plan=ExecutionPlan(calls=calls))
