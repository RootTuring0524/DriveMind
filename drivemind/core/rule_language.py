"""Deterministic previews for the frozen scenario predicates and temperature actions."""
import re
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from pydantic import ValidationError

from drivemind.contracts_v4 import (
    AdjustTemperature, EnergyCondition, MotionCondition, ScenarioRule, SetTemperature, TimeCondition, WeatherObservedCondition,
)
from .language import blocked, clean, vehicle_command

RULE = re.compile(r"^(?:创建场景[:：]?\s*)?(?:当|如果|若)(?P<guard>.+?)(?:时|就|则)[，,\s]*(?P<action>.+)$")
LOW_ENERGY = re.compile(r"^(?:剩余)?(?:电量|SOC)\s*(?:低于|小于|<)\s*(\d{1,3}(?:\.\d{1,2})?)\s*[%％]$", re.I)
WEATHER = re.compile(r"^([\u4e00-\u9fff]{2,12})(下雨|晴天|多云|下雪)$")
WEATHER_VALUES = {"下雨": "rain", "晴天": "clear", "多云": "cloudy", "下雪": "snow"}
WINDOW = re.compile(r"^从\s*(.+?)\s+到\s+(.+)$")


def preview_rule(query: str, session_id: UUID, speaker: str, now: datetime) -> ScenarioRule | None:
    """A preview has no authority until submitted via the authenticated rule endpoint."""
    if speaker != "driver" or blocked(query):
        return None
    match = RULE.fullmatch(clean(query))
    if match is None:
        return None
    predicates = []
    try:
        for clause in re.split(r"\s*(?:并且|且|同时)\s*", match["guard"]):
            if clause in {"已驻车", "驻车", "车辆已停稳", "车已停稳"}:
                predicates.append(MotionCondition(kind="motion", equals="parked"))
            elif low := LOW_ENERGY.fullmatch(clause):
                predicates.append(EnergyCondition(kind="soc_below", threshold_pct=float(low[1])))
            elif weather := WEATHER.fullmatch(clause):
                predicates.append(WeatherObservedCondition(kind="weather_observed", city=weather[1],
                                                           equals=WEATHER_VALUES[weather[2]]))
            elif window := WINDOW.fullmatch(clause):
                predicates.append(TimeCondition(
                    kind="time_window", start=datetime.fromisoformat(window[1]), end=datetime.fromisoformat(window[2]),
                ))
            else:
                return None
        command = clean(match["action"].removeprefix("就").removeprefix("则"))
        if blocked(command):
            return None
        parsed = vehicle_command(command)
        if not parsed or parsed[0] != "temperature_set":
            return None
        args = parsed[1]
        action = (SetTemperature(kind="set_temperature", value_c=args["value"]) if "value" in args else
                  AdjustTemperature(kind="adjust_temperature", delta_c=args["delta"]))
        deadline = min([now + timedelta(days=1)] + [p.end for p in predicates if isinstance(p, TimeCondition)])
        if deadline <= now or any(isinstance(p, TimeCondition) and p.start >= deadline for p in predicates):
            return None
        return ScenarioRule(rule_id=uuid4(), session_id=session_id, owner=speaker, all_of=tuple(predicates),
                            action=action, expires_at=deadline)
    except (ValueError, ValidationError):
        return None
