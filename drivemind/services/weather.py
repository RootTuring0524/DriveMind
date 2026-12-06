"""Fixture and AMap weather providers with explicit provenance."""

import asyncio
from collections.abc import Awaitable, Callable

import httpx

from drivemind.config import Settings
from drivemind.contracts import Mode, ToolResult
from drivemind.core.registry import ToolFailure

from .amap import async_client
from .common import tool_budget
from .fixtures import load as load_fixture
from .fixtures import resolve_query_city

#: Self-authored deterministic mock weather for every fixture city (contest/dev).
_WEATHER_ROWS = load_fixture("weather")
FIXTURES = {
    str(city): (str(row["condition"]), str(row["description"]), int(row["temperature"]))
    for city, row in _WEATHER_ROWS.items()
}
WeatherLookup = Callable[[str], Awaitable[ToolResult]]


def weather_kind(description: str) -> str:
    if "雪" in description:
        return "snow"
    if "雨" in description:
        return "rain"
    if "云" in description or "阴" in description:
        return "cloudy"
    if "晴" in description:
        return "clear"
    return "unknown"


def result(city: str, description: str, temperature: int, condition: str, source: str, reason=None,
           note: str | None = None) -> ToolResult:
    text = f"{description}，{temperature}°C"
    if note:
        text = f"{text}（{note}）"
    return ToolResult(
        source=source, title=f"{city}天气", text=text, weather=condition,
        degraded=reason is not None, detail=reason,
    )


def fixture(city: str, reason: str | None = None, note: str | None = None) -> ToolResult:
    if city not in FIXTURES:
        raise ToolFailure("weather_unavailable")
    condition, description, temperature = FIXTURES[city]
    return result(city, description, temperature, condition, "mock", reason, note)


class Weather:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def __call__(self, city: str) -> ToolResult:
        raw_city = city.strip()
        if self.settings.mode != Mode.LIVE:
            # Mock/contest current-location handling. Live mode below never uses
            # this resolver: real location/weather stays on the provider path.
            resolution = resolve_query_city(None, raw_city)
            if resolution.city is not None and resolution.origin in {"current_location", "landmark"}:
                return fixture(resolution.city, note=resolution.note)
        city = raw_city.removesuffix("市")
        if self.settings.mode != Mode.LIVE:
            return fixture(city)
        if not self.settings.amap_web_key.get_secret_value():
            return fixture(city, "amap_not_configured")
        try:
            # Keep the labelled fallback inside the executor deadline; the
            # internal budget scales with the configured live/dev/contest value.
            async with asyncio.timeout(tool_budget(self.settings)):
                return await self.lookup(city)
        except (TimeoutError, httpx.HTTPError, KeyError, IndexError, ValueError, TypeError, AttributeError, ToolFailure):
            return fixture(city, "amap_unavailable")

    async def lookup(self, city: str) -> ToolResult:
        key = self.settings.amap_web_key.get_secret_value()
        async with async_client(base_url="https://restapi.amap.com", timeout=self.settings.timeout_s) as client:
            geocode = await self._get(client, "/v3/geocode/geo", key=key, address=city)
            matches = tuple(item for item in geocode["geocodes"] if (
                isinstance(item.get("city"), str) and item["city"].removesuffix("市") == city
                and item.get("level") in {"市", "省"}
            ))
            codes = {item["adcode"] for item in matches}
            if len(codes) != 1:
                raise ToolFailure("weather_city_ambiguous")
            weather = await self._get(client, "/v3/weather/weatherInfo", key=key, city=codes.pop(), extensions="base")
            row = weather["lives"][0]
            if row["city"].removesuffix("市") != city:
                raise ToolFailure("weather_city_mismatch")
            condition = weather_kind(row["weather"])
            return result(city, row["weather"], int(row["temperature"]), condition, "real")

    @staticmethod
    async def _get(client, path: str, **parameters) -> dict:
        response = await client.get(path, params=parameters)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or data.get("status") != "1":
            raise ToolFailure("amap_unavailable")
        return data
