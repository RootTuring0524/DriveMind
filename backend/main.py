from contextlib import AsyncExitStack, asynccontextmanager
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from anyio import CancelScope, create_task_group
from fastapi import Depends, FastAPI, Request, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.websockets import WebSocketDisconnect

from backend.bootstrap import Services, initialize
from backend.dependencies import local_simulator_permissions, services
from backend.providers.config import ModelConfig
from contracts.enums import Permission
from contracts.errors import ErrorDetail
from contracts.schemas import AgentRequest, AgentResponse, ToolSpec, TraceEvent, VehicleState
from contracts.version import VERSION

ServiceDependency = Annotated[Services, Depends(services)]
Permissions = Annotated[frozenset[Permission], Depends(local_simulator_permissions)]


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(ErrorDetail(code=code, message=message).model_dump(), status_code=status)


def allowed_origin(origin: str | None, host: str) -> bool:
    try:
        if urlsplit(f"//{host}").hostname not in {"127.0.0.1", "localhost"}:
            return False
        if origin is None:
            return True
        parsed = urlsplit(origin)
        return parsed.scheme in {"http", "https"} and parsed.netloc.lower() == host.lower()
    except ValueError:
        return False


def create_app(config: ModelConfig | None = None, *, testing: bool = False) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        model_config = config if config is not None else ModelConfig.from_environment()
        async with httpx.AsyncClient(follow_redirects=False) as client:
            app.state.services = initialize(model_config, client, testing=testing)
            yield

    app = FastAPI(title="DriveMind", version=VERSION, lifespan=lifespan)

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        if not allowed_origin(request.headers.get("origin"), request.headers.get("host", "")):
            return error_response(403, "origin_denied", "使用与服务同源的页面。")
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _exc: RequestValidationError):
        return error_response(422, "invalid_request", "请求字段不符合公共契约。")

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        return error_response(exc.status_code, f"http_{exc.status_code}", "无法完成 HTTP 请求。")

    @app.get("/api/v1/health")
    async def health(deps: ServiceDependency) -> dict[str, str]:
        return {"status": "ok", "model_mode": deps.gateway.mode, "version": VERSION}

    @app.get("/api/v1/vehicle/state")
    async def vehicle_state(deps: ServiceDependency) -> VehicleState:
        return await deps.simulator.read()

    @app.get("/api/v1/tools")
    async def tools(deps: ServiceDependency) -> list[ToolSpec]:
        return deps.registry.list()

    @app.post("/api/v1/chat", responses={422: {"model": ErrorDetail}, 403: {"model": ErrorDetail}})
    async def chat(body: AgentRequest, deps: ServiceDependency, permissions: Permissions) -> AgentResponse:
        return await deps.runtime.handle(body, permissions)

    @app.get("/api/v1/traces", responses={422: {"model": ErrorDetail}})
    async def traces(session_id: UUID, deps: ServiceDependency) -> list[TraceEvent]:
        return deps.traces.for_session(session_id)

    @app.websocket("/ws/events")
    async def vehicle_events(socket: WebSocket) -> None:
        if not allowed_origin(socket.headers.get("origin"), socket.headers.get("host", "")):
            await socket.close(code=1008)
            return
        simulator = socket.app.state.services.simulator
        await socket.accept()
        subscription = AsyncExitStack()
        try:
            events = await subscription.enter_async_context(simulator.subscribe())
            message = None
            async with create_task_group() as connection:
                async def send_snapshots() -> None:
                    try:
                        while True:
                            event = await events.get()
                            await socket.send_json(event.model_dump(mode="json"))
                    except (WebSocketDisconnect, OSError):
                        connection.cancel_scope.cancel()

                connection.start_soon(send_snapshots)
                try:
                    message = await socket.receive()
                except (WebSocketDisconnect, OSError):
                    pass
                finally:
                    connection.cancel_scope.cancel()
            if message is not None and message["type"] != "websocket.disconnect":
                await socket.close(code=1008)
        except (WebSocketDisconnect, OSError):
            return
        finally:
            # Unsubscription may wait for the simulator lock after the host cancels the connection.
            with CancelScope(shield=True):
                await subscription.aclose()

    return app


app = create_app()
