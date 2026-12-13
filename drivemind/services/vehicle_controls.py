"""DSH-owned cabin controls registered through the F4 ``Registry.WriteAccess``.

The central runtime owns the write-policy registry.  This module only declares
the tool's ControlFields, its simulated occupant/parking scope and its trusted
deterministic fast matcher.  It never grants a write directly: every write still
goes through ``Executor`` (parameter validation, WriteAccess speaker/parking
checks, confirmation/grant path and ``ToolContext.commit_to``).

Field-level isolation is enforced again in the handlers.  A tool-level speaker
set cannot distinguish e.g. a passenger setting their own window from the same
request including the driver window, so every non-null argument is checked
against ``FIELD_SPEAKERS`` before any state is changed.  A mixed request is
rejected atomically unless *all* requested fields are owned by the speaker.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from drivemind.contracts import ControlField, Domain, Provenance, ToolResult, Vehicle, Wire
from drivemind.contracts_v4 import ActionPolicy
from drivemind.core.registry import Registry, Tool, ToolFailure, WriteAccess
from drivemind.core.state import ToolContext

# ---------------------------------------------------------------------------
# Models


class CabinClimate(Wire):
    passenger_temperature_c: int | None = Field(default=None, ge=16, le=30, strict=True)
    passenger_temperature_delta_c: int | None = Field(default=None, ge=-14, le=14, strict=True)
    climate_on: bool | None = None
    fan_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    fan_delta_pct: int | None = Field(default=None, ge=-100, le=100, strict=True)
    circulation: Literal["fresh", "recirculate", "auto"] | None = None

    @model_validator(mode="after")
    def one_field(self):
        if not any(value is not None for value in self.model_dump().values()):
            raise ValueError("At least one cabin climate field is required.")
        if self.passenger_temperature_c is not None and self.passenger_temperature_delta_c is not None:
            raise ValueError("Use either an absolute or relative passenger temperature.")
        if self.fan_pct is not None and self.fan_delta_pct is not None:
            raise ValueError("Use either an absolute or relative fan percentage.")
        if self.passenger_temperature_delta_c == 0 or self.fan_delta_pct == 0:
            raise ValueError("A relative adjustment must be non-zero.")
        return self


class SeatComfort(Wire):
    driver_heat_level: int | None = Field(default=None, ge=0, le=3, strict=True)
    passenger_heat_level: int | None = Field(default=None, ge=0, le=3, strict=True)
    driver_vent_level: int | None = Field(default=None, ge=0, le=3, strict=True)
    passenger_vent_level: int | None = Field(default=None, ge=0, le=3, strict=True)

    @model_validator(mode="after")
    def one_field(self):
        if not any(value is not None for value in self.model_dump().values()):
            raise ValueError("At least one seat comfort field is required.")
        return self


class WindowControl(Wire):
    driver_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    passenger_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    rear_left_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    rear_right_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)

    @model_validator(mode="after")
    def one_field(self):
        if not any(value is not None for value in self.model_dump().values()):
            raise ValueError("At least one window field is required.")
        return self


Color = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]


class AmbientLight(Wire):
    ambient_light_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    ambient_color: Color | None = None

    @model_validator(mode="after")
    def one_field(self):
        if self.ambient_light_pct is None and self.ambient_color is None:
            raise ValueError("Ambient light percentage or color is required.")
        return self


# ---------------------------------------------------------------------------
# Declarative policy and field-level occupant ownership

CLIMATE_FIELDS: tuple[ControlField, ...] = (
    "cabin.passenger_temperature_c", "cabin.climate_on", "cabin.fan_pct", "cabin.circulation",
)
SEAT_FIELDS: tuple[ControlField, ...] = (
    "cabin.driver_heat_level", "cabin.passenger_heat_level",
    "cabin.driver_vent_level", "cabin.passenger_vent_level",
)
WINDOW_FIELDS: tuple[ControlField, ...] = (
    "cabin.driver_window_pct", "cabin.passenger_window_pct",
    "cabin.rear_left_window_pct", "cabin.rear_right_window_pct",
)
AMBIENT_FIELDS: tuple[ControlField, ...] = ("cabin.ambient_light_pct", "cabin.ambient_color")

# The driver is the vehicle owner in this simulation and may adjust all cabin
# zones; a passenger may only change passenger-zone comfort.  The same map is
# used by the handlers, so changing the product policy is a one-place change.
FIELD_SPEAKERS: dict[ControlField, frozenset[str]] = {
    "cabin.passenger_temperature_c": frozenset({"driver", "passenger"}),
    "cabin.climate_on": frozenset({"driver"}),
    "cabin.fan_pct": frozenset({"driver"}),
    "cabin.circulation": frozenset({"driver"}),
    "cabin.driver_heat_level": frozenset({"driver"}),
    "cabin.passenger_heat_level": frozenset({"driver", "passenger"}),
    "cabin.driver_vent_level": frozenset({"driver"}),
    "cabin.passenger_vent_level": frozenset({"driver", "passenger"}),
    "cabin.driver_window_pct": frozenset({"driver"}),
    "cabin.passenger_window_pct": frozenset({"driver", "passenger"}),
    "cabin.rear_left_window_pct": frozenset({"driver"}),
    "cabin.rear_right_window_pct": frozenset({"driver"}),
    "cabin.ambient_light_pct": frozenset({"driver"}),
    "cabin.ambient_color": frozenset({"driver"}),
}

# Comfort fields are safe while driving; windows are a parked-only operation to
# avoid an accidental opening at speed.  Ambient/seat changes are also allowed
# while driving, because they do not alter vehicle motion authority.
PARKED_ONLY = {
    "cabin_climate_set": False,
    "seat_comfort_set": False,
    "window_control_set": True,
    "ambient_light_set": False,
}

# Business facts/tasks may suggest these actions, but do not get a write grant:
# the trusted user turn or a separately confirmed parked task is still required.
SCENARIO_SCOPE = "deny"

CABIN_TOOLS = frozenset({"cabin_climate_set", "seat_comfort_set",
                         "window_control_set", "ambient_light_set"})
FIELD_LABELS: dict[str, str] = {
    "cabin.passenger_temperature_c": "副驾温度", "cabin.climate_on": "空调开关",
    "cabin.fan_pct": "风量", "cabin.circulation": "循环",
    "cabin.driver_heat_level": "主驾座椅加热", "cabin.passenger_heat_level": "副驾座椅加热",
    "cabin.driver_vent_level": "主驾座椅通风", "cabin.passenger_vent_level": "副驾座椅通风",
    "cabin.driver_window_pct": "主驾车窗", "cabin.passenger_window_pct": "副驾车窗",
    "cabin.rear_left_window_pct": "左后车窗", "cabin.rear_right_window_pct": "右后车窗",
    "cabin.ambient_light_pct": "氛围灯亮度", "cabin.ambient_color": "氛围灯颜色",
}


def _cabin(vehicle: Vehicle):
    return vehicle.cabin


def resolved_changes(tool: str, arguments: dict, vehicle: Vehicle) -> dict[ControlField, object]:
    """Resolve absolute and relative arguments against the latest trusted state.

    Relative changes never treat a missing/unknown current value as zero; they
    fail with ``unknown_state`` so the Executor does not commit a guessed value.
    """
    if tool == "cabin_climate_set":
        args = CabinClimate.model_validate(arguments)
        changes: dict[ControlField, object] = {}
        if args.passenger_temperature_c is not None:
            changes["cabin.passenger_temperature_c"] = args.passenger_temperature_c
        if args.passenger_temperature_delta_c is not None:
            current = _cabin(vehicle).passenger_temperature_c if _cabin(vehicle) else None
            if current is None:
                raise ToolFailure("unknown_state")
            value = current + args.passenger_temperature_delta_c
            if not 16 <= value <= 30:
                raise ToolFailure("temperature_out_of_range")
            changes["cabin.passenger_temperature_c"] = value
        if args.climate_on is not None:
            changes["cabin.climate_on"] = args.climate_on
        if args.fan_pct is not None:
            changes["cabin.fan_pct"] = args.fan_pct
        if args.fan_delta_pct is not None:
            current = _cabin(vehicle).fan_pct if _cabin(vehicle) else None
            if current is None:
                raise ToolFailure("unknown_state")
            value = current + args.fan_delta_pct
            if not 0 <= value <= 100:
                raise ToolFailure("fan_out_of_range")
            changes["cabin.fan_pct"] = value
        if args.circulation is not None:
            changes["cabin.circulation"] = args.circulation
        return changes
    if tool == "seat_comfort_set":
        args = SeatComfort.model_validate(arguments)
        return {f"cabin.{name}": value for name, value in args.model_dump().items()
                if value is not None}
    if tool == "window_control_set":
        args = WindowControl.model_validate(arguments)
        return {f"cabin.{name}": value for name, value in args.model_dump().items()
                if value is not None}
    if tool == "ambient_light_set":
        args = AmbientLight.model_validate(arguments)
        return {f"cabin.{name}": value for name, value in args.model_dump().items()
                if value is not None}
    raise ToolFailure("unsupported_tool")


def impact_text(changes: dict[ControlField, object]) -> str:
    parts: list[str] = []
    for field, value in changes.items():
        label = FIELD_LABELS.get(field, field)
        if field == "cabin.climate_on":
            parts.append(f"{label}{'开启' if value else '关闭'}")
        elif field == "cabin.circulation":
            parts.append(f"{label}{ {'fresh': '外循环', 'recirculate': '内循环', 'auto': '自动'}.get(str(value), value) }")
        elif field.endswith("_window_pct"):
            if value == 0:
                parts.append(f"{label}关闭")
            elif value == 100:
                parts.append(f"{label}全开")
            else:
                parts.append(f"{label}开度 {value}%")
        elif field == "cabin.ambient_light_pct":
            parts.append(f"{label} {value}%")
        elif field == "cabin.ambient_color":
            parts.append(f"{label} {value}")
        elif field.endswith("_heat_level") or field.endswith("_vent_level"):
            parts.append(f"{label} {value}档")
        elif field.endswith("temperature_c"):
            parts.append(f"{label} {value}°C")
        elif field.endswith("fan_pct"):
            parts.append(f"{label} {value}%")
        else:
            parts.append(f"{label} {value}")
    return "；".join(parts)


def fast_arguments(tool: str, text: str) -> dict | None:
    """Parse one complete clause into the tool's arguments, or return None."""
    parsed = {
        "cabin_climate_set": fast_cabin_climate,
        "seat_comfort_set": fast_seat_comfort,
        "window_control_set": fast_window_control,
        "ambient_light_set": fast_ambient_light,
    }.get(tool)
    if parsed is None:
        return None
    model = parsed(text)
    return model.model_dump(exclude_none=True) if model is not None else None


