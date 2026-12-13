"""Fixture and AMap weather providers with explicit provenance and freshness.

Every result carries a ``Provenance`` record (source/provider/observed_at/
valid_until/degraded/unknowns), so a caller can tell a live observation from a
simulated fixture, see when the value was obtained and whether it is still
considered current.

The frozen ``WeatherCondition`` enum is intentionally not extended.  Phenomena
the enum cannot express safely (fog, thunder, sleet, haze, dust, gale...) map to
``unknown`` and ``weather`` becomes an explicit unknown in the result
provenance; the original phenomenon is stated in the user text.  Thunder-rain
keeps the safe ``rain`` enum value but the text still exposes the detail.  A
conditional action is therefore never performed on an unsafe guess.

The weather tool keeps its frozen step-level result shape: ``data`` stays
``None`` so the A5 interface resolves the seeded step ID (``s1``) rather than an
item entry.  The typed classification is exposed through the module helpers
(``weather_kind``/``condition_detail``) for callers that need the detail.

Only AMap's current-observation endpoint (``extensions=base``) is used: no
forecast is requested or invented.  ``forecast`` is an explicit unknown on every
result.  Live failures fall back to the self-authored fixture with
``degraded=True`` and a text note that the simulated value is not a live
observation; its observation time is the request time, never a provider time.
"""

import asyncio
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone

import httpx

from drivemind.config import Settings
from drivemind.contracts import Mode, Provenance, ToolResult, WeatherCondition
from drivemind.core.registry import ToolFailure

from .amap import async_client
from .common import tool_budget
from .fixtures import load as load_fixture
from .fixtures import resolve_query_city

PROVIDER = "fixture-weather"
LIVE_PROVIDER = "amap"
#: Self-authored catalogue version for the simulated fixture rows.
MOCK_CATALOG_VERSION = "w05-mock-1"
#: How long a current observation is considered usable by the product/executor.
#: This is an explicit freshness policy, not a claim about the provider update
#: rate; the executor blocks conditional actions after ``valid_until``.
WEATHER_FRESHNESS = timedelta(minutes=60)
#: China Standard Time is a fixed +08:00 offset (no daylight saving), so AMap's
#: naive ``reporttime`` values can be interpreted without a tzdata dependency.
CST = timezone(timedelta(hours=8))

#: Self-authored deterministic mock weather for every fixture city (contest/dev).
_WEATHER_ROWS = load_fixture("weather")
FIXTURES = {
    str(city): (str(row["condition"]), str(row["description"]), int(row["temperature"]))
    for city, row in _WEATHER_ROWS.items()
}
WeatherLookup = Callable[[str], Awaitable[ToolResult]]

#: Phenomena the frozen enum cannot classify safely; mapped to ``unknown``.
_UNSAFE_PHENOMENA = ("雨夹雪", "冻雨", "冰粒", "冰雹", "雾", "霾", "沙尘", "浮尘", "扬沙", "大风", "飑")
#: Thunder-rain still contains rain, so the safe ``rain`` enum value is kept.
_THUNDER_RAIN = ("雷阵雨", "雷雨", "雷暴")


def weather_kind(description: str) -> WeatherCondition:
    """Map a provider phenomenon to the frozen weather enum.

    ``unknown`` is returned for phenomena the contract cannot represent safely
    (fog/thunder/sleet/haze/gale...); the original text stays available through
    :func:`condition_detail` and in the user-facing result text.
    """
    text = (description or "").strip()
    if not text:
        return "unknown"
    if any(marker in text for marker in _THUNDER_RAIN):
        return "rain"
    if any(marker in text for marker in _UNSAFE_PHENOMENA):
        return "unknown"
    if "雷" in text:
        return "unknown"
    if "雪" in text:
        return "snow"
    if "雨" in text:
        return "rain"
    if "云" in text or "阴" in text:
        return "cloudy"
    if "晴" in text:
        return "clear"
    return "unknown"


def condition_mapped(description: str) -> bool:
    """True only when the phenomenon maps safely to a known enum value."""
    return weather_kind(description) != "unknown"


def condition_detail(description: str) -> tuple[WeatherCondition, str, bool]:
    """Return ``(enum, original phenomenon, safely_mapped)`` for a description.

    The frozen enum never grows; fog/sleet/thunder keep ``unknown`` (except
    thunder-rain, which safely stays ``rain``) and the original text is returned
    unchanged as the typed detail for user text or other adapters.
    """
    text = (description or "").strip() or "未知"
    kind = weather_kind(text)
    return kind, text, kind != "unknown"


def _dedupe(values: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(value for value in values if value))


def _provenance(source: str, observed_at: datetime, *, degraded: bool,
                unknowns: tuple[str, ...]) -> Provenance:
    real = source == "real"
    return Provenance(
        kind="real" if real else "simulated",
        provider=LIVE_PROVIDER if real else PROVIDER,
        observed_at=observed_at,
        valid_until=observed_at + WEATHER_FRESHNESS,
        degraded=degraded,
        unknowns=_dedupe(unknowns),
    )


