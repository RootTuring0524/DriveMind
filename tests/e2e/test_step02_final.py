"""Step 2 formal host with authentic A/B/C ports; only vendor I/O uses fixtures."""
import asyncio
import io
import json
from pathlib import Path
import wave
from uuid import uuid4

import httpx
import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.bootstrap_v2 import RuntimeConfigV2
from backend.providers.v2 import GatewaySettings, OpenAICompatibleCompletion
from backend.services.maps.js_proxy import AMapJSProxy
from backend.services.network import AMapTransport
from backend.speech.asr import SpeechAdapter
from backend.speech.provider import AudioClip, Transcription
from backend.step02 import HostSettings, create_host
from backend.step02_auth import TOKEN_COOKIE
from contracts.schemas import utc_now
from contracts.v2.core import DomainProfile, ExecutionProfile, RunMode
from contracts.v2.vehicle import VehicleInitialState

OPERATOR = "fixture-operator-0123456789-long-value"
OBSERVER = "fixture-observer-0123456789-long-value"
ORIGIN = "http://127.0.0.1"
WEB_KEY = "fixturewebkey0123456789"
JS_KEY = "fixturejskey01234567890"
SECURITY = "fixturesecurity0123456"
TONE = Path("frontend/tests/fixtures/cloud-tts-tone.mp3")


def settings(mode=RunMode.DEV, playback="local"):
    live = mode == RunMode.LIVE
    profile = ExecutionProfile(mode=mode, domain_profile=DomainProfile.STEP2_EXTENSION,
                               model_backend="mock" if mode == RunMode.DEV else "real",
                               business_backend="authorized" if live else "fixture",
                               map_tiles="authorized" if live else "synthetic")
    gateway = GatewaySettings("mock", "drivemind-v2-mock", retries=0) if mode == RunMode.DEV else GatewaySettings(
        "qwen", "qwen-plus", "https://dashscope.aliyuncs.com/compatible-mode/v1", "fixture-model-credential", retries=0,
    )
    return HostSettings(RuntimeConfigV2(profile, gateway), ORIGIN, OPERATOR, OBSERVER, WEB_KEY, JS_KEY, SECURITY, playback)


@pytest.fixture
def dist(tmp_path):
    (tmp_path / "index.html").write_text("<head><title>DriveMind test assets</title></head>", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    return tmp_path


def client(app):
    return TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50000))


def session(web, token=OPERATOR):
    response = web.post("/api/v2/host/login", json={"token": token})
    assert response.status_code == 204
    assert "HttpOnly" in response.headers["set-cookie"] and "SameSite=strict" in response.headers["set-cookie"]
    return tab(web)


def tab(web):
    response = web.post("/api/v2/host/session", json={})
    assert response.status_code == 200
    return response.json()["session_id"]


def query(web, session_id, text, **kwargs):
    return web.post("/api/v2/chat", json={
        "session_id": session_id, "request_id": str(uuid4()), "query": text, "input_source": "text", **kwargs,
    })


def socket(web, sid):
    return web.websocket_connect("ws://127.0.0.1/ws/v2/events", params={"session_id": sid},
                                 headers={"Origin": ORIGIN})


def vehicle_event(events, *, reason=None):
    for _ in range(6):
        frame = events.receive_json()
        if frame["type"] == "vehicle_state" and (reason is None or frame["reason"] == reason):
            return frame["state"]
    pytest.fail("No matching authoritative snapshot")