def _fields(values: dict[str, object]) -> tuple[ControlField, ...]:
    return tuple(name for name, value in values.items() if value is not None)  # type: ignore[misc]


def _ensure_fields_allowed(context: ToolContext, fields: tuple[ControlField, ...]) -> None:
    """Reject a mixed request atomically if any field belongs to another zone."""
    for name in fields:
        allowed = FIELD_SPEAKERS.get(name)
        if allowed is None or context.speaker not in allowed:
            raise ToolFailure("permission_denied")


def _apply(context: ToolContext, fields: dict[str, object], title: str, text: str) -> ToolResult:
    _ensure_fields_allowed(context, _fields(fields))
    context.update_vehicle(**context.vehicle.control_patch(fields))
    observed = datetime.now(UTC)
    return ToolResult(
        source="simulator", title=title, text=text,
        provenance=Provenance(kind="simulated", provider="simulator", observed_at=observed),
    )


async def cabin_climate(context: ToolContext, args: CabinClimate) -> ToolResult:
    values = resolved_changes("cabin_climate_set", args.model_dump(), context.vehicle)
    return _apply(context, values, "座舱空调", impact_text(values))


async def seat_comfort(context: ToolContext, args: SeatComfort) -> ToolResult:
    values = resolved_changes("seat_comfort_set", args.model_dump(), context.vehicle)
    return _apply(context, values, "座椅舒适", impact_text(values))