def _report_time(value: object) -> datetime | None:
    """Parse AMap's naive ``reporttime`` (China Standard Time); never invent it."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.strptime(value.strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return parsed.replace(tzinfo=CST)


def result(city: str, description: str, temperature: int, condition: WeatherCondition,
           source: str, reason: str | None = None, note: str | None = None, *,
           observed_at: datetime | None = None,
           measured_at_known: bool = False) -> ToolResult:
    """Build one validated weather result with provenance.

    ``observed_at`` is when this tool obtained the value (the provider report
    time when AMap returns one, otherwise the receipt time).  ``measured_at_known``
    records whether that timestamp is the actual meteorological measurement time;
    when it is not, ``report_time`` stays an explicit unknown.  The result keeps
    ``data=None`` so the frozen step-level view resolution is unchanged.
    """
    observed = observed_at if observed_at is not None else datetime.now(UTC)
    if observed_at is None and source == "real":
        measured_at_known = False
    mapped = condition_mapped(description)
    if condition == "unknown" or not mapped:
        mapped = False
    unknowns: list[str] = ["forecast"]
    if source == "mock":
        # A fixture is not a provider observation: live weather and the real
        # report/measurement time are unknown, and must never be back-filled.
        unknowns.extend(("live_weather", "report_time"))
    elif not measured_at_known:
        unknowns.append("report_time")
    if not mapped:
        unknowns.append("weather")
    parts: list[str] = []
    if condition == "unknown" or not mapped:
        detail = description.strip() or "未知"
        parts.append(f"天气现象“{detail}”未映射为已知安全条件，按未知处理")
    if note:
        parts.append(note)
    text = f"{description}，{temperature}°C"
    if parts:
        text += f"（{'；'.join(parts)}）"
    if reason is not None:
        text += "（实时天气不可用，当前为模拟数据；模拟观测时间不是真实测量时间）"
    provenance = _provenance(source, observed, degraded=reason is not None,
                             unknowns=tuple(unknowns))
    return ToolResult(
        source=source, title=f"{city}天气", text=text, weather=condition,
        provenance=provenance, degraded=reason is not None, detail=reason,
    )


def fixture(city: str, reason: str | None = None, note: str | None = None) -> ToolResult:
    """Return the self-authored simulated observation for a fixture city."""
    if city not in FIXTURES:
        raise ToolFailure("weather_unavailable")
    _, description, temperature = FIXTURES[city]
    return result(city, description, temperature, weather_kind(description), "mock",
                  reason, note, measured_at_known=False)


# The fixture rows are the single source of truth for the self-authored mock
# catalog; a mismatch between the declared enum and its description is a data
# bug and must be fixed rather than silently served as a known condition.
for _city, (_declared, _description, _temperature) in FIXTURES.items():
    if weather_kind(_description) != _declared:
        raise ValueError(f"weather fixture {_city} declares {_declared} for {_description!r}")


@dataclass(frozen=True)
class WeatherAssessment:
    """Weather impact for a departure/arrival window with honest freshness.

    ``forecast_known`` is always false in this phase: the provider only supplies
    a current observation.  ``observation_covers_arrival`` says whether the
    observation's validity window happens to include the requested arrival; it
    is *not* a forecast and the caller must not present it as one.
    """

    condition: str
    condition_detail: str
    temperature_c: int | None
    source: str
    observed_at: datetime | None
    valid_until: datetime | None
    fresh: bool
    forecast_known: bool
    observation_covers_arrival: bool
    impact: str
    unknowns: tuple[str, ...] = ()
    degraded: bool = False


def travel_assessment(result: ToolResult, *, now: datetime,
                      departure: datetime, arrival: datetime) -> WeatherAssessment:
    """Assess only observed weather; never invent a forecast.

    A current observation remains useful for a near departure.  Its validity
    window may cover the early part of a short trip, but that still does not
    become a forecast.  If the requested arrival is outside the observation
    window, the arrival weather is explicitly unknown and must not be claimed
    clear/dry.
    """
    provenance = result.provenance
    observed_at = provenance.observed_at if provenance else None
    valid_until = provenance.valid_until if provenance else None
    fresh = bool(provenance and not provenance.degraded and observed_at is not None
                 and observed_at <= now < (valid_until or observed_at))
    observation_covers_arrival = bool(
        fresh and valid_until is not None and departure <= valid_until and arrival <= valid_until)
    # There is no forecast endpoint in the current provider/phase.  Never turn a
    # still-valid observation into a forecast claim.
    forecast_known = False
    weather = result.weather or "unknown"
    detail = str(result.text or "")
    match = re.search(r"(-?\d+)\s*°C", detail)
    temperature = int(match.group(1)) if match else None
    if weather == "rain":
        impact = "路面可能湿滑，建议降低车速并开启除雾/雨刮。"
    elif weather == "snow":
        impact = "路面可能积雪结冰，建议减速并保持车距。"
    elif weather == "clear":
        impact = "天气条件适合出行，但仍需结合实时路况。"
    elif weather == "cloudy":
        impact = "云量较多，出发前请确认视野与灯光。"
    else:
        impact = "天气现象未映射为已知安全条件，出发前请人工确认，不能按晴天处理。"
    if not fresh:
        impact += "当前观测已过期，不能据此作到达时段承诺。"
    if observation_covers_arrival:
        impact += "当前观测有效期覆盖本次到达时段，但这不是预报，不能承诺到达时仍为同样天气。"
    else:
        impact += "观测有效期不覆盖到达时段，且无可用预报，到达时段天气未知。"
    return WeatherAssessment(
        condition=weather, condition_detail=condition_detail(detail.split("，", 1)[0])[1],
        temperature_c=temperature, source=result.source,
        observed_at=observed_at, valid_until=valid_until, fresh=fresh,
        forecast_known=forecast_known, observation_covers_arrival=observation_covers_arrival,
        impact=impact,
        unknowns=tuple(provenance.unknowns) if provenance else ("weather",),
        degraded=bool(result.degraded),
    )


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
            description = str(row["weather"]).strip()
            report_time = _report_time(row.get("reporttime"))
            return result(
                city, description, int(row["temperature"]), weather_kind(description), "real",
                observed_at=report_time or datetime.now(UTC),
                measured_at_known=report_time is not None,
            )

    @staticmethod
    async def _get(client, path: str, **parameters) -> dict:
        response = await client.get(path, params=parameters)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or data.get("status") != "1":
            raise ToolFailure("amap_unavailable")
        return data
