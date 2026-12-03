import asyncio
from collections import deque
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.services.errors import ServiceError
from backend.services.maps import AMAP_HOST, AMAP_PROVIDER, FIXTURE_ID, FIXTURE_PROVIDER, TravelServices
from contracts.v2.core import DomainProfile, ErrorCode, ExecutionProfile, RunMode, ServiceGrant
from contracts.v2.places import LocationContext
from contracts.v2.tools import AuthorizedCall, CATALOG, PROPOSED_CALL_MODELS

NOW = datetime(2026, 12, 2, 2, 0, 10, tzinfo=timezone.utc)
HUB = {"kind": "address", "text": "测试起点"}
END = {"kind": "address", "text": "测试终点"}
GRANT = ServiceGrant(provider=AMAP_PROVIDER, https_hosts=(AMAP_HOST,))


def profile(mode=RunMode.DEV, domains=DomainProfile.STEP2_EXTENSION):
    policies = {
        RunMode.LIVE: ("real", "authorized", "authorized"),
        RunMode.CONTEST: ("real", "fixture", "synthetic"),
        RunMode.DEV: ("mock", "fixture", "synthetic"),
    }
    model, business, maps = policies[mode]
    return ExecutionProfile(mode=mode, domain_profile=domains, model_backend=model, business_backend=business,
                            map_tiles=maps)


async def execute(service, name, arguments, *, mode=RunMode.DEV, domains=DomainProfile.STEP2_EXTENSION,
                  session_id=None, location=None, grant=None):
    call = AuthorizedCall(
        proposal=PROPOSED_CALL_MODELS[name](name=name, call_id=uuid4(), arguments=arguments),
        permissions=frozenset({CATALOG[name].permission}),
    )
    return await service.execute(call, profile(mode, domains), grant,
                                 session_id=session_id or uuid4(), location=location)


def test_fixed_lookup_weather_nearby_and_energy_results():
    async def scenario():
        service = TravelServices(now=lambda: NOW)
        resolve = await execute(service, "resolve_place", {"query": HUB})
        assert resolve.status == "resolved" and resolve.candidates[0].location.crs == "GCJ-02"
        assert resolve.provenance.provider == FIXTURE_PROVIDER and resolve.provenance.fixture_id == FIXTURE_ID
        weather = await execute(service, "get_weather", {"location": HUB})
        assert weather.condition == "cloudy" and weather.temperature_c == 24
        assert weather.provenance.observed_at == resolve.provenance.observed_at
        for category, result_count in (("food", 2), ("shop", 1), ("hospital", 1)):
            places = await execute(service, "find_places", {"category": category, "location": HUB})
            assert len(places.items) == result_count
            assert all(place.category == category for place in places.items)
            assert [item.straight_line_m for item in places.items] == sorted(item.straight_line_m for item in places.items)
        by_distance = await execute(
            service, "find_energy_stations", {"category": "fuel", "location": HUB, "sort": "distance"},
        )
        by_time = await execute(
            service, "find_energy_stations", {"category": "fuel", "location": HUB, "sort": "eta"},
        )
        assert [item.driving_m for item in by_distance.items] == [1200, 1500]
        assert [item.eta_s for item in by_time.items] == [290, 480]
        assert [item.entity_id for item in by_distance.items] == [item.entity_id for item in reversed(by_time.items)]
        stations = await execute(
            service, "find_energy_stations", {"category": "charging", "location": HUB, "sort": "eta"},
        )
        assert len(stations.items) == 2 and all(item.available_spaces is None and item.price_minor is None
                                                for item in stations.items)
    asyncio.run(scenario())