def test_authentication_session_grants_origin_and_legacy_boundary(dist):
    app = create_host(settings(), dist=dist)
    with client(app) as web:
        assert 'name="drivemind-host" content="formal"' in web.get("/v2").text
        assert web.get("/api/v2/vehicle/state").status_code == 403
        assert web.get("/api/v1/health").status_code == 403
        assert web.post("/api/v2/host/login", json={"token": OPERATOR}, headers={"Origin": "https://other.example"}).status_code == 403
        assert web.post("/api/v2/host/login", json={"token": OPERATOR, "role": "driver"}).status_code == 403
        assert web.post("/api/v2/host/login", json={"token": "wrong"}).status_code == 403
        mine = session(web)
        original_cookie = web.cookies[TOKEN_COOKIE]
        assert web.get("/api/v1/health").status_code == 200
        assert web.get("/api/v2/host").json()["music"] is True
        assert query(web, str(uuid4()), "给主驾驶设置25度").status_code == 403
        result = query(web, mine, "将主驾驶空调调到25度")
        assert result.json()["execution"]["outcomes"][0]["result"]["state"]["version"] == 1
        assert web.get("/api/v1/vehicle/state").json()["driver_temperature_c"] == 25
        web.cookies.clear()
        readonly = session(web, OBSERVER)
        assert web.get("/api/v1/health").status_code == 403
        assert web.get("/api/v2/host").json()["music"] is False
        assert query(web, mine, "查询当前车况").status_code == 403
        denial = query(web, readonly, "将主驾驶空调调到29度").json()
        assert denial["execution"]["outcomes"][0]["status"] == "denied"
        assert web.get("/api/v2/vehicle/state").json()["driver_temperature_c"] == 25
        with pytest.raises(WebSocketDisconnect) as wrong_owner:
            with socket(web, mine):
                pytest.fail("Wrong browser must not observe another session")
        assert wrong_owner.value.code == 1008
        switch = client(app)
        # Replay the operator cookie only to exercise revocation independently of the observer.
        web.cookies.clear()
        web.cookies.set(TOKEN_COOKIE, original_cookie)
        assert web.post("/api/v2/host/logout").status_code == 204
        switch.cookies.set(TOKEN_COOKIE, original_cookie)
        assert query(switch, mine, "查询当前车况").status_code == 403
        assert web.get("/_AMapService/v3/vectormap").status_code == 403


def test_actual_stream_reset_and_history_cursor_with_existing_sockets(dist):
    app = create_host(settings(), testing=True, dist=dist)
    with client(app) as web:
        a = session(web)
        b = tab(web)
        with socket(web, a) as first, socket(web, b) as second:
            initial = vehicle_event(first)
            assert vehicle_event(second) == initial
            after = query(web, a, "将主驾驶空调调到25度").json()["execution"]["outcomes"][0]["result"]["state"]
            assert vehicle_event(second, reason="update") == after
            values = {name: after[name] for name in VehicleInitialState.model_fields}
            web.portal.call(app.state.services.simulator.reset_v2_for_test,
                            VehicleInitialState.model_validate(values | {"driver_temperature_c": 18}))
            changed = vehicle_event(first, reason="reconnect")
            assert vehicle_event(second, reason="reconnect") == changed
            assert changed["stream_id"] != after["stream_id"] and changed["version"] == 0
            assert changed["driver_temperature_c"] == 18
            for stream, version, code in ((initial["stream_id"], 0, "vehicle_stream_changed"),
                                          (changed["stream_id"], 1, "history_cursor_expired")):
                answer = web.get("/api/v2/vehicle/history", params={"stream_id": stream, "after_version": version})
                assert answer.status_code == 409 and answer.json()["code"] == code


def test_ten_turns_through_real_host_and_same_vehicle_but_isolated_context(dist):
    with client(create_host(settings(), dist=dist)) as web:
        sid = session(web)
        other = tab(web)
        for turn in range(1, 11):
            text = ("将主驾驶空调调到25度" if turn == 1 else
                    "再低两度" if turn == 10 else "查询当前车辆状态")
            answer = query(web, sid, text)
            assert answer.status_code == 200 and answer.json()["status"] == "success"
        final = answer.json()["execution"]["outcomes"][0]["result"]["state"]
        assert final["driver_temperature_c"] == 23 and final["version"] == 2
        assert query(web, other, "再低两度").json()["status"] == "clarify"
        assert web.get("/api/v2/vehicle/state").json() == final