async def window_control(context: ToolContext, args: WindowControl) -> ToolResult:
    values = resolved_changes("window_control_set", args.model_dump(), context.vehicle)
    return _apply(context, values, "车窗", impact_text(values))


async def ambient_light(context: ToolContext, args: AmbientLight) -> ToolResult:
    values = resolved_changes("ambient_light_set", args.model_dump(), context.vehicle)
    return _apply(context, values, "氛围灯", impact_text(values))


async def cabin_status(context: ToolContext, args: Wire) -> ToolResult:
    cabin = context.vehicle.cabin
    if cabin is None:
        text = "座舱分区控制尚未设置（未知，不默认零）。"
    else:
        values = cabin.model_dump(exclude_none=True)
        text = "座舱状态：" + "，".join(f"{name}={value}" for name, value in values.items())
    return ToolResult(source="simulator", title="座舱状态", text=text,
                      provenance=Provenance(kind="simulated", provider="simulator",
                                            observed_at=datetime.now(UTC)))


# ---------------------------------------------------------------------------
# Trusted deterministic fast matching (only complete, unambiguous commands)


def _norm(text: str) -> str:
    return "".join(str(text).split()).strip("，。！？；,.!?; ")


_CN_NUMBER = {"零": 0, "一": 1, "二": 2, "三": 3}
_TEMP = re.compile(
    r"(?:请)?(?:把|将)?(?:副驾|副驾驶|乘客)(?:的)?(?:空调)?温度"
    r"(?:调到|调至|设为|设到|设定为|设定成|设置成|调成|设置为|设置到)?(?:到|成)?(\d{2})(?:摄氏度|度|℃)?"
)
_TEMP_DELTA = re.compile(
    r"(?:请)?(?:把|将)?(?:副驾|副驾驶|乘客)(?:的)?(?:空调)?温度"
    r"(调高|升高|提高|加|调低|降低|减|下调)(\d{1,2})(?:度|℃)?"
)
_AC = re.compile(r"(?:请)?(?:把|将)?空调(打开|开启|开|关闭|关掉|关)")
_AC_VERB = re.compile(r"(?:请)?(?:把|将)?(打开|开启|开|关闭|关掉|关)(?:一下)?空调")
_FAN = re.compile(
    r"(?:请)?(?:把|将)?(?:空调)?风量(?:调到|调至|设为|设到|设定为|设定成|设置成|调成|设置为|设置到)?"
    r"(?:到|成)?(\d{1,3})(?:%|％|percent)?"
)
_FAN_DELTA = re.compile(
    r"(?:请)?(?:把|将)?(?:空调)?风量(调高|增大|提高|加|调低|降低|减小|减|下调)"
    r"(\d{1,3})(?:%|％)?"
)
_CIRC = re.compile(r"(?:请)?(?:把|将)?(?:空调)?(?:切换到|切换|调成|调为|设为|打开|开启)?(内循环|外循环|自动循环)")
_CIRC_LOOP = re.compile(
    r"(?:请)?(?:把|将)?(?:空调)?循环(?:切换到|切换|调成|调为|设为|设成|打开|开启)?"
    r"(内循环|外循环|自动)")
