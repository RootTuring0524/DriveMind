"""Fixture and AMap weather providers with explicit provenance."""

import asyncio
from collections.abc import Awaitable, Callable

import httpx

from drivemind.config import Settings
from drivemind.contracts import Mode, ToolResult
from drivemind.core.registry import ToolFailure

FIXTURES = {
    "上海": ("rain", "小雨", 19),
    "北京": ("clear", "晴", 16),
    "杭州": ("cloudy", "多云", 21),
    "广州": ("rain", "雷阵雨", 26),
    "成都": ("cloudy", "多云", 20),
    "深圳": ("clear", "晴", 27),
}
WeatherLookup = Callable[[str], Awaitable[ToolResult]]
_STOCK_ASYNC_CLIENT = httpx.AsyncClient


def async_client(**kwargs) -> httpx.AsyncClient:
    """Force IPv4 connect for the real AMap client (see ``amap.async_client``).

    The local dual-stack network advertises IPv6 for the AMap endpoints without
    a working IPv6 route, which otherwise burns seconds per weather request.
    Tests that monkeypatch ``httpx.AsyncClient`` still get their substitute.
    """
    if httpx.AsyncClient is _STOCK_ASYNC_CLIENT and "transport" not in kwargs:
        kwargs["transport"] = httpx.AsyncHTTPTransport(local_address="0.0.0.0")
    return httpx.AsyncClient(**kwargs)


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


def result(city: str, description: str, temperature: int, condition: str, source: str, reason=None) -> ToolResult:
    return ToolResult(
        source=source, title=f"{city}天气", text=f"{description}，{temperature}°C", weather=condition,
        degraded=reason is not None, detail=reason,
    )


def fixture(city: str, reason: str | None = None) -> ToolResult:
    if city not in FIXTURES:
        raise ToolFailure("weather_unavailable")
    condition, description, temperature = FIXTURES[city]
    return result(city, description, temperature, condition, "mock", reason)


class Weather:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def __call__(self, city: str) -> ToolResult:
        city = city.strip().removesuffix("市")
        if self.settings.mode != Mode.LIVE:
            return fixture(city)
        if not self.settings.amap_web_key.get_secret_value():
            return fixture(city, "amap_not_configured")
        try:
            # Reserve time within the executor deadline for an explicit fallback.
            async with asyncio.timeout(self.settings.timeout_s * 0.8):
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