def test_formal_evaluation_sandbox_never_mutates_operational_vehicle(dist):
    with client(create_host(settings(), dist=dist)) as web:
        sid = session(web)
        owner = {"session_id": sid, "profile": "dev", "domain_profile": "step2_extension"}
        data = {"action": "query", "request_id": str(uuid4()), "query": "将主驾驶空调调到25度", "input_source": "text", **owner}
        assert web.post("/api/v2/evaluation", json=data).status_code == 403
        scope = web.post("/api/v2/host/sandbox", json={"session_id": sid}).json()
        outcome = web.post("/api/v2/evaluation", json=data | {"sandbox": scope}).json()
        assert outcome["actual_calls"][0]["outcome"]["result"]["state"]["driver_temperature_c"] == 25
        original = web.get("/api/v2/vehicle/state").json()
        assert original["version"] == 0
        own_cookie = web.cookies[TOKEN_COOKIE]
        web.cookies.clear()
        session(web)
        assert web.post("/api/v2/evaluation", json=data | {"sandbox": scope}).status_code == 403
        web.cookies.clear()
        web.cookies.set(TOKEN_COOKIE, own_cookie)
        for kind, code in (("model_timeout", "model_timeout"), ("model_error", "model_error"), ("tool_failure", "tool_failure")):
            fault = {"kind": kind, **({"tool_id": "set_driver_temperature"} if kind == "tool_failure" else {})}
            answer = web.post("/api/v2/evaluation", json=data | {"sandbox": scope, "fault": fault})
            assert answer.status_code == 200 and answer.json()["error"]["code"] == code
        reset = web.post("/api/v2/evaluation", json={
            "action": "reset", "request_id": str(uuid4()), "sandbox": scope, "profile": "dev",
            "domain_profile": "step2_extension",
        })
        assert reset.status_code == 200 and reset.json()["state"]["version"] == 0
        assert web.get("/api/v2/vehicle/state").json() == original


class SpeechFixture:
    def __init__(self):
        self.phrases = []

    async def transcribe(self, _metadata, _data):
        return Transcription("将主驾驶空调调到25度")

    async def synthesize(self, phrase):
        self.phrases.append(phrase)
        return AudioClip(TONE.read_bytes(), "audio/mpeg")


def upload(web, sid, recording):
    with io.BytesIO() as stream:
        with wave.open(stream, "wb") as audio:
            audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            audio.writeframes(bytes(32000))
        wav = stream.getvalue()
    metadata = {"session_id": sid, "recording_id": recording, "mime_type": "audio/wav",
                "duration_ms": 1000, "size_bytes": len(wav)}
    return web.post("/api/v2/speech/transcriptions", files={
        "metadata": (None, json.dumps(metadata)), "audio": ("recording.wav", wav, "audio/wav"),
    })