_SEAT = re.compile(
    r"(?:请)?(?:把|将)?(主驾|副驾|主驾驶|副驾驶)(?:的)?(?:座椅)?(加热|通风)"
    r"(?:调到|调至|设为|设到|开到|打开|调成)(?:到)?([0-3一二三])(?:档|级)?"
)
_SEAT_MIXED = re.compile(
    r"(?:请)?(?:把|将)?(主驾|副驾)(?:和|与|、)(主驾|副驾)(?:的)?(?:座椅)?(加热|通风)"
    r"(?:都|一起)?(?:调到|调成|设为|设到)([0-3一二三])(?:档|级)?"
)
_WINDOW = re.compile(
    r"(?:请)?(?:把|将)?(主驾|副驾|左后|右后)(?:的)?车窗"
    r"(?:开度|打开|关闭|调到|调至|设为|设到|开到|调成|打开到)?(?:到|成)?(\d{1,3})(?:%|％)?"
)
_WINDOW_VERB = re.compile(r"(?:请)?(?:把|将)?(打开|关闭|关掉|开)(主驾|副驾|左后|右后)(?:的)?车窗")
_AMBIENT = re.compile(
    r"(?:请)?(?:把|将)?氛围灯(?:亮度)?"
    r"(?:调到|调至|设为|设到|调成|打开|开启|关闭)?(?:到|成)?(\d{1,3})(?:%|％)?"
)
_AMBIENT_VERB = re.compile(r"(?:请)?(?:把|将)?(打开|开启|关闭|关掉)(?:氛围灯)")
_AMBIENT_COLOR = re.compile(
    r"(?:请)?(?:把|将)?氛围灯(?:颜色)?(?:调成|调至|调为|设为|换成|变成|改成)"
    r"(红|蓝|绿|紫|白|橙|青|粉|黄)(?:色)?"
)
# UI preset phrases use product palette values. Keep the generic colour words
# above stable for direct language, and map the explicit product presets here.
_AMBIENT_UI_COLOR = re.compile(
    r"(?:请)?(?:把|将)?氛围灯颜色(?:调为|调成|设为)"
    r"(暖橙|青绿|冰蓝|暖白|橙色|青绿色|蓝色|白色)")
