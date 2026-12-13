"""Baseline vehicle, weather and music tool registrations."""

from typing import Literal

from pydantic import Field, model_validator

from drivemind.contracts import Domain, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext
from .music import register_music_tools
from .weather import WeatherLookup


class Temperature(Wire):
    value: int | None = Field(default=None, ge=16, le=30, strict=True)
    delta: int | None = Field(default=None, ge=-14, le=14, strict=True)

    @model_validator(mode="after")
    def one_value(self):
        if (self.value is None) == (self.delta is None):
            raise ValueError("Give exactly one of value or delta.")
        return self


class Volume(Wire):
    value: int = Field(ge=0, le=100, strict=True)


class VolumeDelta(Wire):
    delta: int = Field(ge=-50, le=50, strict=True)


class Climate(Wire):
    mode: Literal["comfort", "fan", "dry"]


class City(Wire):
    city: str = Field(min_length=1, max_length=30)


class Music(Wire):
    action: Literal["play", "pause"]


async def temperature(context: ToolContext, args: Temperature) -> ToolResult:
    value = args.value if args.value is not None else context.vehicle.temperature_c + args.delta
    if not 16 <= value <= 30:
        raise ToolFailure("temperature_out_of_bounds")
    context.update_vehicle(temperature_c=value)
    return ToolResult(source="simulator", title="空调温度", text=f"主驾温度已设为 {value}°C")


async def volume(context: ToolContext, args: Volume) -> ToolResult:
    context.update_vehicle(volume=args.value)
    return ToolResult(source="simulator", title="座舱音量", text=f"音量已设为 {args.value}%")


async def volume_adjust(context: ToolContext, args: VolumeDelta) -> ToolResult:
    value = context.vehicle.volume + args.delta
    if not 0 <= value <= 100:
        raise ToolFailure("volume_out_of_bounds")
    context.update_vehicle(volume=value)
    return ToolResult(source="simulator", title="座舱音量", text=f"音量已调到 {value}%")


async def climate(context: ToolContext, args: Climate) -> ToolResult:
    context.update_vehicle(climate=args.mode)
    label = {"comfort": "舒适", "fan": "通风", "dry": "除湿"}[args.mode]
    return ToolResult(source="simulator", title="空调模式", text=f"已切换至{label}模式")


async def playback(context: ToolContext, args: Music) -> ToolResult:
    playing = args.action == "play"
    context.update_vehicle(playing=playing)
    return ToolResult(source="mock", title="模拟音乐", text="已启动模拟播放" if playing else "已暂停模拟播放")


async def vehicle_status(context: ToolContext, args: Wire) -> ToolResult:
    vehicle = context.vehicle
    return ToolResult(
        source="simulator", title="车辆状态", temperature_c=vehicle.temperature_c,
        text=f"当前主驾温度 {vehicle.temperature_c}°C，音量 {vehicle.volume}%",
    )


def register_base_tools(registry: Registry, lookup: WeatherLookup) -> None:
    async def weather(context: ToolContext, args: City) -> ToolResult:
        return await lookup(args.city)

    for tool in (
        Tool("temperature_set", Domain.VEHICLE, "Set driver temperature (Celsius) or apply a signed delta to current state.", Temperature, temperature),
        Tool("volume_set", Domain.VEHICLE, "Set cockpit volume percentage.", Volume, volume),
        Tool("volume_adjust", Domain.VEHICLE, "Raise or lower cockpit volume by a signed delta percentage.", VolumeDelta, volume_adjust),
        Tool("climate_mode", Domain.VEHICLE, "Set comfort, ventilation (fan) or dehumidification (dry).", Climate, climate),
        Tool("vehicle_status", Domain.VEHICLE, "Read current vehicle temperature and volume.", Wire, vehicle_status),
        Tool("weather_lookup", Domain.WEATHER, "Get current weather for the named city.", City, weather),
        Tool("music_playback", Domain.MUSIC, "Play or pause simulated music.", Music, playback),
    ):
        registry.register(tool)
    register_music_tools(registry)