def test_fixture_results_only_remember_visible_entities_and_isolate_sessions_modes_and_ttl(monkeypatch):
    async def scenario():
        current = 1000.0
        monkeypatch.setattr("backend.services.maps.monotonic", lambda: current)
        service = TravelServices(now=lambda: NOW)
        session_id = uuid4()
        matches = await execute(
            service, "resolve_place", {"query": {"kind": "poi", "text": "示例餐厅"}}, session_id=session_id,
        )
        assert matches.status == "ambiguous" and len(matches.candidates) == 2
        entity_id = matches.candidates[0].entity_id
        reference = {"query": {"kind": "place_ref", "entity_id": entity_id}}
        current += 0.42
        same = await execute(service, "resolve_place", reference, session_id=session_id)
        assert same.status == "resolved" and same.provenance.cache_age_ms == 420
        assert same.provenance.observed_at == matches.provenance.observed_at
        other = await execute(service, "resolve_place", reference)
        contest = await execute(service, "resolve_place", reference, session_id=session_id, mode=RunMode.CONTEST)
        assert other.status == contest.status == "not_found"

        fresh_session = uuid4()
        results = await execute(
            service, "find_places", {"category": "food", "location": HUB, "limit": 1}, session_id=fresh_session,
        )
        omitted = next(item for item in matches.candidates if item.entity_id != results.items[0].entity_id)
        missing = await execute(service, "resolve_place", {
            "query": {"kind": "place_ref", "entity_id": omitted.entity_id},
        }, session_id=fresh_session)
        assert missing.status == "not_found"
        current += 301
        expired = await execute(service, "resolve_place", reference, session_id=session_id)
        assert expired.status == "not_found"
    asyncio.run(scenario())


def test_manual_location_remains_available_after_denial_and_current_location_obeys_expiry():
    async def scenario():
        service = TravelServices(now=lambda: NOW)
        request = {"origin": {"kind": "current_location"}, "destination": END}
        device = {
            "status": "available", "coordinates": {"crs": "WGS84", "longitude": 116.39088, "latitude": 39.91512},
            "captured_at": NOW, "accuracy_m": 20,
        }
        recent = await execute(service, "plan_route", request, location=LocationContext(device=device))
        assert recent.routes[0].origin.crs == "GCJ-02"
        assert abs(recent.routes[0].origin.longitude - 116.397126) < .001
        assert recent.routes[0].distance_m == 1700
        cases = (
            {"status": "unavailable", "reason": "permission_denied"},
            dict(device, captured_at=NOW - timedelta(minutes=6)),
            dict(device, captured_at=NOW + timedelta(minutes=1)),
            dict(device, accuracy_m=2000),
        )
        for hint in cases:
            location = LocationContext(device=hint, manual_origin=HUB)
            with pytest.raises(ServiceError) as failed:
                await execute(service, "plan_route", request, location=location)
            assert failed.value.code == ErrorCode.LOCATION_UNAVAILABLE
            manual = await execute(
                service, "plan_route", dict(request, origin={"kind": "manual_origin"}, max_routes=2),
                location=location,
            )
            assert [route.duration_s for route in manual.routes] == [300, 350]
        pin = LocationContext(manual_origin={"kind": "map_pin", "coordinates": {
            "crs": "GCJ-02", "longitude": 116.397126, "latitude": 39.916527,
        }})
        waypoint = await execute(
            service, "plan_route", dict(request, origin={"kind": "manual_origin"},
                                        waypoints=[{"kind": "address", "text": "测试途经点"}]), location=pin,
        )
        assert waypoint.routes[0].distance_m == 3100 and len(waypoint.routes[0].waypoints) == 1
    asyncio.run(scenario())


def test_empty_results_ambiguity_no_route_and_domain_gate():
    async def scenario():
        service = TravelServices(now=lambda: NOW)
        empty = await execute(service, "resolve_place", {"query": {"kind": "poi", "text": "没有该地点"}})
        assert empty.status == "not_found" and empty.candidates == ()
        no_pois = await execute(service, "find_places", {"location": HUB, "category": "food", "radius_m": 50})
        assert no_pois.items == ()
        checks = [
            ({"origin": HUB, "destination": {"kind": "poi", "text": "示例餐厅"}}, ErrorCode.CLARIFICATION_REQUIRED),
            ({"origin": END, "destination": HUB}, ErrorCode.NO_ROUTE),
            ({"origin": HUB, "destination": {"kind": "address", "text": "没有该地点"}}, ErrorCode.NOT_FOUND),
        ]
        for arguments, code in checks:
            with pytest.raises(ServiceError) as failed:
                await execute(service, "plan_route", arguments)
            assert failed.value.code == code
        with pytest.raises(ServiceError) as failed:
            await execute(service, "plan_route", {"origin": HUB, "destination": END}, domains=DomainProfile.BASE3)
        assert failed.value.code == ErrorCode.TOOL_UNAVAILABLE
    asyncio.run(scenario())


