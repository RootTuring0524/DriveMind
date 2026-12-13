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

from drivemind.contracts import ControlField, Domain, Provenance, ToolResult, Wire
from drivemind.contracts_v4 import ActionPolicy
from drivemind.core.registry import Registry, Tool, ToolFailure, WriteAccess
from drivemind.core.state import ToolContext

# ---------------------------------------------------------------------------
# Models


class CabinClimate(Wire):
    passenger_temperature_c: int | None = Field(default=None, ge=16, le=30, strict=True)
    climate_on: bool | None = None
    fan_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    circulation: Literal["fresh", "recirculate", "auto"] | None = None

    @model_validator(mode="after")
    def one_field(self):
        if not any(value is not None for value in self.model_dump().values()):
            raise ValueError("At least one cabin climate field is required.")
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
    values = {
        "cabin.passenger_temperature_c": args.passenger_temperature_c,
        "cabin.climate_on": args.climate_on,
        "cabin.fan_pct": args.fan_pct,
        "cabin.circulation": args.circulation,
    }
    parts: list[str] = []
    if args.passenger_temperature_c is not None:
        parts.append(f"副驾温度已设为 {args.passenger_temperature_c}°C")
    if args.climate_on is not None:
        parts.append("空调已开启" if args.climate_on else "空调已关闭")
    if args.fan_pct is not None:
        parts.append(f"风量已设为 {args.fan_pct}%")
    if args.circulation is not None:
        parts.append({"fresh": "已切换外循环", "recirculate": "已切换内循环",
                      "auto": "循环已设为自动"}[args.circulation])
    return _apply(context, values, "座舱空调", "；".join(parts))


async def seat_comfort(context: ToolContext, args: SeatComfort) -> ToolResult:
    values = {f"cabin.{name}": value for name, value in args.model_dump().items()
              if value is not None}
    labels = {"driver_heat_level": "主驾加热", "passenger_heat_level": "副驾加热",
              "driver_vent_level": "主驾通风", "passenger_vent_level": "副驾通风"}
    parts = [f"{labels[name]}已设为 {value}档" for name, value in args.model_dump().items()
             if value is not None]
    return _apply(context, values, "座椅舒适", "；".join(parts))


async def window_control(context: ToolContext, args: WindowControl) -> ToolResult:
    values = {f"cabin.{name}": value for name, value in args.model_dump().items()
              if value is not None}
    labels = {"driver_window_pct": "主驾车窗", "passenger_window_pct": "副驾车窗",
              "rear_left_window_pct": "左后车窗", "rear_right_window_pct": "右后车窗"}
    parts = [f"{labels[name]}开度 {value}%" for name, value in args.model_dump().items()
             if value is not None]
    return _apply(context, values, "车窗", "；".join(parts))


async def ambient_light(context: ToolContext, args: AmbientLight) -> ToolResult:
    values = {f"cabin.{name}": value for name, value in args.model_dump().items()
              if value is not None}
    parts: list[str] = []
    if args.ambient_light_pct is not None:
        parts.append(f"氛围灯亮度 {args.ambient_light_pct}%")
    if args.ambient_color is not None:
        parts.append(f"颜色 {args.ambient_color}")
    return _apply(context, values, "氛围灯", "；".join(parts))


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
    r"(?:调到|调至|设为|设到|调成|设置为|设置到)?(?:到|成)?(\d{2})(?:度|℃)?"
)
_AC = re.compile(r"(?:请)?(?:把|将)?空调(打开|开启|开|关闭|关掉|关)")
_AC_VERB = re.compile(r"(?:请)?(?:把|将)?(打开|开启|开|关闭|关掉|关)(?:一下)?空调")
_FAN = re.compile(
    r"(?:请)?(?:把|将)?(?:空调)?风量(?:调到|调至|设为|设到|调成|设置为|设置到)?"
    r"(?:到|成)?(\d{1,3})(?:%|％|percent)?"
)
_CIRC = re.compile(r"(?:请)?(?:把|将)?(?:空调)?(?:切换到|调成|设为|打开|开启)?(内循环|外循环|自动循环)")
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
    r"(?:请)?(?:把|将)?氛围灯(?:颜色)?(?:调成|调至|设为|换成|变成|改成)"
    r"(红|蓝|绿|紫|白|橙|青|粉|黄)(?:色)?"
)
_ZONE = {"主驾": "driver", "主驾驶": "driver", "副驾": "passenger", "副驾驶": "passenger",
         "左后": "rear_left", "右后": "rear_right"}
_COLOR = {"红": "#FF0000", "蓝": "#0000FF", "绿": "#00AA00", "紫": "#8000FF",
          "白": "#FFFFFF", "橙": "#FF8800", "青": "#00AACC", "粉": "#FF66AA", "黄": "#FFD700"}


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
    if match := _AC.fullmatch(text):
        return CabinClimate(climate_on=match.group(1) in {"打开", "开启", "开"})
    if match := _AC_VERB.fullmatch(text):
        return CabinClimate(climate_on=match.group(1) in {"打开", "开启", "开"})
    if match := _FAN.fullmatch(text):
        return CabinClimate(fan_pct=int(match.group(1)))
    if match := _CIRC.fullmatch(text):
        return CabinClimate(circulation={"内循环": "recirculate", "外循环": "fresh",
                                          "自动循环": "auto"}[match.group(1)])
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