def test_trusted_speech_full_roundtrip_and_foreign_recordings(dist, monkeypatch):
    fixture = SpeechFixture()
    monkeypatch.setattr("backend.step02.configured_speech", lambda *_: SpeechAdapter(fixture, fixture))
    with client(create_host(settings(playback="dashscope"), dist=dist)) as web:
        sid = session(web)
        peer = tab(web)
        recording = str(uuid4())
        invented = str(uuid4())
        assert query(web, sid, "将主驾驶空调调到24度", input_source="edited_transcript", recording_id=invented).status_code == 403
        assert upload(web, sid, recording).json()["status"] == "final"
        assert query(web, peer, "查询当前车况", input_source="edited_transcript", recording_id=recording).status_code == 403
        turn = query(web, sid, "将主驾驶空调调到24度", input_source="edited_transcript", recording_id=recording).json()
        assert turn["execution"]["outcomes"][0]["result"]["state"]["driver_temperature_c"] == 24
        speech = turn["speech"]
        uri = f"/api/v2/speech/playback/{speech['playback_id']}/audio"
        assert web.get(uri, params={"session_id": peer}).status_code == 403
        assert web.get(f"/api/v2/speech/playback/{invented}/audio", params={"session_id": sid}).status_code == 403
        assert not fixture.phrases
        assert web.get(uri, params={"session_id": sid, "text": "untrusted"}).status_code == 400
        assert not fixture.phrases
        delivered = web.get(uri, params={"session_id": sid})
        assert delivered.status_code == 200 and delivered.content == TONE.read_bytes()
        assert delivered.headers["cache-control"] == "no-store"
        assert fixture.phrases == [speech["spoken_text"]]
        assert web.get(uri, params={"session_id": sid}).status_code == 409
        assert query(web, sid, "查询车况", input_source="edited_transcript", recording_id=recording).status_code == 403
        with socket(web, sid) as events:
            state = vehicle_event(events)
            frame = {"type": "playback_receipt", "session_id": sid, "playback_id": speech["playback_id"],
                     "timestamp": utc_now().isoformat(), "sequence": 0, "status": "started"}
            events.send_json(frame)
            events.send_json({"type": "vehicle_subscribe", "after": {"stream_id": state["stream_id"], "version": state["version"]}})
            vehicle_event(events, reason="reconnect")
            events.send_json(frame | {"sequence": 1, "status": "completed"})
            events.send_json(frame)
            with pytest.raises(WebSocketDisconnect) as replay:
                vehicle_event(events, reason="reconnect")
            assert replay.value.code == 1008
        cancelled = str(uuid4())
        assert upload(web, sid, cancelled).json()["status"] == "final"
        assert web.post("/api/v2/speech/transcriptions/cancel", json={"session_id": sid, "recording_id": cancelled}).json()["status"] == "cancelled"
        assert query(web, sid, "查询车况", input_source="edited_transcript", recording_id=cancelled).status_code == 403
        await_stop = str(uuid4())
        assert upload(web, sid, await_stop).status_code == 200
        playback = query(web, sid, "查询当前车辆状态", input_source="edited_transcript", recording_id=await_stop).json()["speech"]["playback_id"]
        assert web.post("/api/v2/speech/playback/control", json={"session_id": sid, "playback_id": playback, "action": "interrupt"}).status_code == 204
        assert web.get(f"/api/v2/speech/playback/{playback}/audio", params={"session_id": sid}).status_code == 409


async def public_dns(_host):
    return ("1.1.1.1",)


