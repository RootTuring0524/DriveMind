"""DSH-owned cabin control tools over the frozen authoritative Vehicle.

The frozen architecture deliberately leaves the central write-policy registry to
Codex.  This module supplies the domain tools and an explicit ``ActionPolicy``
for each new ControlField; once the core policy registry is extended with these
names (a two-line change requested in the handover), the existing Executor,
confirmation and transaction path handles them without a second vehicle state.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from drivemind.contracts import ControlField, Domain, Provenance, ToolResult, Wire
from drivemind.contracts_v4 import ActionPolicy
from drivemind.core.registry import Registry, Tool
from drivemind.core.state import ToolContext


@dataclass(frozen=True)
class ControlTool(Tool):
    """Tool with an explicit service-owned ControlField policy declaration."""

    fields: tuple[ControlField, ...] = ()

    @property
    def policy(self) -> ActionPolicy:
        return ActionPolicy(tool=self.name, risk="simulated_write", permission="explicit_request",
                            scenario="deny", fields=self.fields)


class CabinClimate(Wire):
    passenger_temperature_c: int | None = Field(default=None, ge=16, le=30, strict=True)
    climate_on: bool | None = None
    fan_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    circulation: Literal["fresh", "recirculate", "auto"] | None = None

    @model_validator(mode="after")
    def at_least_one(self):
        if not any(value is not None for value in self.model_dump().values()):
            raise ValueError("At least one cabin climate field is required.")
        return self


class SeatComfort(Wire):
    driver_heat_level: int | None = Field(default=None, ge=0, le=3, strict=True)
    passenger_heat_level: int | None = Field(default=None, ge=0, le=3, strict=True)
    driver_vent_level: int | None = Field(default=None, ge=0, le=3, strict=True)
    passenger_vent_level: int | None = Field(default=None, ge=0, le=3, strict=True)

    @model_validator(mode="after")
    def at_least_one(self):
        if not any(value is not None for value in self.model_dump().values()):
            raise ValueError("At least one seat comfort field is required.")
        return self


class WindowControl(Wire):
    driver_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    passenger_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    rear_left_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    rear_right_window_pct: int | None = Field(default=None, ge=0, le=100, strict=True)

    @model_validator(mode="after")
    def at_least_one(self):
        if not any(value is not None for value in self.model_dump().values()):
            raise ValueError("At least one window field is required.")
        return self


Color = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]


class AmbientLight(Wire):
    ambient_light_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    ambient_color: Color | None = None

    @model_validator(mode="after")
    def at_least_one(self):
        if self.ambient_light_pct is None and self.ambient_color is None:
            raise ValueError("Ambient light percentage or color is required.")
        return self


def _apply(context: ToolContext, changes: dict[str, object], title: str, text: str) -> ToolResult:
    context.update_vehicle(**context.vehicle.control_patch(changes))
    observed = datetime.now(UTC)
    return ToolResult(source="simulator", title=title, text=text,
                      provenance=Provenance(kind="simulated", provider="simulator",
                                            observed_at=observed))


async def cabin_climate(context: ToolContext, args: CabinClimate) -> ToolResult:
    fields = {
        "cabin.passenger_temperature_c": args.passenger_temperature_c,
        "cabin.climate_on": args.climate_on,
        "cabin.fan_pct": args.fan_pct,
        "cabin.circulation": args.circulation,
    }
    changes = {name: value for name, value in fields.items() if value is not None}
    parts = []
    if args.passenger_temperature_c is not None:
        parts.append(f"副驾温度已设为 {args.passenger_temperature_c}°C")
    if args.climate_on is not None:
        parts.append("空调已开启" if args.climate_on else "空调已关闭")
    if args.fan_pct is not None:
        parts.append(f"风量已设为 {args.fan_pct}%")
    if args.circulation is not None:
        parts.append({"fresh": "已切换外循环", "recirculate": "已切换内循环",
                      "auto": "循环已设为自动"}[args.circulation])
    return _apply(context, changes, "座舱空调", "；".join(parts))


async def seat_comfort(context: ToolContext, args: SeatComfort) -> ToolResult:
    fields = {f"cabin.{name}": value for name, value in args.model_dump().items()
              if value is not None}
    labels = {"driver_heat_level": "主驾加热", "passenger_heat_level": "副驾加热",
              "driver_vent_level": "主驾通风", "passenger_vent_level": "副驾通风"}
    parts = [f"{labels[name]}已设为 {value}档" for name, value in args.model_dump().items()
             if value is not None]
    return _apply(context, fields, "座椅舒适", "；".join(parts))


async def window_control(context: ToolContext, args: WindowControl) -> ToolResult:
    fields = {f"cabin.{name}": value for name, value in args.model_dump().items()
              if value is not None}
    labels = {"driver_window_pct": "主驾车窗", "passenger_window_pct": "副驾车窗",
              "rear_left_window_pct": "左后车窗", "rear_right_window_pct": "右后车窗"}
    parts = [f"{labels[name]}开度 {value}%" for name, value in args.model_dump().items()
             if value is not None]
    return _apply(context, fields, "车窗", "；".join(parts))


async def ambient_light(context: ToolContext, args: AmbientLight) -> ToolResult:
    fields = {f"cabin.{name}": value for name, value in args.model_dump().items()
              if value is not None}
    parts = []
    if args.ambient_light_pct is not None:
        parts.append(f"氛围灯亮度 {args.ambient_light_pct}%")
    if args.ambient_color is not None:
        parts.append(f"颜色 {args.ambient_color}")
    return _apply(context, fields, "氛围灯", "；".join(parts))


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


def register(registry: Registry) -> None:
    """Register cabin controls; central policy integration is requested from Codex."""
    tools = (
        ControlTool(
            "cabin_climate_set", Domain.VEHICLE,
            "Set passenger temperature, AC power, fan percentage or air circulation. "
            "Each changed field is a ControlField and is audited by the Executor.",
            CabinClimate, cabin_climate,
            fields=("cabin.passenger_temperature_c", "cabin.climate_on", "cabin.fan_pct",
                    "cabin.circulation"),
        ),
        ControlTool(
            "seat_comfort_set", Domain.VEHICLE,
            "Set driver/passenger seat heating or ventilation levels 0-3.",
            SeatComfort, seat_comfort,
            fields=("cabin.driver_heat_level", "cabin.passenger_heat_level",
                    "cabin.driver_vent_level", "cabin.passenger_vent_level"),
        ),
        ControlTool(
            "window_control_set", Domain.VEHICLE,
            "Set individual window opening percentages 0-100.",
            WindowControl, window_control,
            fields=("cabin.driver_window_pct", "cabin.passenger_window_pct",
                    "cabin.rear_left_window_pct", "cabin.rear_right_window_pct"),
        ),
        ControlTool(
            "ambient_light_set", Domain.VEHICLE,
            "Set ambient light brightness 0-100 percent and RGB colour.",
            AmbientLight, ambient_light,
            fields=("cabin.ambient_light_pct", "cabin.ambient_color"),
        ),
        Tool(
            "cabin_status", Domain.VEHICLE,
            "Read the current optional cabin controls without changing them.",
            Wire, cabin_status,
        ),
    )
    for tool in tools:
        registry.register(tool)
