import re
from typing import Literal

from contracts.schemas import UIContext

TemperatureTarget = Literal["driver", "passenger"]
TEMPERATURE_TOOLS: dict[str, TemperatureTarget] = {
    "set_driver_temperature": "driver",
    "set_passenger_temperature": "passenger",
}
CHINESE_DIGITS = dict(zip("零一二三四五六七八九", range(10), strict=True)) | {"〇": 0, "两": 2}
UNSIGNED_INTEGER = r"(?:[0-9]{1,3}|[零〇一二两三四五六七八九]|[一二三四五六七八九]?十[一二三四五六七八九]?)"
RELATIVE = re.compile(rf"(?:请\s*)?再(?:调)?\s*(低|高)\s*({UNSIGNED_INTEGER})\s*(?:度|℃)")
RELATIVE_MARKER = re.compile(
    rf"再\s*(?:调低|调高|降低|提高|升|降|低|高)|"
    rf"(?:低|高|升|降)\s*{UNSIGNED_INTEGER}\s*(?:度|℃)"
)


def parse_integer(value: str) -> int:
    if value in CHINESE_DIGITS:
        return CHINESE_DIGITS[value]
    if "十" in value:
        tens, ones = value.split("十")
        return CHINESE_DIGITS.get(tens, 1) * 10 + CHINESE_DIGITS.get(ones, 0)
    return int(value)


def relative_delta(text: str) -> int | None:
    match = RELATIVE.fullmatch(text.rstrip("。！!？?").strip())
    if match is None:
        return None
    amount = parse_integer(match[2])
    return -amount if match[1] == "低" else amount


def resolve_target(
    ui: UIContext | None, remembered: frozenset[TemperatureTarget],
) -> TemperatureTarget | None:
    selected = None
    if ui is not None and ui.screen == "cockpit":
        selected = TEMPERATURE_TOOLS.get(f"set_{ui.selected_entity}")
    if len(remembered) > 1 or (selected is not None and remembered and selected not in remembered):
        return None
    return selected or next(iter(remembered), None)
