import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from drivemind.api import SYNTHESIZE, TRANSCRIBE, create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Mode, Plan
from drivemind.services.model import MockPlanner

LIVE = "http://127.0.0.1:8773"
CONTEST = "http://127.0.0.1:8774"


def test_standalone_health_and_local_service_boundaries(tmp_path):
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
    live = TestClient(create_app(create_runtime(settings), speech=speech), base_url=LIVE)
    contest = TestClient(create_app(create_runtime(replace(settings, mode=Mode.CONTEST)), speech=speech),
                         base_url=CONTEST)
    for client, origin, other, allowed in ((live, LIVE, CONTEST, True), (contest, CONTEST, LIVE, False)):
        health = client.get("/api/v3/health")
        assert health.json()["configured"] == dict.fromkeys(("map", "location", "speech"), allowed) | {"model": True}
        assert health.headers["cache-control"] == "no-store"
        assert all(value not in health.text for value in ("stand-in", "model-secret"))
        assert "configured" not in client.get("/api/v3/health", headers={"Origin": other}).json()
        assert "configured" not in client.get("/api/v3/health", headers={"Host": "other.test:8773"}).json()
        assert "dual_mode" not in health.json()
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


@pytest.mark.parametrize("mode", [Mode.LIVE, Mode.CONTEST, Mode.DEV])
def test_implicit_comfort_uses_current_state_and_never_exceeds_cap(tmp_path, mode):
    runtime = create_runtime(Settings(mode=mode, catalog="all10", ledger_path=tmp_path / "turns.jsonl"))
    client = TestClient(create_app(runtime))
    turn = "/api/v3/turn"
    first = client.post(turn, json={"query": "把空调温度调到28度"}).json()
    session = {"session_id": first["session_id"]}
    for query, expected in (("空调吹得我有些凉", 29), ("座舱里感觉有点冷", 30), ("我觉得挺冷", 30)):
        answer = client.post(turn, json={**session, "query": query}).json()
        assert answer["status"] == "success"
        assert answer["vehicle"]["temperature_c"] == expected and answer["usage"]["llm_calls"] == 0
    assert answer["operations"] == []
    question = client.post(turn, json={**session, "query": "车内有点闷？"}).json()
    assert question["status"] == "clarify" and question["operations"] == []
    ventilation = client.post(turn, json={**session, "query": "座舱里有些不透气"}).json()
    assert ventilation["vehicle"]["climate"] == "fan"
    assert ventilation["actual_calls"][0]["tool"] == "climate_mode"
    undo = client.post(turn, json={**session, "query": "撤销刚才的通风操作"}).json()
    assert undo["vehicle"]["climate"] == "comfort" and undo["path"] == "fast"
    assert undo["usage"]["llm_calls"] == 0
    for query in ("此刻空调温度是几度？", "请问主驾驶的温度现在是多少", "查询当前音量"):
        report = client.post(turn, json={**session, "query": query}).json()
        assert report["path"] == "fast" and report["vehicle"]["temperature_c"] == 30
        assert report["actual_calls"][0]["tool"] == "vehicle_status" and report["operations"] == []
        assert report["usage"]["llm_calls"] == 0
    client.post(turn, json={**session, "query": "把空调温度调到17度"})
    cooled = client.post(turn, json={**session, "query": "车内感觉有些热"}).json()
    assert cooled["vehicle"]["temperature_c"] == 16 and len(cooled["operations"]) == 1
    lower_limit = client.post(turn, json={**session, "query": "座舱里还是很热"}).json()
    assert lower_limit["vehicle"]["temperature_c"] == 16 and lower_limit["operations"] == []


def test_implicit_dining_requires_live_location_and_marks_contest_mock(tmp_path):
    def ask(mode):
        settings = Settings(mode=mode, catalog="all10", ledger_path=tmp_path / f"{mode}.jsonl")
        with TestClient(create_app(create_runtime(settings))) as client:
            return client.post("/api/v3/turn", json={"query": "我感觉有些口干"}).json()

    live = ask(Mode.LIVE)
    assert live["status"] == "clarify" and "城市或地标" in live["reply"] and live["actual_calls"] == []
    contest = ask(Mode.CONTEST)
    assert contest["status"] == "success" and "模拟当前位置" in contest["reply"]
    assert [call["tool"] for call in contest["actual_calls"]] == ["dining_search"]
    assert contest["actual_calls"][0]["result"]["source"] == "mock"