def test_live_real_gateway_guard_and_amap_transport_fail_closed(dist, monkeypatch):
    seen = []
    bad = False
    route = False

    def model(request):
        assert request.url.host == "dashscope.aliyuncs.com"
        body = json.loads(request.content)
        assert "find_songs" not in {tool["function"]["name"] for tool in body.get("tools", [])}
        if body["messages"][-1]["role"] == "user":
            manual = {"kind": "manual_origin"}
            args = {"origin": manual, "destination": {"kind": "address", "text": "示例终点"}} if route else {"location": manual}
            message = {"role": "assistant", "tool_calls": [{
                "id": "travel_call", "type": "function",
                "function": {"name": "plan_route" if route else "get_weather", "arguments": json.dumps(args)},
            }]}
        else:
            message = {"role": "assistant", "content": "天气查询结束。"}
        return httpx.Response(200, json={"choices": [{"message": message}], "usage": {"prompt_tokens": 9, "completion_tokens": 1}})

    def web_service(request):
        assert request.headers["Host"] == "restapi.amap.com" and request.url.params["key"] == WEB_KEY
        seen.append(request.url.path)
        if bad:
            return httpx.Response(302, headers={"Location": "https://unexpected.example"})
        if request.url.path == "/v3/geocode/regeo":
            return httpx.Response(200, json={"status": "1", "regeocode": {"addressComponent": {"adcode": "110101"}}})
        if request.url.path == "/v3/geocode/geo":
            return httpx.Response(200, json={"status": "1", "geocodes": [
                {"formatted_address": "示例终点", "location": "116.410000,39.910000"},
            ]})
        if request.url.path == "/v5/direction/driving":
            assert request.url.params["origin"] == "116.400000,39.900000"
            return httpx.Response(200, json={"status": "1", "route": {"paths": [{
                "distance": "1600", "cost": {"duration": "300"},
                "polyline": "116.400000,39.900000;116.410000,39.910000",
            }]}})
        assert request.url.path == "/v3/weather/weatherInfo"
        return httpx.Response(200, json={"status": "1", "lives": [{
            "city": "北京", "weather": "晴", "temperature": "17", "reporttime": "2026-12-03 10:00:00",
        }]})

    model_http = httpx.AsyncClient(transport=httpx.MockTransport(model))
    monkeypatch.setattr("backend.bootstrap_v2.OpenAICompatibleCompletion",
                        lambda config, _: OpenAICompatibleCompletion(config, model_http))
    monkeypatch.setattr("backend.step02.AMapTransport", lambda: AMapTransport(
        resolver=public_dns, transport=httpx.MockTransport(web_service), retry_read_once=False,
    ))
    try:
        with client(create_host(settings(RunMode.LIVE), dist=dist)) as web:
            sid = session(web)
            configured = web.get("/api/v2/host").json()
            assert configured["mode"] == "live" and configured["mapKey"] == JS_KEY and not configured["music"]
            assert SECURITY not in str(configured) and WEB_KEY not in str(configured)
            assert web.get("/api/v1/health").status_code == 403
            assert web.post("/api/v2/host/sandbox", json={"session_id": sid}).status_code == 403
            location = {"manual_origin": {"kind": "map_pin", "coordinates": {
                "longitude": 116.40, "latitude": 39.90, "crs": "GCJ-02",
            }}}
            response = query(web, sid, "查询手动起点天气", location=location)
            assert response.status_code == 200, response.text
            result = response.json()["execution"]["outcomes"][0]["result"]
            assert result["temperature_c"] == 17 and result["provenance"]["source"] == "live"
            assert seen == ["/v3/geocode/regeo", "/v3/weather/weatherInfo"]
            route = True
            mapped = query(web, sid, "规划路线到示例终点", location=location).json()
            path = mapped["execution"]["outcomes"][0]["result"]["routes"][0]
            assert path["distance_m"] == 1600 and path["duration_s"] == 300
            assert path["provenance"]["source"] == "live" and len(path["geometry"]) == 2
            assert seen[-2:] == ["/v3/geocode/geo", "/v5/direction/driving"]
            route = False
            bad = True
            failed = query(web, sid, "查询手动起点天气", location=location).json()
            assert failed["execution"]["outcomes"][0]["error"]["code"] == "provider_error"
            assert seen[-1] == "/v3/geocode/regeo" and len(seen) == 5
    finally:
        asyncio.run(model_http.aclose())


@pytest.mark.parametrize("failure", ["dns", "redirect", "script", "reflected"])
def test_amap_proxy_public_pin_fixed_paths_and_secret_redaction(dist, monkeypatch, failure):
    requests = []

    async def dns(host):
        assert host == "fmap01.amap.com"
        return ("127.0.0.1",) if failure == "dns" else ("1.1.1.1",)

    def tiles(request):
        requests.append(request)
        assert request.url.host == "1.1.1.1"
        assert request.headers["host"] == request.extensions["sni_hostname"] == "fmap01.amap.com"
        assert request.url.path == "/v3/vectormap" and request.url.params["jscode"] == SECURITY
        assert "cookie" not in request.headers and "authorization" not in request.headers
        if len(requests) == 1:
            return httpx.Response(200, headers={"content-type": "application/octet-stream"}, content=b"test-tile")
        if failure == "redirect":
            return httpx.Response(302, headers={"location": "https://different.example/"})
        if failure == "script":
            return httpx.Response(200, headers={"content-type": "application/javascript"}, content=b"script")
        return httpx.Response(200, json={"secret": SECURITY})

    monkeypatch.setattr("backend.step02.AMapJSProxy", lambda key, code, origin: AMapJSProxy(
        key, code, origin, resolver=dns, transport=httpx.MockTransport(tiles),
    ))
    address = "/_AMapService/v3/vectormap"
    with client(create_host(settings(RunMode.LIVE), dist=dist)) as web:
        assert web.get(address).status_code == 403
        session(web)
        assert web.get("/_AMapService/v3/place/text").status_code == 404
        assert web.post(address).status_code == 405
        assert web.get(address, params={"url": "https://different.example"}).status_code == 400
        assert web.get(address, params={"jscode": "override"}).status_code == 400
        assert web.get(address + "?x=1&x=2").status_code == 400
        assert not requests
        sample = web.get(address, params={"x": "1", "y": "2", "z": "3", "key": JS_KEY})
        if failure != "dns":
            assert sample.content == b"test-tile" and sample.headers["x-content-type-options"] == "nosniff"
            sample = web.get(address)
        assert sample.status_code == 502 and SECURITY not in sample.text
        assert len(requests) == (0 if failure == "dns" else 2)


