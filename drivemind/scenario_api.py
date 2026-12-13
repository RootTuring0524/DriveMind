"""Loopback development adapter. No provider settings or caller-selected write grants."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Request
from fastapi.responses import JSONResponse

from .contracts_v4 import (
    ScenarioAccess, ScenarioEvent, ScenarioRule, ScenarioSnapshot, TaskCommand,
)
from .core.scenarios import ScenarioError, ScenarioHub

Token = Annotated[str, Header(alias="X-Scenario-Token", max_length=64)]


def mount_scenarios(app: FastAPI, hub: ScenarioHub):
    router = APIRouter(prefix="/api/v4", tags=["F1 dev"])

    @app.exception_handler(ScenarioError)
    async def scenario_error(request: Request, exc: ScenarioError):
        return JSONResponse({"detail": exc.code}, status_code=exc.status)

    @router.post("/sessions")
    async def start_session() -> ScenarioAccess:
        return hub.open()

    @router.get("/sessions/{session_id}")
    async def snapshot(session_id: UUID, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(session_id, token)

    @router.post("/rules")
    async def register_rule(rule: ScenarioRule, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(rule.session_id, token, rule)

    @router.post("/events")
    async def ingest_event(event: ScenarioEvent, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(event.session_id, token, event)

    @router.post("/commands")
    async def control_task(command: TaskCommand, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(command.session_id, token, command)

    app.include_router(router)
