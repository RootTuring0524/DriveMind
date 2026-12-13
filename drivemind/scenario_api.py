"""Loopback development adapter. No provider settings or caller-selected write grants."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Query, Request
from fastapi.responses import JSONResponse

from .contracts import TurnRequest
from .contracts_v4 import (
    Actor,
    CockpitAccess, ScenarioAccess, ScenarioEvent, ScenarioRule, ScenarioSnapshot,
    SnapshotUpdate, TaskCommand, TurnDecision, TurnDecisionReceipt,
)
from .core.preferences import PreferenceCommand, Preferences
from .core.rule_changes import RuleChange
from .core.scenarios import ScenarioError, ScenarioHub

Token = Annotated[str, Header(alias="X-Scenario-Token", max_length=64)]


def mount_scenarios(app: FastAPI, hub: ScenarioHub):
    router = APIRouter(prefix="/api/v4", tags=["Cockpit"])

    @app.exception_handler(ScenarioError)
    async def scenario_error(request: Request, exc: ScenarioError):
        return JSONResponse({"detail": exc.code}, status_code=exc.status)

    @router.post("/cockpit/sessions")
    async def start_cockpit() -> CockpitAccess:
        return hub.open_cockpit()

    @router.get("/cockpit/sessions/{session_id}/updates")
    async def cockpit_updates(session_id: UUID, token: Token,
                              after: Annotated[int | None, Query(ge=0, le=9007199254740991)] = None) -> SnapshotUpdate:
        return await hub.updates(session_id, token, after)

    @router.post("/confirmations/decision")
    async def decide_turn(command: TurnDecision,
                          token: Annotated[str | None, Header(alias="X-Scenario-Token", max_length=64)] = None
                          ) -> TurnDecisionReceipt:
        if token is not None or command.session_id in hub.books:
            hub.authorize(command.session_id, token or "")
        return await hub.runtime.decide(command)

    @router.post("/sessions")
    async def start_session() -> ScenarioAccess:
        return hub.open()

    @router.get("/sessions/{session_id}")
    async def snapshot(session_id: UUID, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(session_id, token)

    @router.post("/rules")
    async def register_rule(rule: ScenarioRule, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(rule.session_id, token, rule)

    @router.get("/preferences")
    async def preferences(session_id: UUID, speaker: Actor, token: Token) -> Preferences:
        return await hub.preferences(session_id, token, speaker)

    @router.post("/preferences")
    async def save_preferences(command: PreferenceCommand, token: Token) -> Preferences:
        return await hub.preferences(command.session_id, token, command.speaker, command)

    @router.post("/rules/preview")
    async def preview(request: TurnRequest, token: Token) -> ScenarioRule:
        return hub.preview(request.session_id, token, request.query, request.speaker)

    @router.post("/rules/change")
    async def change_rule(command: RuleChange, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(command.session_id, token, command)

    @router.post("/events")
    async def ingest_event(event: ScenarioEvent, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(event.session_id, token, event)

    @router.post("/commands")
    async def control_task(command: TaskCommand, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(command.session_id, token, command)

    app.include_router(router)
