import asyncio
from dataclasses import replace

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr

from drivemind.api import AUDIO_LIMIT, SYNTHESIZE, TRANSCRIBE, create_app
from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Mode
from drivemind.core.registry import ToolFailure

LOCAL_ORIGIN = "http://127.0.0.1:8773"
BROWSER_HEADERS = {"Sec-Fetch-Site": "same-origin"}


class SpeechFixture:
    def __init__(self):
        self.calls = []

    async def transcribe(self, audio, media_type):
        self.calls.append((audio, media_type))
        return "请查看广州天气"

    async def synthesize(self, text):
        self.calls.append(text)
        return b"local audio fixture", "audio/wav"


def configured(tmp_path):
    return Settings(mode=Mode.LIVE, ledger_path=tmp_path / "ledger.jsonl")


def test_map_proxy_uses_only_configured_js_credentials_and_known_upstreams(tmp_path, monkeypatch, caplog):
    settings = replace(configured(tmp_path), amap_js_key=SecretStr("browser-js-key"),
                       amap_js_security_code=SecretStr("server-js-code"), amap_web_key=SecretStr("server-web-key"))
    upstream = []

    def transport(request):
        assert request.url.params["key"] == "browser-js-key"
        assert request.url.params["jscode"] == "server-js-code"
        assert "JSCODE" not in request.url.params and "server-web-key" not in str(request.url)
        assert "cookie" not in request.headers
        upstream.append(request.url)
        if request.url.params.get("timeout"):
            raise httpx.ReadTimeout("map transport fixture timed out")
        if secret := request.url.params.get("echo"):
            return httpx.Response(200, json={"echo": f"server-{secret}"})
        if request.url.params.get("redirect"):
            return httpx.Response(302, headers={"Location": "https://outside.test/"})
        return httpx.Response(200, content=b"map fixture", headers={
            "Content-Type": "application/octet-stream", "Set-Cookie": "upstream-cookie=example",
        })

    async_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: async_client(transport=httpx.MockTransport(transport), **kw))

    with caplog.at_level("INFO", logger="httpx"), TestClient(create_app(create_runtime(settings)),
                                                            base_url=LOCAL_ORIGIN) as client:
        config = client.get("/api/v3/map/config")
        assert config.json() == {"status": "available", "provider": "amap", "js_key": "browser-js-key",
                                 "security_service_url": "/_AMapService"}
        assert config.headers["cache-control"] == "no-store"
        proxy = client.get("/_AMapService/v4/map/styles?key=wrong&JSCODE=wrong&z=12",
                           headers={**BROWSER_HEADERS, "Cookie": "unrelated-cookie=x"})
        assert proxy.status_code == 200 and proxy.content == b"map fixture"
        assert proxy.headers["cache-control"] == "no-store"
        assert proxy.headers["cross-origin-resource-policy"] == "same-origin"
        assert "set-cookie" not in proxy.headers
        assert upstream[0].host == "webapi.amap.com" and upstream[0].params["z"] == "12"
        assert client.get("/_AMapService/v3/vectormap", headers={"Referer": f"{LOCAL_ORIGIN}/"}).status_code == 200
        assert upstream[1].host == "fmap01.amap.com"
        assert client.get("/_AMapService/v3/geocode/geo", headers=BROWSER_HEADERS).status_code == 404
        assert client.get("/_AMapService/v3/vectormap").status_code == 403
        assert client.get("/_AMapService/v3/vectormap", headers={"Sec-Fetch-Site": "same-site"}).status_code == 403
        assert client.get("/_AMapService/v3/vectormap", headers={"Origin": "http://localhost:8773"}).status_code == 403
        assert client.get("/_AMapService/v3/vectormap", headers={**BROWSER_HEADERS,
                          "Referer": "https://foreign.test/"}).status_code == 403
        assert client.get("https://foreign.test/_AMapService/v3/vectormap", headers=BROWSER_HEADERS).status_code == 403
        assert client.get("https://foreign.test/api/v3/map/config", headers=BROWSER_HEADERS).json()["js_key"] is None
        assert client.get("/_AMapService/v3/vectormap?extra=server-web-key", headers=BROWSER_HEADERS).status_code == 400
        assert len(upstream) == 2
        for suffix in ("js-code", "web-key"):
            echoed = client.get(f"/_AMapService/v3/vectormap?echo={suffix}", headers=BROWSER_HEADERS)
            assert echoed.status_code == 502 and echoed.content == b""
        redirect = client.get("/_AMapService/v3/vectormap?redirect=1", headers={"Origin": LOCAL_ORIGIN})
        assert redirect.status_code == 502 and "location" not in redirect.headers
        assert client.get("/_AMapService/v3/vectormap?timeout=1", headers=BROWSER_HEADERS).status_code == 504
        assert len(upstream) == 6
    upstream_logs = [record.getMessage() for record in caplog.records if "amap.com/" in record.getMessage()]
    assert len(upstream_logs) == len(upstream) - 1  # no HTTP response to log on timeout
    assert all(secret not in message for message in upstream_logs
               for secret in ("server-js-code", "server-web-key", "browser-js-key"))