def test_audio_request_disconnect_cancels_pending_synthesis_without_leak():
    from starlette.requests import Request

    from backend.api.v2 import until_disconnected
    from contracts.v2.events import SpokenReply

    async def scenario():
        started, released = asyncio.Event(), asyncio.Event()

        class LongTone:
            async def synthesize(self, _text):
                started.set()
                try:
                    await asyncio.Future()
                finally:
                    released.set()

        speech = SpeechAdapter(None, LongTone())
        sid, playback = uuid4(), uuid4()
        speech.issue_playback(sid, SpokenReply(playback_id=playback, spoken_text="测试"))

        async def receive():
            await started.wait()
            return {"type": "http.disconnect"}

        assert await until_disconnected(Request({"type": "http"}, receive), speech.synthesize_playback(sid, playback)) is None
        assert released.is_set()
        await speech.close()

    asyncio.run(scenario())


def test_contest_has_real_model_adapter_but_cannot_enable_cloud_business(dist, monkeypatch):
    def deny_map():
        pytest.fail("Contest must not create an AMap transport")

    monkeypatch.setattr("backend.step02.AMapTransport", deny_map)
    with client(create_host(settings(RunMode.CONTEST), dist=dist)) as web:
        sid = session(web)
        details = web.get("/api/v2/host").json()
        assert details == {"mode": "contest", "authenticated": True, "playback": "local", "music": True, "mapKey": ""}
        assert web.get("/_AMapService/v3/vectormap").status_code == 403
        assert web.app.state.v2.runtime.profile.model_backend == "real"
        assert web.app.state.v2.runtime.profile.business_backend == "fixture"
        assert web.post("/api/v2/host/sandbox", json={"session_id": sid}).status_code == 200


@pytest.mark.parametrize("media_type", ["application/json", "application/octet-stream"])
def test_amap_bootstrap_jsonp_has_fixed_upstream_and_validated_callback(media_type):
    from backend.api.v2_ports import PortError

    async def scenario():
        async def dns(host):
            assert host == "restapi.amap.com"
            return ("1.1.1.1",)

        def vendor(request):
            assert request.headers["Host"] == "restapi.amap.com"
            assert request.url.path == "/v3/log/init"
            assert "callback" not in request.url.params
            assert request.url.params["jscode"] == SECURITY
            assert request.url.params["appname"] == ORIGIN
            assert request.url.params["resolution"] == "1440*900"
            return httpx.Response(200, json={"status": "1", "text": "</script>"},
                                  headers={"content-type": media_type})

        proxy = AMapJSProxy(JS_KEY, SECURITY, ORIGIN, resolver=dns, transport=httpx.MockTransport(vendor))
        try:
            with pytest.raises(PortError):
                await proxy.get("/v3/log/init", [("callback", "bad();alert")])
            body, returned_type = await proxy.get("/v3/log/init", [
                ("callback", "AMap.loader"), ("appname", "http%3A%2F%2Funtrusted"), ("resolution", "1440*900"),
            ])
            assert returned_type == "application/javascript"
            assert body.startswith(b"AMap.loader(") and b"</script>" not in body
            assert SECURITY.encode() not in body
        finally:
            await proxy.aclose()

    asyncio.run(scenario())


