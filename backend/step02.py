"""Authenticated single-vehicle Step 2 host and configuration checker."""
import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import shutil
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import uvicorn
from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, ConfigDict
from starlette.staticfiles import StaticFiles

from backend.api.v2_ports import AccessScope, PortError, required
from backend.assembly_v2 import assembly_ports
from backend.bootstrap_v2 import RuntimeConfigV2
from backend.main import create_app
from backend.providers.config import ModelConfig
from backend.services.maps import AMAP_HOST, AMAP_PROVIDER, TravelServices
from backend.services.maps.js_proxy import AMapJSProxy, valid_amap_key
from backend.services.network import AMapTransport
from backend.speech.asr import SpeechAdapter
from backend.speech.config import speech_providers
from backend.upstream import upstream_client, upstream_proxy
from backend.step02_auth import CockpitIdentity, LOGIN_AGE, TOKEN_COOKIE, denied
from contracts.v2.context import ActorRole
from contracts.v2.core import ErrorCode, RunMode, ServiceGrant
from contracts.v2.tools import Permission

DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
CACHE_HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


@dataclass(frozen=True, slots=True)
class HostSettings:
    runtime: RuntimeConfigV2
    origin: str
    operator: str = field(repr=False)
    observer: str = field(repr=False)
    amap_web_key: str = field(repr=False)
    amap_js_key: str
    amap_security_code: str = field(repr=False)
    playback: str

    def __post_init__(self):
        origin = urlsplit(self.origin)
        _ = origin.port  # Validate the configured port eagerly.
        if (not origin.hostname or origin.username is not None or origin.password is not None
                or origin.path or origin.query or origin.fragment or self.origin != f"{origin.scheme}://{origin.netloc}"
                or (origin.scheme != "https" and (origin.scheme != "http" or origin.hostname not in LOCAL_HOSTS))):
            raise ValueError("DRIVEMIND_PUBLIC_ORIGIN")
        if any(re.fullmatch(r"[A-Za-z0-9_-]{32,256}", value) is None
               for value in (self.operator, *([self.observer] if self.observer else []))) or self.operator == self.observer:
            raise ValueError("DRIVEMIND_OPERATOR_TOKEN / DRIVEMIND_OBSERVER_TOKEN")
        if self.runtime.profile.mode == RunMode.LIVE:
            keys = (self.amap_web_key, self.amap_js_key, self.amap_security_code)
            if not all(map(valid_amap_key, keys)) or len(set(keys)) != 3:
                raise ValueError("AMAP_WEB_SERVICE_KEY / AMAP_JS_API_KEY / AMAP_JS_SECURITY_CODE")
        if self.playback not in {"local", "dashscope", "disabled"}:
            raise ValueError("SPEECH_TTS_PROVIDER")

    @classmethod
    def from_environment(cls):
        runtime = RuntimeConfigV2.from_environment()
        return cls(
            runtime, os.getenv("DRIVEMIND_PUBLIC_ORIGIN", "http://127.0.0.1:8765"),
            os.getenv("DRIVEMIND_OPERATOR_TOKEN", ""), os.getenv("DRIVEMIND_OBSERVER_TOKEN", ""),
            os.getenv("AMAP_WEB_SERVICE_KEY", ""), os.getenv("AMAP_JS_API_KEY", ""),
            os.getenv("AMAP_JS_SECURITY_CODE", ""), os.getenv("SPEECH_TTS_PROVIDER", "local"),
        )

    def allows_origin(self, origin: str | None, host: str) -> bool:
        return host.lower() == urlsplit(self.origin).netloc.lower() and origin in {None, self.origin}


class SandboxSession(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: UUID


def configured_speech(settings: HostSettings, client: httpx.AsyncClient) -> SpeechAdapter:
    asr, tts = speech_providers(client)
    if settings.runtime.profile.mode != RunMode.LIVE and (asr is not None or tts is not None):
        raise ValueError("Cloud speech is available only in live mode.")
    if asr is not None:
        helpers = [os.getenv("SPEECH_FFPROBE", "ffprobe")]
        if os.getenv("SPEECH_ASR_PROVIDER") == "dashscope":
            helpers.append(os.getenv("SPEECH_FFMPEG", "ffmpeg"))
        if any(shutil.which(command) is None for command in helpers):
            raise ValueError("SPEECH_FFPROBE / SPEECH_FFMPEG")
    return SpeechAdapter(asr, tts)


async def credential(request: Request) -> str:
    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) + len(body) > 1024:
            raise denied()
        body.extend(chunk)
    try:
        payload = json.loads(body)
        if isinstance(payload, dict) and set(payload) == {"token"} and isinstance(payload["token"], str):
            return payload["token"]
    except (ValueError, RecursionError):
        pass
    raise denied()


