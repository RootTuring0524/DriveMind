import asyncio
import json
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from drivemind.api import SYNTHESIZE, TRANSCRIBE, create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Mode, Plan
from drivemind.dual_mode import DualMode
from drivemind.services.model import MockPlanner

LIVE = "http://127.0.0.1:8773"
CONTEST = "http://127.0.0.1:8774"
PAIR = "1" * 32


def pair_env(monkeypatch, port="8773", peer="8774"):
    monkeypatch.setenv("DRIVEMIND_DUAL_ID", PAIR)
    monkeypatch.setenv("DRIVEMIND_DUAL_PORT", port)
    monkeypatch.setenv("DRIVEMIND_DUAL_PEER_PORT", peer)


@pytest.mark.parametrize(("mode", "peer"), [(Mode.DEV, "8774"), (Mode.LIVE, "8773"),
                                            (Mode.LIVE, "65536"), (Mode.LIVE, "https://example.test")])
def test_invalid_pair_is_not_advertised(monkeypatch, mode, peer):
    pair_env(monkeypatch, peer=peer)
    assert DualMode.from_env(mode) is None


def test_probe_requires_matching_mode_and_pair_and_never_follows_redirects(monkeypatch):
    pair_env(monkeypatch)
    pair = DualMode.from_env(Mode.LIVE)
    assert pair is not None
    payload = {"status": "ok", "mode": "contest",
               "dual_mode": {"launch_id": PAIR, "port": 8774, "peer_port": 8773}}
    status = 200
    requests = []

    def transport(request):
        requests.append(str(request.url))
        return httpx.Response(status, json=payload, headers={"Location": "https://outside.test/"})

    async_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs:
                         async_client(transport=httpx.MockTransport(transport), **kwargs))
    assert asyncio.run(pair.peer_ready())
    payload["mode"] = "live"
    assert not asyncio.run(pair.peer_ready())
    payload["mode"] = "contest"
    payload["dual_mode"]["launch_id"] = "2" * 32
    assert not asyncio.run(pair.peer_ready())
    status = 302
    assert not asyncio.run(pair.peer_ready())
    assert requests == [f"{CONTEST}/api/v3/health"] * 4


def test_dual_health_and_local_service_boundaries(tmp_path, monkeypatch):
    class LocalSpeech:
        calls = 0

        async def synthesize(self, text):
            self.calls += 1
            return b"fixture audio", "audio/wav"

        async def transcribe(self, audio, media_type):
            self.calls += 1
            return "fixture transcript"

    speech = LocalSpeech()
    settings = Settings(mode=Mode.LIVE, ledger_path=tmp_path / "live.jsonl",
                        amap_js_key=SecretStr("stand-in-browser-key"), amap_web_key=SecretStr("stand-in-web-key"),
                        amap_js_security_code=SecretStr("stand-in-security-code"), deepseek_key=SecretStr("model-secret"),
                        deepseek_model="fixture-model")
    pair_env(monkeypatch)
    live = TestClient(create_app(create_runtime(settings), speech=speech), base_url=LIVE)
    pair_env(monkeypatch, "8774", "8773")
    contest = TestClient(create_app(create_runtime(replace(settings, mode=Mode.CONTEST)), speech=speech),
                         base_url=CONTEST)
    for client, origin, other, allowed in ((live, LIVE, CONTEST, True), (contest, CONTEST, LIVE, False)):
        health = client.get("/api/v3/health")
        assert health.json()["configured"] == dict.fromkeys(("map", "location", "speech"), allowed) | {"model": True}
        assert health.headers["cache-control"] == "no-store"
        assert all(value not in health.text for value in ("stand-in", "model-secret"))
        assert "dual_mode" not in client.get("/api/v3/health?check_peer=1", headers={"Origin": other}).json()
        assert "dual_mode" not in client.get("/api/v3/health", headers={"Host": "other.test:8773"}).json()
        config = client.get("/api/v3/map/config")
        assert config.json()["js_key"] == ("stand-in-browser-key" if allowed else None)
        assert client.get("/api/v3/map/config", headers={"Origin": other}).json()["js_key"] is None
        assert client.get("/_AMapService/v3/vectormap", headers={"Origin": other}).status_code == 403
        assert client.post(SYNTHESIZE, headers={"Origin": other}, json={"text": "测试"}).status_code == 403
        expected = 200 if allowed else 503
        assert client.post(SYNTHESIZE, headers={"Origin": origin}, json={"text": "测试"}).status_code == expected
        audio = {"audio": ("test.wav", b"fixture", "audio/wav")}
        assert client.post(TRANSCRIBE, headers={"Origin": origin}, files=audio).status_code == expected
    assert contest.get("/_AMapService/v3/vectormap", headers={"Origin": CONTEST}).status_code == 503
    assert speech.calls == 2


def test_runtime_ledgers_state_and_view_references_are_instance_local(tmp_path):
    class LocalPlanner(MockPlanner):
        async def plan(self, *_args, **_kwargs):
            return Plan.model_validate({"steps": [{"id": "p", "tool": "parking_search", "arguments": {}}]})

    contest_settings = Settings(mode=Mode.CONTEST, catalog="all10", ledger_path=tmp_path / "contest.jsonl")
    live_settings = replace(contest_settings, mode=Mode.LIVE, ledger_path=tmp_path / "live.jsonl")
    contest = TestClient(create_app(create_runtime(contest_settings, planner=LocalPlanner())), base_url=CONTEST)
    live = TestClient(create_app(create_runtime(live_settings)), base_url=LIVE)
    turn = "/api/v3/turn"
    first = contest.post(turn, json={"query": "把空调温度调到27度"}).json()
    session = {"session_id": first["session_id"]}
    listed = contest.post(turn, json={**session, "query": "附近的停车位"}).json()
    view = listed["view"]
    request = {**session, "query": "第一个", "ui": {
        "view_id": view["view_id"], "revision": view["revision"],
        "visible_ids": [f"p.{item['id']}" for item in view["cards"]["p"]["data"]["items"]],
    }}
    valid = contest.post(turn, json=request).json()
    assert valid["ui_target"] and valid["vehicle"]["temperature_c"] == 27
    foreign = live.post(turn, json=request).json()
    assert foreign["error"] == "ui_context_invalid" and foreign["usage"]["llm_calls"] == 0
    assert foreign["vehicle"]["temperature_c"] != 27
    for settings, own, other in ((contest_settings, valid, foreign), (live_settings, foreign, valid)):
        rows = [json.loads(line) for line in settings.ledger_path.read_text(encoding="utf-8").splitlines()]
        assert own["turn_id"] in json.dumps(rows)
        assert other["turn_id"] not in json.dumps(rows)