def test_destination_dialogue_clarifies_and_routes_only_to_trusted_choice(dist, monkeypatch):
    network = []
    destination = "116.400000,39.900000"
    nearby = "116.410000,39.910000"

    def vendor(request):
        path = request.url.path
        network.append(path)
        if path == "/v5/place/text":
            term = request.url.params["keywords"]
            targets = (
                [("entrance-north", "示例大学北校区-北门", "116.401000,39.901000"),
                 ("entrance-east", "示例大学北校区-东门", "116.402000,39.902000")]
                if "门" in term else
                [("north", "示例大学北校区", destination), ("south", "示例大学南校区", nearby)]
            )
            return httpx.Response(200, json={"status": "1", "pois": [
                {"id": identity, "name": label, "location": point, "address": label}
                for identity, label, point in targets
            ]})
        if path == "/v3/geocode/geo":
            return httpx.Response(200, json={"status": "1", "geocodes": [
                {"formatted_address": "验证出发地", "location": "116.390000,39.890000"},
            ]})
        assert path == "/v5/direction/driving"
        assert request.url.params["destination"] in {destination, "116.401000,39.901000"}
        return httpx.Response(200, json={"status": "1", "route": {"paths": [{
            "distance": "1200", "cost": {"duration": "240"},
            "polyline": f'116.390000,39.890000;{request.url.params["destination"]}',
        }]}})

    monkeypatch.setattr("backend.step02.AMapTransport", lambda: AMapTransport(
        resolver=public_dns, transport=httpx.MockTransport(vendor), retry_read_once=False,
    ))
    app = create_host(settings(RunMode.LIVE), dist=dist)
    with client(app) as web:
        sid = session(web)
        peer = tab(web)
        with socket(web, sid) as feed:
            vehicle_event(feed)
            found = query(web, sid, "我想去示例大学").json()
            assert found["status"] == "clarify" and "校区、入口" in found["reply"]
            assert found["speech"]["spoken_text"] == found["reply"]
            places = found["execution"]["outcomes"][0]["result"]["candidates"]
            assert [p["name"] for p in places] == ["示例大学北校区", "示例大学南校区"]
            assert network == ["/v5/place/text"]
            for _ in range(6):
                frame = feed.receive_json()
                if frame["type"] == "ui_result_set":
                    result_view = frame["result_set"]
                    break
            else:
                pytest.fail("No place candidate view published")
            first = {
                "view_id": result_view["view_id"], "result_set_id": result_view["result_set_id"],
                "revision": result_view["revision"], "position": 1, "entity_id": places[0]["entity_id"],
            }
            assert query(web, peer, "就去这里", ui=first).json()["error"]["code"] == "ui_context_invalid"
            selected = query(web, sid, "第一个").json()
            assert selected["status"] == "clarify" and "从什么地址出发" in selected["reply"]
            assert network == ["/v5/place/text"]
            route = query(web, sid, "从验证出发地出发").json()
            assert route["status"] == "success" and "1.20 公里" in route["reply"]
            assert network[-2:] == ["/v3/geocode/geo", "/v5/direction/driving"]
            details = query(web, sid, "路线详情").json()
            assert details["status"] == "success" and "4 分钟" in details["reply"]
            gates = query(web, sid, "有哪些门").json()
            assert gates["status"] == "clarify" and gates["execution"]["outcomes"][0]["result"]["status"] == "ambiguous"
            assert gates["execution"]["plan"]["steps"][0]["call"]["arguments"]["query"]["text"] == "示例大学北校区 门"
            planned = query(web, sid, "去北门", location={"manual_origin": {"kind": "address", "text": "验证出发地"}}).json()
            assert planned["status"] == "success"
            assert planned["execution"]["plan"]["steps"][0]["call"]["name"] == "plan_route"
            assert web.get("/api/v2/vehicle/state").json()["version"] == 0