_ZONE = {"主驾": "driver", "主驾驶": "driver", "副驾": "passenger", "副驾驶": "passenger",
         "左后": "rear_left", "右后": "rear_right"}
_COLOR = {"红": "#FF0000", "蓝": "#0000FF", "绿": "#00AA00", "紫": "#8000FF",
          "白": "#FFFFFF", "橙": "#FF8800", "青": "#00AACC", "粉": "#FF66AA", "黄": "#FFD700"}
_UI_COLOR = {"暖橙": "#FF8C42", "橙色": "#FF8C42", "青绿": "#35D0A5", "青绿色": "#35D0A5",
             "冰蓝": "#4C9EFF", "蓝色": "#4C9EFF", "暖白": "#F4F8FB", "白色": "#F4F8FB"}


def _level(value: str) -> int | None:
    if value in _CN_NUMBER:
        return _CN_NUMBER[value]
    return int(value) if value.isdigit() else None


def _seat_match(text: str):
    if match := _SEAT_MIXED.fullmatch(text):
        first, second, kind, raw = match.groups()
        level = _level(raw)
        if level is None:
            return None
        field = "heat_level" if kind == "加热" else "vent_level"
        values = {f"{_ZONE[first]}_{field}": level, f"{_ZONE[second]}_{field}": level}
        return SeatComfort(**values)
    if match := _SEAT.fullmatch(text):
        zone, kind, raw = match.groups()
        level = _level(raw)
        if level is None:
            return None
        name = f"{_ZONE[zone]}_{'heat' if kind == '加热' else 'vent'}_level"
        return SeatComfort(**{name: level})
    return None


def fast_cabin_climate(text: str):
    text = _norm(text)
    if match := _TEMP.fullmatch(text):
        return CabinClimate(passenger_temperature_c=int(match.group(1)))
    if match := _TEMP_DELTA.fullmatch(text):
        sign = -1 if match.group(1) in {"调低", "降低", "减", "下调"} else 1
        return CabinClimate(passenger_temperature_delta_c=sign * int(match.group(2)))
    if match := _AC.fullmatch(text):
        return CabinClimate(climate_on=match.group(1) in {"打开", "开启", "开"})
    if match := _AC_VERB.fullmatch(text):
        return CabinClimate(climate_on=match.group(1) in {"打开", "开启", "开"})
    if match := _FAN.fullmatch(text):
        return CabinClimate(fan_pct=int(match.group(1)))
    if match := _FAN_DELTA.fullmatch(text):
        sign = -1 if match.group(1) in {"调低", "降低", "减小", "减", "下调"} else 1
        return CabinClimate(fan_delta_pct=sign * int(match.group(2)))
    if match := _CIRC.fullmatch(text):
        return CabinClimate(circulation={"内循环": "recirculate", "外循环": "fresh",
                                          "自动循环": "auto"}[match.group(1)])
    if match := _CIRC_LOOP.fullmatch(text):
        return CabinClimate(circulation={"内循环": "recirculate", "外循环": "fresh",
                                          "自动": "auto"}[match.group(1)])
    return None