class ScriptedTransport:
    def __init__(self, **responses) -> None:
        self.responses = {path: deque(values) for path, values in responses.items()}
        self.calls = []

    async def get_json(self, path, *, params, profile, grant):
        assert profile.mode == RunMode.LIVE and grant == GRANT and params["key"] == "fixture-for-http-decoder"
        self.calls.append((path, {name: value for name, value in params.items() if name != "key"}))
        result = self.responses[path].popleft()
        if isinstance(result, ServiceError):
            raise result
        return result


def test_live_amap_decoder_uses_authorized_endpoints_and_provider_observation_data():
    async def scenario():
        geocodes = {
            "status": "1", "geocodes": [{"formatted_address": "公开示例起点", "location": "116.397126,39.916527"}],
        }
        poi = {"id": "public-001", "name": "公开示例商店", "address": "示例街", "location": "116.401,39.915"}
        transport = ScriptedTransport(**{
            "/v3/assistant/coordinate/convert": [{"status": "1", "locations": "116.397126,39.916527"}],
            "/v3/geocode/geo": [geocodes, geocodes],
            "/v3/geocode/regeo": [{"status": "1", "regeocode": {"addressComponent": {"adcode": "110101"}}}],
            "/v3/weather/weatherInfo": [{"status": "1", "lives": [
                {"city": "东城区", "weather": "大雨", "temperature": "15", "reporttime": "2026-12-02 10:00:00"},
            ]}],
            "/v5/place/text": [{"status": "1", "pois": [poi]}],
            "/v5/place/around": [{"status": "1", "pois": [dict(poi, price="99", available_spaces="4")]}],
        })
        service = TravelServices(transport=transport, api_key="fixture-for-http-decoder", now=lambda: NOW)
        assert not service.available(profile(RunMode.LIVE), None)
        assert service.available(profile(RunMode.LIVE), GRANT)
        location = LocationContext(device={
            "status": "available", "coordinates": {"longitude": 116.39088, "latitude": 39.91512, "crs": "WGS84"},
            "captured_at": NOW, "accuracy_m": 5,
        })
        weather = await execute(service, "get_weather", {"location": {"kind": "current_location"}},
                                mode=RunMode.LIVE, location=location, grant=GRANT)
        assert weather.condition == "rain" and weather.temperature_c == 15
        assert weather.provenance.source == "live" and weather.provenance.fixture_id is None
        assert weather.provenance.observed_at == NOW.replace(second=0)
        assert transport.calls[:3] == [
            ("/v3/assistant/coordinate/convert", {"coordsys": "gps", "locations": "116.390880,39.915120"}),
            ("/v3/geocode/regeo", {"location": "116.397126,39.916527", "extensions": "base"}),
            ("/v3/weather/weatherInfo", {"city": "110101", "extensions": "base"}),
        ]
        found = await execute(
            service, "find_places", {"location": HUB, "category": "shop"}, mode=RunMode.LIVE, grant=GRANT,
        )
        assert found.items[0].price_minor is None and found.items[0].available_spaces is None
        assert found.items[0].straight_line_m > 0 and found.items[0].driving_m is None
        resolved = await execute(service, "resolve_place", {"query": {"kind": "poi", "text": "公开示例商店"}},
                                 mode=RunMode.LIVE, grant=GRANT)
        assert resolved.candidates[0].entity_id == found.items[0].entity_id
        previous = tuple(transport.calls)
        for mode in (RunMode.DEV, RunMode.CONTEST):
            mock = await execute(service, "get_weather", {"location": HUB}, mode=mode, grant=GRANT)
            assert mock.provenance.source == "fixture"
        assert tuple(transport.calls) == previous
    asyncio.run(scenario())


