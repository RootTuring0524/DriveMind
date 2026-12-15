"""Same-origin product API and built Vue application."""

import asyncio
from contextlib import asynccontextmanager, suppress
import logging
from datetime import UTC, datetime
from urllib.parse import quote, urlsplit
from uuid import UUID

import httpx
from fastapi import FastAPI, File, Header, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Receive, Scope, Send

from .assembly import SpeechAdapter, create_runtime, create_speech_adapter
from .config import ROOT, Settings
from .contracts import MapConfig, Mode, SpeechRequest, SpeechTranscript, SpeechUnavailable, TurnRequest, TurnResult
from .core.registry import ToolFailure
from .core.runtime import Runtime
from .services.journey_adapter import parse_turn_journey
from .scenario_api import mount_scenarios

NO_STORE = {"Cache-Control": "no-store"}
MAP_PROXY = "/_AMapService"
MAP_HEADERS = {**NO_STORE, "Cross-Origin-Resource-Policy": "same-origin"}
MAP_HOSTS = {"127.0.0.1", "localhost", "::1"}
MAP_ROUTES = {
    "/v4/map/styles": "https://webapi.amap.com/v4/map/styles",
    "/v3/vectormap": "https://fmap01.amap.com/v3/vectormap",
}
MAP_UPSTREAMS = frozenset(httpx.URL(url) for url in MAP_ROUTES.values())
AUDIO_TYPES = {"audio/webm", "audio/ogg", "audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp4"}
AUDIO_LIMIT = 5 * 1024 * 1024
TRANSCRIBE = "/api/v3/speech/transcribe"
SYNTHESIZE = "/api/v3/speech/synthesize"
SPEECH_FAILURES = {code: {"model": SpeechUnavailable} for code in (403, 413, 415, 503, 504)}


def same_origin(headers, scheme: str) -> bool:
    origin = headers.get("origin")
    expected = f"{scheme}://{headers.get('host', '')}"
    return headers.get("sec-fetch-site") in {None, "none", "same-origin"} and (origin is None or origin == expected)


def map_origin_allowed(request: Request, *, require_origin: bool) -> bool:
    if request.url.hostname not in MAP_HOSTS or not same_origin(request.headers, request.url.scheme):
        return False
    referer = request.headers.get("referer")
    if referer is not None:
        try:
            parsed = urlsplit(referer)
        except ValueError:
            return False
        if (parsed.scheme, parsed.netloc) != (request.url.scheme, request.headers.get("host")):
            return False
    return (not require_origin or referer is not None or "origin" in request.headers
            or request.headers.get("sec-fetch-site") == "same-origin")


