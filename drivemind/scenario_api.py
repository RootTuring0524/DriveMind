"""Loopback development adapter. No provider settings or caller-selected write grants."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, Query, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .contracts import TurnRequest
from .contracts_v4 import (
    Actor, JourneyEdit, Notification, NotificationRead, PlannerStatus,
    CockpitAccess, CockpitSnapshot, ScenarioAccess, ScenarioEvent, ScenarioRule, ScenarioSnapshot,
    SnapshotUpdate, TaskCommand, TurnCancelReceipt, TurnCancelRequest, TurnDecision, TurnDecisionReceipt,
)
from .core.preferences import PreferenceCommand, Preferences
from .core.rule_changes import RuleChange
from .core.profile_store import ProfileCapability, ProfileCreate, ProfileHistory, ProfileRestore
from .core.scenarios import ScenarioError, ScenarioHub
from .services.model import DeepSeekPlanner, MockPlanner, ModelGateway

Token = Annotated[str, Header(alias="X-Scenario-Token", max_length=64)]


def mount_scenarios(app: FastAPI, hub: ScenarioHub):
    router = APIRouter(prefix="/api/v4", tags=["Cockpit"])

    @app.exception_handler(ScenarioError)
    async def scenario_error(request: Request, exc: ScenarioError):
        return JSONResponse({"detail": exc.code}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid_api_request(request: Request, exc: RequestValidationError):
        if request.url.path.rstrip("/") == "/api/v4/profiles/restore":
            return JSONResponse({"detail": "invalid_recovery_request"}, status_code=422)
        return await request_validation_exception_handler(request, exc)

    @router.post("/cockpit/sessions")
    async def start_cockpit() -> CockpitAccess:
        return hub.open_cockpit()

    @router.delete("/cockpit/sessions/{session_id}", status_code=204)
    async def close_cockpit(session_id: UUID, token: Token) -> Response:
        await hub.close_session(session_id, token)
        return Response(status_code=204)

    @router.get("/cockpit/sessions/{session_id}/updates")
    async def cockpit_updates(session_id: UUID, token: Token,
                              after: Annotated[int | None, Query(ge=0, le=9007199254740991)] = None) -> SnapshotUpdate:
        return await hub.updates(session_id, token, after)

    @router.post("/profiles/enroll")
    async def enroll_profile(command: ProfileCreate, token: Token) -> ProfileCapability:
        return await hub.enroll(command.session_id, command.speaker, token)

    @router.post("/profiles/restore")
    async def restore_profile(command: ProfileRestore) -> CockpitAccess:
        return hub.restore(command.recovery_key.get_secret_value())

    @router.delete("/profiles/{session_id}", status_code=204)
    async def revoke_profile(session_id: UUID, token: Token) -> Response:
        await hub.revoke_profile(session_id, token)
        return Response(status_code=204)

    @router.get("/cockpit/sessions/{session_id}/planner")
    async def planner_status(session_id: UUID, token: Token) -> PlannerStatus:
        hub.authorize(session_id, token)
        planner = hub.runtime.planner
        if isinstance(planner, ModelGateway):
            profile = planner.profile
            return PlannerStatus(provider=profile.provider, model=profile.model_id, protocol=profile.protocol,
                                 configured=bool(planner.redactions()), json_object=profile.json_object,
                                 thinking=profile.thinking)
        if isinstance(planner, DeepSeekPlanner):
            return PlannerStatus(provider=planner.provider, model=planner.model, protocol="deepseek", json_object=True,
                                 thinking=planner.settings.deepseek_thinking,
                                 configured=bool(planner.model and planner.settings.deepseek_key.get_secret_value()))
        local = isinstance(planner, MockPlanner)
        return PlannerStatus(provider="mock" if local else "custom", model=planner.model,
                             protocol="local" if local else "custom", configured=True, json_object=None, thinking=None)

    @router.get("/profiles/{session_id}/history")
    async def profile_history(session_id: UUID, token: Token) -> ProfileHistory:
        return hub.history(session_id, token)

    @router.post("/turns/cancel")
    async def cancel_turn(command: TurnCancelRequest, token: Token) -> TurnCancelReceipt:
        hub.authorize(command.session_id, token)
        return await hub.runtime.cancel_turn(command.session_id, command.request_id)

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

    @router.post("/journeys/change")
    async def change_journey(command: JourneyEdit, token: Token) -> CockpitSnapshot:
        return await hub.change_journey(command, token)

    @router.post("/notifications/read")
    async def read_notification(command: NotificationRead, token: Token) -> Notification:
        return await hub.mark_read(command.session_id, token, command.notification_id, command.operation)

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