def test_live_amap_decoder_preserves_actual_geometry_and_refuses_to_invent_segments():
    async def scenario():
        begin = {"formatted_address": "公开示例起点", "location": "116.397126,39.916527"}
        end = {"formatted_address": "公开示例终点", "location": "116.408,39.918"}
        steps = [
            {"polyline": "116.397126,39.916527;116.4,39.917", "traffic_status": "畅通",
             "road_name": "示例路甲", "cost": {"duration": "100"}, "step_distance": "800"},
            {"polyline": "116.4,39.917;116.408,39.918", "instruction": "直行", "step_distance": "900"},
        ]
        paths = [
            {"distance": "1900", "cost": {"duration": "405"}, "steps": [steps[0], {"instruction": "直行"}]},
            {"distance": "1700", "cost": {"duration": "300"}, "steps": steps, "traffic_status": "缓行"},
        ]
        transport = ScriptedTransport(**{
            "/v3/geocode/geo": [{"status": "1", "geocodes": [address]} for address in (begin, end, begin, end)],
            "/v5/direction/driving": [
                {"status": "1", "route": {"paths": paths}}, {"status": "1", "route": {"paths": []}},
            ],
        })
        service = TravelServices(transport=transport, api_key="fixture-for-http-decoder", now=lambda: NOW)
        result = await execute(service, "plan_route", {"origin": HUB, "destination": END, "max_routes": 2},
                               mode=RunMode.LIVE, grant=GRANT)
        complete, incomplete = result.routes
        assert [route.duration_s for route in result.routes] == [300, 405]
        assert [(point.longitude, point.latitude) for point in complete.geometry] == [
            (116.397126, 39.916527), (116.4, 39.917), (116.408, 39.918),
        ]
        assert [(segment.from_index, segment.to_index) for segment in complete.segments] == [(0, 1), (1, 2)]
        assert complete.segments[0].traffic == "clear" and complete.traffic == "slow"
        assert complete.traffic_observed_at == NOW
        assert incomplete.geometry is None and incomplete.segments == ()
        with pytest.raises(ServiceError) as failed:
            await execute(service, "plan_route", {"origin": HUB, "destination": END}, mode=RunMode.LIVE, grant=GRANT)
        assert failed.value.code == ErrorCode.NO_ROUTE
    asyncio.run(scenario())


@pytest.mark.parametrize(("body", "code"), [
    ({"status": "0", "infocode": "10003", "info": "SECRET MOCK DETAIL"}, ErrorCode.QUOTA_EXCEEDED),
    ({"status": "0", "infocode": "10001", "info": "SECRET MOCK DETAIL"}, ErrorCode.PROVIDER_ERROR),
    ({"status": "1", "geocodes": [{"location": "nan,-91", "formatted_address": "错误"}]}, ErrorCode.PROVIDER_ERROR),
    (ServiceError(ErrorCode.PROVIDER_TIMEOUT), ErrorCode.PROVIDER_TIMEOUT),
])
def test_live_errors_are_public_and_never_fall_back_to_fixture(body, code):
    async def scenario():
        transport = ScriptedTransport(**{"/v3/geocode/geo": [body]})
        service = TravelServices(transport=transport, api_key="fixture-for-http-decoder", now=lambda: NOW)
        with pytest.raises(ServiceError) as failed:
            await execute(service, "resolve_place", {"query": HUB}, mode=RunMode.LIVE, grant=GRANT)
        assert failed.value.code == code and "SECRET MOCK DETAIL" not in str(failed.value)
        assert len(transport.calls) == 1
    asyncio.run(scenario())


def test_live_traffic_subsegments_only_use_exact_provider_geometry():
    async def scenario():
        begin = {"formatted_address": "公开示例起点", "location": "116.397126,39.916527"}
        end = {"formatted_address": "公开示例终点", "location": "116.408,39.918"}
        steps = [{
            "polyline": "116.397126,39.916527;116.4,39.917;116.408,39.918",
            "road_name": "示例路", "instruction": "直行", "tmcs": [
                {"tmc_polyline": "116.397126,39.916527;116.4,39.917",
                 "tmc_status": "畅通", "tmc_distance": "800"},
                {"polyline": "116.4,39.917;116.408,39.918", "status": "拥堵", "distance": "900"},
            ],
        }]
        broken = [{"polyline": steps[0]["polyline"],
                   "tmcs": [steps[0]["tmcs"][0], {"polyline": "116.7,39.7;116.8,39.8", "status": "拥堵"}]}]
        paths = (steps, broken)
        transport = ScriptedTransport(**{
            "/v3/geocode/geo": [{"status": "1", "geocodes": [address]} for address in (begin, end, begin, end)],
            "/v5/direction/driving": [
                {"status": "1", "route": {"paths": [{"distance": "1700", "cost": {"duration": "300"}, "steps": part}]}}
                for part in paths
            ],
        })
        service = TravelServices(transport=transport, api_key="fixture-for-http-decoder", now=lambda: NOW)
        checked = []
        for _ in range(2):
            result = await execute(service, "plan_route", {"origin": HUB, "destination": END},
                                   mode=RunMode.LIVE, grant=GRANT)
            checked.append(result.routes[0])
        observed, mismatched = checked
        assert observed.geometry == mismatched.geometry and observed.entity_id == mismatched.entity_id
        assert observed.traffic == "unknown" and observed.traffic_observed_at == NOW
        assert [(segment.from_index, segment.to_index, segment.traffic) for segment in observed.segments] == [
            (0, 1, "clear"), (1, 2, "congested"),
        ]
        assert mismatched.traffic_observed_at is None and mismatched.segments[0].traffic is None
        assert "tmcs" in transport.calls[-1][1]["show_fields"].split(",")
    asyncio.run(scenario())