class MapLogFilter(logging.Filter):
    """HTTPX logs request URLs at INFO. Strip the map credentials before formatting."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 2 and isinstance(args[1], httpx.URL):
            url = args[1].copy_with(query=None)
            if url in MAP_UPSTREAMS:
                record.args = (args[0], url, *args[2:])
        return True


logging.getLogger("httpx").addFilter(MapLogFilter())


def speech_failure(reason, status_code: int, *, speech_reason: str | None = None) -> JSONResponse:
    headers = dict(NO_STORE)
    if speech_reason:
        # Non-contractual diagnostic header: keeps the frozen SpeechUnavailable
        # reason enum intact while letting the cockpit say "no speech" instead
        # of a misleading "service unavailable".
        headers["X-Speech-Reason"] = speech_reason
    return JSONResponse(SpeechUnavailable(reason=reason).model_dump(mode="json"),
                        status_code=status_code, headers=headers)


class SpeechRequests:
    """Enforce origin and byte limits before multipart or JSON parsing."""

    limits = {TRANSCRIBE: AUDIO_LIMIT + 16 * 1024, SYNTHESIZE: 8 * 1024}

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        limit = self.limits.get(scope.get("path"))
        if scope["type"] != "http" or limit is None or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        if not same_origin(request.headers, request.url.scheme):
            await speech_failure("cross_origin", 403)(scope, receive, send)
            return
        length = request.headers.get("content-length", "")
        if length.isdecimal() and int(length) > limit:
            await speech_failure("request_too_large", 413)(scope, receive, send)
            return

        size = 0

        async def bounded_receive():
            nonlocal size
            event = await receive()
            size += len(event.get("body", b""))
            if size > limit:
                raise HTTPException(413)
            return event

        await self.app(scope, bounded_receive, send)


def create_app(runtime: Runtime | None = None, *, speech: SpeechAdapter | None = None) -> FastAPI:
    runtime = runtime if runtime is not None else create_runtime(Settings.from_env())
    settings = runtime.settings
    speech = speech if speech is not None else create_speech_adapter(settings)
    if settings.mode == Mode.LIVE and speech is not None:
        runtime.speech_state("speech_input", "unverified")
        runtime.speech_state("speech_output", "unverified")
    @asynccontextmanager
    async def lifespan(_app):
        clock = asyncio.create_task(runtime.scenarios.run_clock())
        try:
            yield
        finally:
            clock.cancel()
            with suppress(asyncio.CancelledError):
                await clock

    app = FastAPI(title="DriveMind Cockpit", version="4.0.0", lifespan=lifespan)
    app.add_middleware(SpeechRequests)
    mount_scenarios(app, runtime.scenarios)

    @app.middleware("http")
    async def local_control(request: Request, call_next):
        path = request.url.path
        scenario = path.startswith("/api/v4/")
        if not scenario and path.rstrip("/") != "/api/v3/turn":
            return await call_next(request)
        if not same_origin(request.headers, request.url.scheme) or (
            (scenario or "origin" in request.headers) and request.url.hostname not in MAP_HOSTS
        ):
            return JSONResponse({"detail": "cross_origin"}, status_code=403)
        if path.rstrip("/") in {"/api/v4/events", "/api/v4/sessions"} and settings.mode != Mode.DEV:
            return JSONResponse({"detail": "simulation_disabled"}, status_code=403)
        if scenario and request.method == "POST":
            length = request.headers.get("content-length", "")
            if not length.isdecimal() or len(length) > 5 or int(length) > 16384 or "transfer-encoding" in request.headers:
                return JSONResponse({"detail": "request_too_large"}, status_code=413)
        response = await call_next(request)
        response.headers.update(NO_STORE)
        return response

    @app.exception_handler(413)
    async def audio_limit_exceeded(request: Request, error: HTTPException):
        return speech_failure("request_too_large", 413)

    @app.get("/api/v3/health")
    async def health(request: Request, response: Response):
        response.headers.update(NO_STORE)
        payload = {"status": "ok", "mode": settings.mode, "catalog": settings.catalog,
                   "domains": sorted(runtime.registry.domains),
                   "built_in_tools": runtime.registry.names()}
        # Expose configuration presence only to the same-origin loopback page.
        if map_origin_allowed(request, require_origin=False):
            payload["configured"] = {
                "model": bool(settings.deepseek_model and settings.deepseek_key.get_secret_value()),
                "map": map_available,
                "location": settings.mode == Mode.LIVE and bool(web_key),
                "speech": settings.mode == Mode.LIVE and speech is not None,
            }
        return payload

    @app.post("/api/v3/turn", response_model=TurnResult)
    async def turn(request: TurnRequest, x_request_id: UUID | None = Header(default=None),
                   x_scenario_token: str | None = Header(default=None)):
        if x_scenario_token is not None or request.session_id in runtime.scenarios.books:
            runtime.scenarios.authorize(request.session_id, x_scenario_token or "")
        if request.session_id is not None and request.session_id in runtime.scenarios.books:
            journey_intent = parse_turn_journey(
                request.query, session_id=request.session_id, now=datetime.now(UTC))
            if journey_intent is not None:
                result = await runtime.scenarios.journey_turn(
                    request, journey_intent, request_id=x_request_id)
                if result is not None:
                    return result
        result = await runtime.turn(request, request_id=x_request_id)
        if result.operations:
            runtime.scenarios.refresh_simulated_after_turn(result.session_id)
        # A normal parking search result is a real product fact source.  Publish
        # only provider/result evidence that actually carries availability.
        if result.view is not None:
            from .services.business_facts import parking_fact
            for card in result.view.cards.values():
                if card.data is None:
                    continue
                for item in card.data.items:
                    if getattr(item, "attributes", {}).get("domain") != "parking":
                        continue
                    try:
                        fact = parking_fact(runtime.scenarios, result.session_id, item)
                        if fact is not None:
                            await runtime.scenarios.publish_fact(fact)
                    except Exception:
                        logging.getLogger(__name__).debug("parking fact not publishable", exc_info=True)
        return result

    js_key = settings.amap_js_key.get_secret_value()
    security_code = settings.amap_js_security_code.get_secret_value()
    web_key = settings.amap_web_key.get_secret_value()
    private_values = tuple(value for value in (security_code, web_key) if value)
    private_bytes = {encoded.encode() for value in private_values for encoded in (value, quote(value, safe=""))}
    map_available = bool(settings.mode == Mode.LIVE and js_key and security_code and js_key not in private_values)

    @app.get("/api/v3/map/config", response_model=MapConfig)
    async def map_config(request: Request, response: Response):
        response.headers.update(MAP_HEADERS)
        if not map_available or not map_origin_allowed(request, require_origin=False):
            return MapConfig(status="unavailable")
        return MapConfig(status="available", js_key=js_key, security_service_url=MAP_PROXY)

    @app.get(MAP_PROXY + "/{path:path}", include_in_schema=False)
    async def map_proxy(path: str, request: Request):
        if not map_origin_allowed(request, require_origin=True):
            return Response(status_code=403, headers=MAP_HEADERS)
        upstream = MAP_ROUTES.get("/" + path)
        if upstream is None:
            return Response(status_code=404, headers=MAP_HEADERS)
        if not map_available:
            return Response(status_code=503, headers=MAP_HEADERS)
        params = [(key, val) for key, val in request.query_params.multi_items() if key.lower() not in {"jscode", "key"}]
        if any(secret in part for pair in params for part in pair for secret in private_values):
            return Response(status_code=400, headers=MAP_HEADERS)
        params.extend((("key", js_key), ("jscode", security_code)))
        try:
            async with asyncio.timeout(settings.timeout_s):
                async with httpx.AsyncClient(timeout=settings.timeout_s, follow_redirects=False) as client:
                    result = await client.get(upstream, params=params)
            result.raise_for_status()
        except (TimeoutError, httpx.TimeoutException):
            return Response(status_code=504, headers=MAP_HEADERS)
        except httpx.HTTPError:
            return Response(status_code=502, headers=MAP_HEADERS)
        content_type = result.headers.get("content-type", "application/octet-stream")
        mime = content_type.partition(";")[0].strip().lower()
        if mime in {"text/html", "application/xhtml+xml"} or any(
            secret in result.content or secret in content_type.encode() for secret in private_bytes
        ):
            return Response(status_code=502, headers=MAP_HEADERS)
        return Response(content=result.content, media_type=content_type, headers=MAP_HEADERS)

    @app.post(TRANSCRIBE, response_model=SpeechTranscript, responses=SPEECH_FAILURES)
    async def transcribe(request: Request, response: Response, audio: UploadFile = File()):
        if len((await request.form()).multi_items()) != 1:
            return speech_failure("unsupported_format", 415)
        if settings.mode != Mode.LIVE or speech is None:
            return speech_failure("not_configured", 503)
        media_type = (audio.content_type or "").partition(";")[0].strip().lower()
        if media_type not in AUDIO_TYPES:
            return speech_failure("unsupported_format", 415)
        content = await audio.read(AUDIO_LIMIT + 1)
        if len(content) > AUDIO_LIMIT:
            return speech_failure("request_too_large", 413)
        if not content:
            return speech_failure("unsupported_format", 415)
        try:
            async with asyncio.timeout(settings.timeout_s):
                transcript = (await speech.transcribe(content, media_type)).strip()
            if not transcript:
                # The provider answered but there was no usable speech; this
                # is not a service outage, so keep the channel verified and
                # let the UI tell the user to record a longer, clearer clip.
                runtime.speech_state("speech_input", "ready")
                return speech_failure("service_unavailable", 503, speech_reason="no_speech")
        except (TimeoutError, httpx.TimeoutException):
            runtime.speech_state("speech_input", "degraded", "service_timeout")
            return speech_failure("service_timeout", 504)
        except ValueError:
            # Empty transcript from the provider (silence / too short clip).
            runtime.speech_state("speech_input", "ready")
            return speech_failure("service_unavailable", 503, speech_reason="no_speech")
        except ToolFailure as exc:
            if str(exc) == "speech_unsupported_format":
                return speech_failure("unsupported_format", 415)
            runtime.speech_state("speech_input", "degraded", "service_unavailable")
            return speech_failure("service_unavailable", 503)
        except Exception:
            runtime.speech_state("speech_input", "degraded", "service_unavailable")
            return speech_failure("service_unavailable", 503)
        runtime.speech_state("speech_input", "ready")
        response.headers.update(NO_STORE)
        return SpeechTranscript(transcript=transcript)

    @app.post(SYNTHESIZE, response_class=Response, responses={
        200: {"content": {media: {"schema": {"type": "string", "format": "binary"}}
                         for media in sorted(AUDIO_TYPES)}},
        **SPEECH_FAILURES,
    })
    async def synthesize(request: SpeechRequest):
        if settings.mode != Mode.LIVE or speech is None:
            return speech_failure("not_configured", 503)
        try:
            async with asyncio.timeout(settings.timeout_s):
                audio, media_type = await speech.synthesize(request.text)
            if not isinstance(audio, bytes) or not audio or media_type not in AUDIO_TYPES:
                runtime.speech_state("speech_output", "degraded", "service_unavailable")
                return speech_failure("service_unavailable", 503)
        except (TimeoutError, httpx.TimeoutException):
            runtime.speech_state("speech_output", "degraded", "service_timeout")
            return speech_failure("service_timeout", 504)
        except Exception:
            runtime.speech_state("speech_output", "degraded", "service_unavailable")
            return speech_failure("service_unavailable", 503)
        runtime.speech_state("speech_output", "ready")
        return Response(content=audio, media_type=media_type, headers=NO_STORE)

    dist = ROOT / "frontend" / "dist"
    if (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True), name="cockpit")
    return app
