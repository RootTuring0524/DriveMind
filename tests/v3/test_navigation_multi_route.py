"""Final V4 navigation enhancement: real multi-route parsing + deterministic follow-ups.

All provider traffic is replaced by a local ``httpx.MockTransport``.  These tests
never spend money and the real-AMap acceptance is recorded separately in the
delivery evidence.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Mode, Plan, TurnRequest
from drivemind.core.state import Session
from drivemind.services.amap import Amap
from drivemind.services.common import gcj_location
from drivemind.services.navigation import (
    NavigationRoute,
    navigation_state_from_result,
)

ROOT = Path(__file__).resolve().parents[2]
FAKE_KEY = "fake-amap-web-key-not-real-navigation-multi-0001"
REAL_ASYNC_CLIENT = httpx.AsyncClient


@pytest.fixture
def settings(tmp_path):
    return Settings(catalog="all10", ledger_path=tmp_path / "ledger.jsonl")


def live_keyed(settings):
    return replace(settings, mode=Mode.LIVE, amap_web_key=SecretStr(FAKE_KEY))


class Transport:
    def __init__(self, handler):
        self.handler = handler
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return self.handler(request)


def install_transport(monkeypatch, handler):
    transport = Transport(handler)
    monkeypatch.setattr(
        httpx, "AsyncClient",
        lambda **params: REAL_ASYNC_CLIENT(transport=httpx.MockTransport(transport), **params),
    )
    return transport


def places(request):
    """Two unique endpoints so the route tool never needs a disambiguation turn."""
    assert request.url.path == "/v3/place/text"
    keywords = request.url.params["keywords"]
    name = "测试起点" if keywords == "测试起点" else "测试终点"
    return httpx.Response(200, json={"status": "1", "pois": [{
        "id": f"poi-{name}", "name": name, "location": "117.200000,31.700000",
        "address": "测试路", "typecode": "170200", "biz_ext": {},
    }]})


def route_path(name: str, distance: int, duration: int, longitude: float) -> dict:
    return {
        "distance": str(distance),
        "duration": str(duration),
        "strategy": "速度优先",
        "tolls": "0" if name != "toll" else "15",
        "toll_distance": "0",
        "traffic_lights": "4",
        "steps": [{"polyline": f"117.200000,31.700000;{longitude},31.700000;117.200000,31.700100"}],
    }


def driving(request):
    assert request.url.path == "/v3/direction/driving"
    assert request.url.params["strategy"] == "10"
    # Four paths: the last is an exact duplicate of the first and must collapse.
    return httpx.Response(200, json={"status": "1", "route": {"paths": [
        route_path("fast", 6200, 700, 117.210000),
        route_path("short", 4200, 680, 117.220000),
        route_path("toll", 5000, 690, 117.230000),
        route_path("fast", 6200, 700, 117.210000),
    ]}})


def run_tool(runtime, tool, arguments, *, session=None):
    session = session if session is not None else Session()
    outcomes = asyncio.run(runtime.executor.execute(
        Plan.model_validate({"steps": [{"id": "s1", "tool": tool, "arguments": arguments}]}),
        session, uuid4(), "driver", None))
    return outcomes[0], session


def test_amap_driving_multi_parses_all_real_paths_and_deduplicates(settings, monkeypatch):
    transport = install_transport(monkeypatch, lambda request: places(request) if request.url.path.endswith("/place/text") else driving(request))
    amap = Amap(live_keyed(settings))
    drives = asyncio.run(amap.driving_multi(
        gcj_location(117.2, 31.7), gcj_location(117.24, 31.71)))
    assert len(drives) == 3
    assert [(d.distance_m, d.duration_s) for d in drives] == [(6200, 700), (4200, 680), (5000, 690)]
    assert drives[0].strategy == "速度优先"
    assert drives[0].tolls_m == 0 and drives[2].tolls_m == 15
    assert len(drives[0].points) == 3
    assert [r.url.path for r in transport.requests] == ["/v3/direction/driving"]


def test_navigation_route_returns_all_candidates_and_single_route_is_honest(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: places(request) if request.url.path.endswith("/place/text") else driving(request))
    runtime = create_runtime(live_keyed(settings))
    outcome, session = run_tool(runtime, "navigation_route",
                                {"origin": "测试起点", "destination": "测试终点"})
    assert outcome.status == "succeeded", outcome.code
    items = list(outcome.result.data.items)
    assert len(items) == 3
    assert len({item.id for item in items}) == 3
    assert [item.attributes["route_index"] for item in items] == [1, 2, 3]
    assert [item.attributes["selected"] for item in items] == [True, False, False]
    assert [item.attributes["fastest"] for item in items] == [False, True, False]
    assert [item.attributes["shortest"] for item in items] == [False, True, False]
    assert "高德实际返回3条候选路线" in outcome.result.text
    assert "最快" in outcome.result.text and "最短" in outcome.result.text
    assert session.navigation is None  # direct tool execution does not persist; runtime does

    single = httpx.Response(200, json={"status": "1", "route": {"paths": [
        route_path("only", 3200, 600, 117.210000)]}})
    install_transport(monkeypatch, lambda request: places(request) if request.url.path.endswith("/place/text") else single)
    runtime = create_runtime(live_keyed(settings))
    outcome, _ = run_tool(runtime, "navigation_route",
                          {"origin": "测试起点", "destination": "测试终点"})
    assert outcome.status == "succeeded", outcome.code
    assert len(outcome.result.data.items) == 1
    assert "仅返回1条路线" in outcome.result.text
    assert "未编造" in outcome.result.text


def test_deterministic_multi_turn_followups_use_zero_model_and_no_provider(settings, monkeypatch):
    install_transport(monkeypatch, lambda request: places(request) if request.url.path.endswith("/place/text") else driving(request))
    runtime = create_runtime(live_keyed(settings))
    outcome, session = run_tool(runtime, "navigation_route",
                                {"origin": "测试起点", "destination": "测试终点"})
    assert outcome.status == "succeeded", outcome.code
    session.managed = True
    session.session_id = uuid4()
    session.navigation = navigation_state_from_result(outcome.result)
    runtime.sessions[session.session_id] = session

    queries = [
        ("有别的路线吗？", "list"),
        ("哪条路线最快？", "fastest"),
        ("哪条路线最短？", "shortest"),
        ("有没有不走高速的路线？", "no_highway"),
        ("有没有收费更少的路线？", "fewest_tolls"),
        ("选择第二条路线。", "index"),
        ("还是走刚才第一条路线吧。", "first"),
    ]
    for query, _ in queries:
        turn = asyncio.run(runtime.turn(TurnRequest(session_id=session.session_id,
                                                     query=query, speaker="driver")))
        assert turn.path == "fast", query
        assert turn.usage.llm_calls == 0, query
        assert turn.status == "success", query
        assert turn.view is not None
        card = next(iter(turn.view.cards.values()))
        route_items = [item for item in (card.data.items if card.data else []) if item.kind == "route"]
        assert len(route_items) == 3, query
        assert sum(1 for item in route_items if item.attributes.get("selected")) == 1, query
        assert session.navigation is not None
        assert session.navigation.selected_index in (0, 1, 2)