def test_live_energy_enrichment_is_bounded_and_unrouted_candidates_remain_unknown():
    async def scenario():
        point = "116.397126,39.916527"
        geocode = {"formatted_address": "公开示例起点", "location": point}
        pois = [
            {"id": f"station_{index}", "name": f"示例站{index}", "location": f"{116.398 + index / 1000:.6f},39.916527",
             "available_spaces": "20"}
            for index in range(5)
        ]
        transport = ScriptedTransport(**{
            "/v3/geocode/geo": [{"status": "1", "geocodes": [geocode]}],
            "/v5/place/around": [{"status": "1", "pois": pois}],
            "/v5/direction/driving": [
                {"status": "1", "route": {"paths": [{"distance": "300", "cost": {"duration": "90"}}]}},
                {"status": "1", "route": {"paths": []}},
                {"status": "1", "route": {"paths": [{"distance": "600", "cost": {"duration": "60"}}]}},
            ],
        })
        service = TravelServices(transport=transport, api_key="fixture-for-http-decoder", now=lambda: NOW)
        result = await execute(service, "find_energy_stations",
                               {"location": HUB, "category": "charging", "sort": "eta"},
                               mode=RunMode.LIVE, grant=GRANT)
        assert len(transport.calls) == 5
        assert [item.eta_s for item in result.items] == [60, 90, None, None, None]
        assert [item.driving_m for item in result.items] == [600, 300, None, None, None]
        assert all(item.available_spaces is None and item.price_minor is None for item in result.items)
    asyncio.run(scenario())


def test_live_weather_uses_district_code_from_uniquely_resolved_address():
    calls = []

    class AMapFixture:
        async def get_json(self, path, *, params, profile, grant):
            calls.append((path, params))
            if path == "/v3/geocode/geo":
                return {"status": "1", "geocodes": [{
                    "formatted_address": "测试城市东城区", "location": "116.40,39.90", "adcode": "110101",
                }]}
            assert path == "/v3/weather/weatherInfo"
            assert params["city"] == "110101"
            return {"status": "1", "lives": [{
                "city": "东城区", "weather": "晴", "temperature": "8", "reporttime": "2026-12-02 10:00:00",
            }]}

    async def scenario():
        service = TravelServices(transport=AMapFixture(), api_key="fixture", now=lambda: NOW)
        answer = await execute(
            service, "get_weather", {"location": {"kind": "address", "text": "测试城市东城区"}},
            mode=RunMode.LIVE, grant=GRANT,
        )
        assert (answer.name, answer.temperature_c, answer.provenance.source) == ("东城区", 8, "live")
        assert [path for path, _ in calls] == ["/v3/geocode/geo", "/v3/weather/weatherInfo"]

    asyncio.run(scenario())


def test_live_station_is_retained_if_optional_driving_estimate_times_out():
    async def scenario():
        transport = ScriptedTransport(**{
            "/v3/geocode/geo": [{"status": "1", "geocodes": [{
                "formatted_address": "验证出发地", "location": "116.390000,39.890000",
            }]}],
            "/v5/place/around": [{"status": "1", "pois": [{
                "id": "station", "name": "测试充电站", "location": "116.400000,39.900000",
            }]}],
            "/v5/direction/driving": [ServiceError(ErrorCode.PROVIDER_TIMEOUT)],
        })
        service = TravelServices(transport=transport, api_key="fixture-for-http-decoder", now=lambda: NOW)
        result = await execute(service, "find_energy_stations", {
            "location": HUB, "category": "charging", "sort": "distance", "limit": 3,
        }, mode=RunMode.LIVE, grant=GRANT)
        station, = result.items
        assert station.name == "测试充电站" and station.straight_line_m > 0
        assert station.driving_m is None and station.eta_s is None

    asyncio.run(scenario())