def create_host(settings: HostSettings | None = None, *, testing: bool = False, dist: Path = DIST):
    settings = settings if settings is not None else HostSettings.from_environment()
    if not (dist / "index.html").is_file() or not (dist / "assets").is_dir():
        raise ValueError("Build the cockpit with npm --prefix frontend run build.")
    index = (dist / "index.html").read_text(encoding="utf-8").replace(
        "</head>", '<meta name="drivemind-host" content="formal"></head>', 1,
    )
    mode = settings.runtime.profile.mode
    identity = CockpitIdentity(settings.operator, settings.observer, mode)

    @asynccontextmanager
    async def port_factory(legacy, profile):
        async with AsyncExitStack() as stack:
            client = await stack.enter_async_context(upstream_client())
            speech = configured_speech(settings, client)
            stack.push_async_callback(speech.close)
            travel = grant = proxy = None
            if mode == RunMode.LIVE:
                # Reserve one bounded attempt for public DNS and the proxy's TLS handshake.
                amap_options = {"timeout_seconds": 9.0, "retry_read_once": False} if upstream_proxy() else {}
                amap = await stack.enter_async_context(AMapTransport(**amap_options))
                travel = TravelServices(transport=amap, api_key=settings.amap_web_key)
                grant = ServiceGrant(provider=AMAP_PROVIDER, https_hosts=(AMAP_HOST,))
                proxy = AMapJSProxy(settings.amap_js_key, settings.amap_security_code, settings.origin)
                stack.push_async_callback(proxy.aclose)
            factory = assembly_ports(settings.runtime, speech=speech.ingress(trusted_playback=True),
                                     authorize=identity.authorize, travel=travel, amap_grant=grant,
                                     isolated_evaluation=True)
            app.state.speech = speech
            app.state.amap_proxy = proxy
            async with factory(legacy, profile) as ports:
                yield ports

    def legacy_access(connection):
        login = identity.current(connection)
        return mode != RunMode.LIVE and login is not None and login.principal.role == ActorRole.DRIVER

    app = create_app(ModelConfig(), v2=settings.runtime, v2_ports=port_factory, testing=testing,
                     origin_check=settings.allows_origin, legacy_access=legacy_access)

    async def revoke(sessions):
        for session in sessions:
            await app.state.speech.revoke_session(session)
            await app.state.v2.evaluation.release_session(session)
            if app.state.v2.ports.music is not None:
                await app.state.v2.ports.music.close_session(session)

    @app.get("/api/v2/host", include_in_schema=False)
    async def host_details(request: Request):
        login = identity.current(request)
        return JSONResponse({
            "mode": mode, "authenticated": login is not None,
            "playback": {"dashscope": "cloud", "local": "local", "disabled": "disabled"}[settings.playback],
            "music": login is not None and Permission.MUSIC_CONTROL in login.principal.permissions,
            "mapKey": settings.amap_js_key if mode == RunMode.LIVE and login is not None else "",
        }, headers=CACHE_HEADERS)

    @app.post("/api/v2/host/login", include_in_schema=False)
    async def login(request: Request):
        if not request.headers.get("content-type", "").lower().startswith("application/json"):
            raise denied()
        token = await credential(request)
        await revoke(identity.expire())
        opaque = identity.begin(token)
        await revoke(identity.logout(request))
        response = Response(status_code=204, headers=CACHE_HEADERS)
        response.set_cookie(TOKEN_COOKIE, opaque, max_age=LOGIN_AGE, httponly=True, samesite="strict",
                            secure=urlsplit(settings.origin).scheme == "https")
        return response

    @app.post("/api/v2/host/logout", include_in_schema=False)
    async def logout(request: Request):
        await revoke(identity.logout(request))
        response = Response(status_code=204, headers=CACHE_HEADERS)
        response.delete_cookie(TOKEN_COOKIE, httponly=True, samesite="strict",
                               secure=urlsplit(settings.origin).scheme == "https")
        return response

    @app.post("/api/v2/host/session", include_in_schema=False)
    async def session(request: Request):
        await revoke(identity.expire())
        return JSONResponse({"session_id": str(identity.issue(request))}, headers=CACHE_HEADERS)

    @app.post("/api/v2/host/sandbox", include_in_schema=False)
    async def sandbox(body: SandboxSession, request: Request):
        grant = await identity.authorize(request, AccessScope("evaluation_reset", body.session_id))
        if grant is None or mode == RunMode.LIVE:
            raise denied()
        scope = await app.state.v2.evaluation.provision(body.session_id)
        return JSONResponse(scope.model_dump(mode="json"), headers=CACHE_HEADERS)

    @app.get("/_AMapService/{path:path}", include_in_schema=False)
    async def amap(path: str, request: Request):
        identity.require(request)
        if mode != RunMode.LIVE:
            raise denied()
        if len(request.scope["query_string"]) > 4096:
            raise PortError(400, ErrorCode.INVALID_ARGUMENTS, "高德代理参数过长。")
        proxy = required(app.state.amap_proxy)
        body, mime = await proxy.get("/" + path, request.query_params.multi_items())
        return Response(body, media_type=mime, headers=CACHE_HEADERS)

    @app.get("/", include_in_schema=False)
    async def home():
        return RedirectResponse("/v2")

    @app.get("/v2", include_in_schema=False)
    async def cockpit():
        return HTMLResponse(index, headers=CACHE_HEADERS)

    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="cockpit-assets")
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        settings = HostSettings.from_environment()
        upstream_proxy()
        app = create_host(settings)
        # These constructors validate configuration without sending upstream requests.
        async def check_speech():
            async with upstream_client() as client:
                configured_speech(settings, client)

        asyncio.run(check_speech())
    except ValueError:
        parser.exit(2, "Invalid Step 2 configuration. Check the documented origin, tokens, provider keys, codecs and build.\n")
    if args.check:
        print(json.dumps({"status": "configuration_valid", "mode": settings.runtime.profile.mode,
                          "domain": settings.runtime.profile.domain_profile, "model": settings.runtime.model.provider,
                          "playback": settings.playback, "external_requests": 0}))
        return
    uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False, access_log=False)


if __name__ == "__main__":
    main()