def fast_seat_comfort(text: str):
    return _seat_match(_norm(text))


def fast_window_control(text: str):
    text = _norm(text)
    if match := _WINDOW.fullmatch(text):
        zone, raw = match.groups()
        pct = int(raw)
        name = {"主驾": "driver_window_pct", "副驾": "passenger_window_pct",
                "左后": "rear_left_window_pct", "右后": "rear_right_window_pct"}[zone]
        return WindowControl(**{name: pct})
    if match := _WINDOW_VERB.fullmatch(text):
        verb, zone = match.groups()
        name = {"主驾": "driver_window_pct", "副驾": "passenger_window_pct",
                "左后": "rear_left_window_pct", "右后": "rear_right_window_pct"}[zone]
        return WindowControl(**{name: 100 if verb == "打开" else 0})
    return None


def fast_ambient_light(text: str):
    text = _norm(text)
    if match := _AMBIENT.fullmatch(text):
        return AmbientLight(ambient_light_pct=int(match.group(1)))
    if match := _AMBIENT_UI_COLOR.fullmatch(text):
        return AmbientLight(ambient_color=_UI_COLOR[match.group(1)])
    if match := _AMBIENT_COLOR.fullmatch(text):
        return AmbientLight(ambient_color=_COLOR[match.group(1)])
    if match := _AMBIENT_VERB.fullmatch(text):
        return AmbientLight(ambient_light_pct=100 if match.group(1) in {"打开", "开启"} else 0)
    return None


# ---------------------------------------------------------------------------
# Registration


def _write_policy(name: str, fields: tuple[ControlField, ...]) -> ActionPolicy:
    return ActionPolicy(tool=name, risk="simulated_write", permission="explicit_request",
                        scenario=SCENARIO_SCOPE, fields=fields)


def _write_access(name: str, fields: tuple[ControlField, ...]) -> WriteAccess:
    return WriteAccess(policy=_write_policy(name, fields),
                       speakers=frozenset({"driver", "passenger"}),
                       parked_only=PARKED_ONLY[name])


def register(registry: Registry) -> None:
    """Register all cabin tools through the single central WriteAccess gate."""
    registry.register(Tool(
        "cabin_climate_set", Domain.VEHICLE,
        "Set passenger temperature, AC power, fan percentage or air circulation. "
        "Every changed field is a ControlField; field ownership is rechecked by the handler.",
        CabinClimate, cabin_climate, write_access=_write_access("cabin_climate_set", CLIMATE_FIELDS),
        fast_match=fast_cabin_climate,
    ))
    registry.register(Tool(
        "seat_comfort_set", Domain.VEHICLE,
        "Set driver/passenger seat heating or ventilation levels 0-3.",
        SeatComfort, seat_comfort, write_access=_write_access("seat_comfort_set", SEAT_FIELDS),
        fast_match=fast_seat_comfort,
    ))
    registry.register(Tool(
        "window_control_set", Domain.VEHICLE,
        "Set individual window opening percentages 0-100; parked-only for safety.",
        WindowControl, window_control, write_access=_write_access("window_control_set", WINDOW_FIELDS),
        fast_match=fast_window_control,
    ))
    registry.register(Tool(
        "ambient_light_set", Domain.VEHICLE,
        "Set ambient light brightness 0-100 percent and RGB colour.",
        AmbientLight, ambient_light, write_access=_write_access("ambient_light_set", AMBIENT_FIELDS),
        fast_match=fast_ambient_light,
    ))
    registry.register(Tool(
        "cabin_status", Domain.VEHICLE,
        "Read the current optional cabin controls without changing them.",
        Wire, cabin_status, scenario_read=True,
    ))
