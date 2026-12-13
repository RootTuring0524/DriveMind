"""Loopback development adapter. No provider settings or caller-selected write grants."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .contracts import TurnRequest
from .contracts_v4 import (
    Actor, JourneyCancelRequest, JourneyEdit, JourneyFailure, JourneyPlanOutcome, JourneyPlanRequest,
    JourneyReplanRequest, JourneyStopIntent,
    Notification, NotificationRead, PlannerStatus, SimulationDriveRequest,
    SimulationFaultRequest, SimulationOutcome,
    CockpitAccess, CockpitSnapshot, ScenarioAccess, ScenarioEvent, ScenarioRule, ScenarioSnapshot,
    SnapshotUpdate, TaskCommand, TurnCancelReceipt, TurnCancelRequest, TurnDecision, TurnDecisionReceipt,
)
from .core.preferences import PreferenceCommand, Preferences
from .core.rule_changes import RuleChange
from .core.profile_store import ProfileCapability, ProfileCreate, ProfileHistory, ProfileRestore
from .core.scenarios import ScenarioError, ScenarioHub
from .services.amap import Amap
from .services.common import stable_id
from .services.journey_adapter import (
    JourneyIntent, ResolvedPlace, StopIntent, parse_user_intent, plan_edit, plan_intent,
    resolver_for, route_source_for,
)
from .services.model import DeepSeekPlanner, MockPlanner, ModelGateway

Token = Annotated[str, Header(alias="X-Scenario-Token", max_length=64)]


def _journey_sources(hub: ScenarioHub):
    settings = hub.runtime.settings
    amap = Amap(settings)
    live = settings.mode.value == "live"
    return resolver_for(amap, live=live), route_source_for(amap, live=live)


_JOURNEY_CONFLICT_CODES = {
    "conflict", "stale", "cancelled", "failed", "journey_edit_conflict",
    "stale_state", "journey_cancelled",
}


def _journey_failure(result, *, status: str | None = None):
    """Return a non-success journey response without publishing a replacement.

    Success responses remain the existing CockpitSnapshot; only failure paths
    use HTTP 409/422 with an explicit machine-readable detail object.
    """
    journey_status = status or result.status
    if journey_status == "planned":
        journey_status = "failed"
    if journey_status not in {"failed", "conflict", "stale", "cancelled",
                              "needs_clarification", "unknown", "infeasible"}:
        journey_status = "failed"
    plan = getattr(result, "plan", None)
    http_status = 409 if journey_status in _JOURNEY_CONFLICT_CODES else 422
    detail = JourneyFailure(
        status=journey_status, explanation=str(getattr(result, "explanation", "") or "行程未更新。"),
        plan_id=getattr(plan, "plan_id", None), journey=plan,
        candidates=tuple(getattr(result, "candidates", ()) or ()),
    ).model_dump(mode="json")
    raise HTTPException(status_code=http_status, detail=detail)


def _journey_scenario_failure(exc: ScenarioError):
    status = {
        "journey_edit_conflict": "conflict", "journey_cancelled": "cancelled",
        "stale_state": "stale", "journey_stale": "stale",
    }.get(exc.code, "conflict")
    detail = JourneyFailure(status=status, explanation=exc.code).model_dump(mode="json")
    raise HTTPException(status_code=409, detail=detail) from exc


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
        receipt = await hub.runtime.decide(command)
        if receipt.operations:
            hub.refresh_simulated_after_turn(command.session_id)
        return receipt

    @router.post("/sessions")
    async def start_session() -> ScenarioAccess:
        return hub.open()

    @router.get("/sessions/{session_id}")
    async def snapshot(session_id: UUID, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(session_id, token)

    @router.post("/rules")
    async def register_rule(rule: ScenarioRule, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(rule.session_id, token, rule)

    @router.post("/journeys/plan")
    async def plan_user_journey(command: JourneyPlanRequest, token: Token) -> JourneyPlanOutcome:
        hub.authorize(command.session_id, token)
        destination_query = command.destination_query
        if destination_query is None and command.destination is None and command.query:
            parsed = parse_user_intent(command.query, session_id=command.session_id,
                                       depart_at=command.depart_at, arrive_by=command.arrive_by,
                                       city=command.city, reserve_pct=command.reserve_pct)
            if parsed is None:
                raise ScenarioError("journey_intent_required", 422)
            destination_query = parsed.destination_query
        destination = (ResolvedPlace(place_id="client-destination", label="目的地",
                                     location=command.destination, source="manual")
                       if command.destination is not None else None)
        origin = (ResolvedPlace(place_id="client-origin", label="出发地",
                                location=command.origin, source="manual")
                  if command.origin is not None else None)
        stops: list[StopIntent] = []
        for index, stop in enumerate(command.stops):
            instance_id = stop.stop_id or stable_id(
                "stop-instance", index + 1, stop.place_id or stop.query or "location")
            if stop.location is not None:
                place = ResolvedPlace(
                    place_id=stop.place_id or f"client-stop-{index + 1}",
                    label=stop.place_id or f"停靠点{index + 1}",
                    location=stop.location, source="manual")
                stops.append(StopIntent(place=place, stop_id=instance_id,
                                        dwell_s=stop.dwell_s, required=stop.required,
                                        arrive_by=stop.arrive_by, depart_by=stop.depart_by))
            elif stop.place_id is not None:
                raise ScenarioError("journey_stop_location_required", 422)
            else:
                stops.append(StopIntent(query=stop.query, stop_id=instance_id,
                                        dwell_s=stop.dwell_s, required=stop.required,
                                        arrive_by=stop.arrive_by, depart_by=stop.depart_by))
        intent = JourneyIntent(
            session_id=command.session_id, origin_query=command.origin_query,
            destination_query=destination_query, city=command.city, origin=origin,
            destination=destination, depart_at=command.depart_at,
            arrive_by=command.arrive_by, stops=tuple(stops),
            reserve_pct=command.reserve_pct, fixed_order=command.fixed_order)
        resolver, route_source = _journey_sources(hub)
        result = await plan_intent(hub, intent, resolver=resolver, route_source=route_source)
        return JourneyPlanOutcome(
            status=result.status, explanation=result.explanation, journey=result.plan,
            candidates=result.candidates, unknowns=result.unknowns)

    @router.post("/journeys/change")
    async def change_journey(command: JourneyEdit, token: Token) -> CockpitSnapshot:
        try:
            snapshot = await hub.change_journey(command, token)
        except ScenarioError as exc:
            if exc.code in {"journey_edit_conflict", "journey_cancelled", "stale_state"}:
                _journey_scenario_failure(exc)
            raise
        resolver, route_source = _journey_sources(hub)
        result = await plan_edit(hub, command, resolver=resolver, route_source=route_source)
        if result.status == "planned":
            update = await hub.updates(command.session_id, token, None)
            return update.snapshot or snapshot
        _journey_failure(result)

    @router.post("/journeys/cancel")
    async def cancel_journey(command: JourneyCancelRequest, token: Token) -> CockpitSnapshot:
        return await hub.cancel_journey(command, token)

    @router.post("/journeys/replan")
    async def replan_journey(command: JourneyReplanRequest, token: Token) -> CockpitSnapshot:
        hub.authorize(command.session_id, token)
        session = hub.runtime.sessions.get(command.session_id)
        if session is None or session.journey is None or session.journey.plan_id != command.plan_id:
            _journey_scenario_failure(ScenarioError("journey_stale"))
        edit = JourneyEdit(
            session_id=command.session_id, plan_id=command.plan_id,
            request_id=command.request_id, expected_cursor=command.expected_cursor,
            arrive_by=session.journey.arrive_by)
        resolver, route_source = _journey_sources(hub)
        result = await plan_edit(hub, edit, resolver=resolver, route_source=route_source)
        if result.status != "planned":
            _journey_failure(result)
        update = await hub.updates(command.session_id, token, None)
        return update.snapshot or hub._cockpit(command.session_id, session, hub.books[command.session_id])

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

    @router.post("/simulation/drive")
    async def simulation_drive(command: SimulationDriveRequest, token: Token) -> SimulationOutcome:
        return await hub.simulate_drive(command, token)

    @router.post("/simulation/fault")
    async def simulation_fault(command: SimulationFaultRequest, token: Token) -> SimulationOutcome:
        return await hub.simulate_fault(command, token)

    @router.post("/commands")
    async def control_task(command: TaskCommand, token: Token) -> ScenarioSnapshot:
        return await hub.dispatch(command.session_id, token, command)

    app.include_router(router)