def test_map_and_speech_without_providers_have_explicit_unavailable_status(tmp_path):
    settings = configured(tmp_path)
    with TestClient(create_app(create_runtime(settings)), base_url=LOCAL_ORIGIN) as client:
        assert client.get("/api/v3/map/config").json() == {
            "status": "unavailable", "provider": "amap", "js_key": None, "security_service_url": None,
        }
        assert client.get("/_AMapService/v3/vectormap", headers=BROWSER_HEADERS).status_code == 503
        result = client.post(TRANSCRIBE, files={"audio": ("memo.webm", b"audio", "audio/webm")})
        assert result.status_code == 503
        assert result.json() == {"status": "unavailable", "provider": "bailian", "reason": "not_configured"}


def test_http_speech_roundtrip_stays_on_existing_turn_contract(tmp_path):
    speech = SpeechFixture()
    with TestClient(create_app(create_runtime(configured(tmp_path)), speech=speech)) as client:
        recognition = client.post(TRANSCRIBE, files={"audio": ("memo.webm", b"audio", "audio/webm;codecs=opus")})
        assert recognition.status_code == 200
        assert recognition.json() == {"status": "ok", "provider": "bailian", "transcript": "请查看广州天气"}
        assert recognition.headers["cache-control"] == "no-store"
        result = client.post("/api/v3/turn", json={"query": "温度调到23度", "input_source": "transcript"}).json()
        assert result["vehicle"]["temperature_c"] == 23
        spoken = client.post(SYNTHESIZE, json={"text": result["speech"]})
        assert spoken.status_code == 200 and spoken.headers["content-type"] == "audio/wav"
        assert spoken.content == b"local audio fixture"
        assert speech.calls == [(b"audio", "audio/webm"), result["speech"]]


def test_speech_rejects_cross_origin_and_bad_uploads_before_calling_adapter(tmp_path):
    speech = SpeechFixture()
    with TestClient(create_app(create_runtime(configured(tmp_path)), speech=speech)) as client:
        assert client.post(SYNTHESIZE, headers={"Origin": "https://elsewhere.test"},
                           json={"text": "文字"}).status_code == 403
        assert client.post(TRANSCRIBE, files={"audio": ("a", b"audio", "application/json")}).status_code == 415
        assert client.post(TRANSCRIBE, files={"audio": ("a", b"", "audio/wav")}).status_code == 415
        files = [("audio", ("one", b"1", "audio/wav")), ("audio", ("two", b"2", "audio/wav"))]
        assert client.post(TRANSCRIBE, files=files).status_code == 415
        assert client.post(TRANSCRIBE, files={"audio": ("a", b"a" * (AUDIO_LIMIT + 1), "audio/wav")}).status_code == 413

        def chunks():
            yield b"--test\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"a\"\r\n"
            yield b"Content-Type: audio/wav\r\n\r\n" + b"a" * (AUDIO_LIMIT + 16 * 1024)
            yield b"\r\n--test--"

        assert client.post(TRANSCRIBE, headers={"Content-Type": "multipart/form-data; boundary=test"},
                           content=chunks()).status_code == 413
        assert client.post(SYNTHESIZE, json={"text": " "}).status_code == 422
        assert client.post(SYNTHESIZE, json={"text": "a" * 301}).status_code == 422
        assert client.post(SYNTHESIZE, json={"text": "a" * 9000}).status_code == 413
        assert not speech.calls


def test_speech_empty_transcript_is_no_speech_and_keeps_channel_ready(tmp_path):
    class EmptySpeech:
        async def transcribe(self, audio, media_type):
            raise ValueError("empty transcript")

        async def synthesize(self, text):
            return b"fixture", "audio/wav"

    runtime = create_runtime(configured(tmp_path))
    with TestClient(create_app(runtime, speech=EmptySpeech())) as client:
        response = client.post(TRANSCRIBE, files={"audio": ("memo.wav", b"fixture", "audio/wav")})
        assert response.status_code == 503
        # Frozen public enum stays unchanged; the diagnostic header carries the
        # more precise no-speech cause for the cockpit.
        assert response.json()["reason"] == "service_unavailable"
        assert response.headers["X-Speech-Reason"] == "no_speech"
        # The provider answered; the channel is healthy even though no speech
        # was detected.  The UI must not label it as a cloud outage.
        assert runtime.services.speech_input.state == "ready"


def test_speech_provider_timeout_and_failure_are_safe(tmp_path):
    class FailingSpeech:
        async def transcribe(self, audio, media_type):
            raise ToolFailure("provider error with private information")

        async def synthesize(self, text):
            await asyncio.sleep(1)

    with TestClient(create_app(create_runtime(replace(configured(tmp_path), timeout_s=0.01)),
                               speech=FailingSpeech())) as client:
        failed = client.post(TRANSCRIBE, files={"audio": ("memo.wav", b"fixture", "audio/wav")})
        assert failed.status_code == 503 and failed.json()["reason"] == "service_unavailable"
        assert "private information" not in failed.text
        timeout = client.post(SYNTHESIZE, json={"text": "故障测试"})
        assert timeout.status_code == 504 and timeout.json()["reason"] == "service_timeout"
