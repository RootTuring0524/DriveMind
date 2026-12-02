import json
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError

from backend.main import create_app
from backend.providers.config import ModelConfig
from contracts.schemas import VehicleState, WebSocketEvent
from contracts.v2.events import ClientEvent, ServerEvent
from contracts.v2.music import MusicControlRequest, MusicDispatch, MusicPlayerReceipt, MusicPlayerState, Song
from contracts.v2.places import LocationContext, PlaceResolution, Route, RouteArguments, RouteOptions
from contracts.v2.schemas import ChatRequest, ChatResponse, EvaluationQuery, EvaluationReset, EvaluationResult
from contracts.v2.tools import AuthorizedCall, ExecutionReport, ToolCall
from contracts.v2.usage import TurnUsage
from contracts.v2.vehicle import VehicleHistory, VehicleInitialState

ROOT = Path(__file__).resolve().parents[2]


def example(name):
    return json.loads((ROOT / "contracts/fixtures/v2" / f"{name}.json").read_text(encoding="utf-8"))


def test_device_location_and_manual_origin_use_distinct_user_context():
    travel = example("travel_review")
    query = example("evaluation")["query"]
    chat = {key: query[key] for key in ("request_id", "session_id", "query", "input_source")}
    request = ChatRequest.model_validate(dict(chat, location=travel["location"]))
    assert request.location.device.coordinates.crs == "WGS84"
    assert request.location.device.accuracy_m == 30
    assert request.location.manual_origin.kind == "address"
    fallback = LocationContext.model_validate(travel["location_denied_manual"])
    assert fallback.device.reason == "permission_denied" and fallback.manual_origin.kind == "poi"
    assert RouteArguments.model_validate(travel["from_current"]).origin.kind == "current_location"
    manual = RouteArguments.model_validate(travel["from_manual"])
    assert manual.origin.kind == "manual_origin" and manual.destination.entity_id == "place_dest"


@pytest.mark.parametrize("invalid", ["extra_coordinates", "model_gps", "manual_without_reference", "raw_destination"])
def test_model_cannot_supply_unverified_coordinates_or_location_context(invalid):
    travel = example("travel_review")
    arguments = travel["from_manual"]
    if invalid == "extra_coordinates":
        arguments["destination"] = travel["untrusted_coordinate"]
    elif invalid == "model_gps":
        arguments["origin"] = {"kind": "current_location", "device": travel["location"]["device"]}
    elif invalid == "manual_without_reference":
        arguments["origin"] = {"kind": "address"}
    else:
        arguments["destination"] = travel["location"]["device"]["coordinates"]
    with pytest.raises(ValidationError):
        RouteArguments.model_validate(arguments)


@pytest.mark.parametrize(("scenario", "size"), [("resolved", 1), ("ambiguous", 2), ("not_found", 0)])
def test_place_resolution_reports_candidates_without_fake_coordinates(scenario, size):
    response = PlaceResolution.model_validate(example("travel_review")[scenario])
    assert response.status == scenario and len(response.candidates) == size
    assert response.provenance.source == "fixture"
    if size:
        assert response.candidates[0].entity_id == "place_dest"
        assert response.candidates[0].location.crs == "GCJ-02"


@pytest.mark.parametrize("invalid", ["mismatch", "fake_live", "duplicate", "missing_coordinate"])
def test_unmatched_place_provenance_or_resolution_count_is_rejected(invalid):
    payload = example("travel_review")["ambiguous"]
    if invalid == "mismatch":
        payload["status"] = "resolved"
    elif invalid == "fake_live":
        payload["provenance"].update(source="live", fixture_id=None)
    elif invalid == "duplicate":
        payload["candidates"][1]["entity_id"] = payload["candidates"][0]["entity_id"]
    else:
        payload["candidates"][0].pop("location")
    with pytest.raises(ValidationError):
        PlaceResolution.model_validate(payload)


def test_unresolved_geocoding_skips_dependencies_and_retains_candidates_for_clarification():
    travel = example("travel_review")
    data = example("dialogue")["conditional_true"]
    geography, dependent = data["execution"]["plan"]["steps"][:2]
    geography["call"].update(name="resolve_place", arguments={"query": travel["from_current"]["destination"]})
    dependent["call"].update(name="plan_route", arguments=travel["from_manual"])
    dependent.pop("condition")
    data["execution"]["plan"]["steps"] = [geography, dependent]
    outcomes = data["execution"]["outcomes"]
    outcomes[0]["result"] = travel["ambiguous"]
    data["execution"]["outcomes"] = [
        outcomes[0], {"status": "dependency_failed", "attempted": False, "call_id": outcomes[1]["call_id"]},
    ]
    data.update(status="clarify", error={"code": "clarification_required", "message": "请从候选地点中选择。"})
    response = ChatResponse.model_validate(data)
    assert len(response.execution.outcomes[0].result.candidates) == 2
    assert not response.execution.outcomes[1].attempted
    data["execution"]["outcomes"][1] = dict(outcomes[1], result=travel["routes"])
    with pytest.raises(ValidationError, match="prerequisite"):
        ChatResponse.model_validate(data)


def test_route_geometry_and_alternatives_keep_provider_data():
    travel = example("travel_review")
    options = RouteOptions.model_validate(travel["routes"])
    route = options.routes[0]
    assert route.geometry[0] == route.origin and route.geometry[-1] == route.destination
    assert route.segments[0].to_index == 1 and route.distance_m == 7800 and route.duration_s == 900
    assert options.routes[1].duration_s == 940
    assert Route.model_validate(travel["unavailable_geometry"]).geometry is None
    with pytest.raises(ValidationError, match="gaps or overlaps"):
        Route.model_validate(travel["invalid_gap"])


@pytest.mark.parametrize("invalid", ["absent_geometry", "traffic_time", "changed_stops", "duplicate", "wrong_crs", "same_point_segment"])
def test_invalid_route_geometry_and_alternatives(invalid):
    options = example("travel_review")["routes"]
    route, alternative = options["routes"]
    if invalid == "absent_geometry":
        route["geometry"] = None
    elif invalid == "traffic_time":
        route["segments"][0]["traffic"] = "slow"
    elif invalid == "changed_stops":
        alternative["origin"] = alternative["destination"]
    elif invalid == "duplicate":
        alternative["entity_id"] = route["entity_id"]
    elif invalid == "wrong_crs":
        route["geometry"][0]["crs"] = "WGS84"
    else:
        route["segments"][0]["to_index"] = 0
    with pytest.raises(ValidationError):
        RouteOptions.model_validate(options)


def test_route_tool_result_respects_requested_alternative_limit():
    travel = example("travel_review")
    call_id = str(UUID(int=19))
    call = {"call_id": call_id, "name": "plan_route", "arguments": travel["from_manual"]}
    data = {
        "plan": {"steps": [{"call": call}]},
        "outcomes": [{"call_id": call_id, "status": "succeeded", "attempted": True, "result": travel["routes"]}],
    }
    assert len(ExecutionReport.model_validate(data).outcomes[0].result.routes) == 2
    call["arguments"]["max_routes"] = 1
    with pytest.raises(ValidationError, match="number of alternatives"):
        ExecutionReport.model_validate(data)


def test_vehicle_initial_reconnect_history_and_frozen_v1_shape():
    data = example("vehicle_review")
    assert not VehicleInitialState.model_validate(data["initial_state"]).dehumidification_on
    initial = TypeAdapter(ServerEvent).validate_python(data["initial"])
    subscription = TypeAdapter(ClientEvent).validate_python(data["subscribe"])
    reconnected = TypeAdapter(ServerEvent).validate_python(data["reconnect"])
    history = VehicleHistory.model_validate(data["history"])
    assert initial.state.version == 0 and initial.state.air_conditioning_on is False
    assert subscription.after.version == 1 and subscription.after.stream_id == reconnected.state.stream_id
    assert history.operations[-1].after == reconnected.state == history.state
    assert history.state.air_conditioning_on and history.state.dehumidification_on and not history.state.defog_on
    assert VehicleHistory.model_validate(data["first_page"]).next_after == subscription.after
    with pytest.raises(ValidationError, match="same stream"):
        VehicleHistory.model_validate(data["bad_cursor"])
    v1 = VehicleState().model_dump()
    assert set(v1).isdisjoint({"stream_id", "air_conditioning_on", "dehumidification_on", "defog_on"})
    assert WebSocketEvent(state=VehicleState()).type == "vehicle_state"
    with pytest.raises(ValidationError):
        VehicleState.model_validate(dict(v1, air_conditioning_on=True))


@pytest.mark.parametrize("invalid", ["missing_climate", "wrong_type", "time", "zero_update"])
def test_vehicle_events_cannot_publish_partial_uncommitted_or_future_state(invalid):
    data = example("vehicle_review")["reconnect"]
    if invalid == "missing_climate":
        data["state"].pop("air_conditioning_on")
    elif invalid == "wrong_type":
        data["state"]["defog_on"] = 0
    elif invalid == "time":
        data["timestamp"] = "2026-12-02T01:00:00Z"
    else:
        data.update(reason="update", state=example("vehicle_review")["initial"]["state"])
    with pytest.raises(ValidationError):
        TypeAdapter(ServerEvent).validate_python(data)


@pytest.mark.parametrize("invalid", ["gap", "different_stream", "conflicting_snapshot", "bad_pagination", "duplicate_operation"])
def test_vehicle_history_rejects_inconsistent_versions(invalid):
    history = example("vehicle_review")["history"]
    first, second = history["operations"]
    if invalid == "gap":
        first["after"]["version"] += 1
    elif invalid == "different_stream":
        second["after"]["stream_id"] = str(UUID(int=0))
    elif invalid == "conflicting_snapshot":
        history["state"]["defog_on"] = True
    elif invalid == "duplicate_operation":
        second["call_id"] = first["call_id"]
    else:
        history["next_after"] = history["after"]
    with pytest.raises(ValidationError):
        VehicleHistory.model_validate(history)


@pytest.mark.parametrize(("tool_id", "field"), [
    ("set_air_conditioning", "air_conditioning_on"),
    ("set_dehumidification", "dehumidification_on"),
    ("set_defog", "defog_on"),
])
def test_climate_write_result_must_reflect_its_own_switch(tool_id, field):
    result = example("typed_results")["vehicle"]
    result["state"][field] = True
    call_id = str(UUID(int=19))
    call = {"call_id": call_id, "name": tool_id, "arguments": {"enabled": True}}
    data = {
        "plan": {"steps": [{"call": call}]},
        "outcomes": [{"call_id": call_id, "status": "succeeded", "attempted": True, "result": result}],
    }
    assert ExecutionReport.model_validate(data).outcomes[0].result.state.version == 2
    result["state"][field] = False
    with pytest.raises(ValidationError, match="climate switch"):
        ExecutionReport.model_validate(data)


def test_vehicle_version_binding_is_server_only_and_sandbox_only_initialization():
    data = example("vehicle_review")
    state = data["initial"]["state"]
    proposal = {"call_id": str(UUID(int=19)), "name": "set_driver_temperature", "arguments": {"delta_c": -2}}
    with pytest.raises(ValidationError):
        TypeAdapter(ToolCall).validate_python(dict(proposal, expected_vehicle=state))
    with pytest.raises(ValidationError):
        AuthorizedCall(proposal=proposal, permissions={"vehicle:control"}, expected_vehicle={"version": 0})
    reset = example("evaluation")["reset"]
    assert EvaluationReset.model_validate(dict(reset, initial_state=data["initial_state"])).initial_state is not None
    with pytest.raises(ValidationError):
        EvaluationReset.model_validate(dict(reset, initial_state=state))
    with pytest.raises(ValidationError):
        EvaluationQuery.model_validate(dict(example("evaluation")["query"], initial_state=data["initial_state"]))


@pytest.mark.parametrize("action", ["select", "play", "pause", "previous", "next"])
def test_music_control_actions_use_the_same_tool_and_http_contract(action):
    data = example("music_review")
    request = data["select_command"]
    if action != "select":
        request["command"] = {"action": action}
    checked = MusicControlRequest.model_validate(request)
    call = TypeAdapter(ToolCall).validate_python({
        "name": "control_music", "call_id": request["request_id"], "arguments": request["command"],
    })
    assert call.arguments == checked.command
    request["command"]["url"] = "https://example.invalid/unapproved"
    with pytest.raises(ValidationError):
        MusicControlRequest.model_validate(request)


def test_synthetic_and_licensed_local_assets_require_an_opaque_authorized_handle():
    data = example("music_review")
    for key, source in (("synthetic_track", "synthetic"), ("licensed_local_track", "authorized_local")):
        track = Song.model_validate(data[key])
        assert track.asset.source == source and track.playback_allowed
    with pytest.raises(ValidationError):
        Song.model_validate(data["invalid_source"])
    source = data["licensed_local_track"]
    source["asset"].pop("authorization_id")
    with pytest.raises(ValidationError):
        Song.model_validate(source)
    with pytest.raises(ValidationError):
        Song.model_validate(dict(data["synthetic_track"], asset=None))


def test_only_real_receipt_reports_playing_or_end_state():
    data = example("music_review")
    dispatch = MusicDispatch.model_validate(data["dispatch"])
    assert dispatch.status == "pending" and dispatch.track.asset.asset_id == "synthetic_tone"
    started = TypeAdapter(ClientEvent).validate_python(data["started"])
    started.validate_dispatch(dispatch)
    end = TypeAdapter(ClientEvent).validate_python(data["ended"])
    end.validate_dispatch(dispatch, started)
    with pytest.raises(ValueError, match="preceding start"):
        end.validate_dispatch(dispatch)
    with pytest.raises(ValueError, match="sequence"):
        started.validate_dispatch(dispatch, started)
    checked = MusicPlayerState.model_validate(data["playing_state"])
    assert checked.current_track.entity_id == dispatch.target.track_id and checked.last_receipt == started
    with pytest.raises(ValidationError, match="observed receipt"):
        MusicPlayerState.model_validate(data["unacknowledged_playing"])


@pytest.mark.parametrize("invalid", ["wrong_track", "wrong_player", "wrong_session", "wrong_command", "wrong_status"])
def test_music_receipt_cannot_acknowledge_another_command_or_tab(invalid):
    data = example("music_review")
    receipt = data["forged_track_receipt"] if invalid == "wrong_track" else data["started"]
    dispatch = MusicDispatch.model_validate(data["dispatch"])
    if invalid == "wrong_player":
        receipt["target"]["player_id"] = str(UUID(int=0))
    elif invalid == "wrong_session":
        receipt["session_id"] = str(UUID(int=0))
    elif invalid == "wrong_command":
        receipt["command_id"] = str(UUID(int=0))
    elif invalid == "wrong_status":
        receipt["status"] = "paused"
    with pytest.raises(ValueError):
        MusicPlayerReceipt.model_validate(receipt).validate_dispatch(dispatch)


def test_music_tool_dispatch_matches_chat_session_and_requested_action():
    music = example("music_review")
    chat = example("dialogue")["no_tool"]
    call_id = str(UUID(int=19))
    call = {"call_id": call_id, "name": "control_music", "arguments": {"action": "play"}}
    chat["execution"] = {
        "plan": {"steps": [{"call": call}]},
        "outcomes": [{"status": "succeeded", "attempted": True, "call_id": call_id, "result": music["dispatch"]}],
    }
    assert ChatResponse.model_validate(chat).execution.outcomes[0].result.status == "pending"
    chat["session_id"] = str(UUID(int=0))
    with pytest.raises(ValidationError, match="chat session"):
        ChatResponse.model_validate(chat)
    chat["session_id"] = music["dispatch"]["session_id"]
    call["arguments"]["action"] = "next"
    with pytest.raises(ValidationError, match="proposed action"):
        ChatResponse.model_validate(chat)


@pytest.mark.parametrize(("input_tokens", "output_tokens", "complete"), [(15, 0, True), (0, 0, True), (0, None, False)])
def test_provider_usage_preserves_reported_zero_or_unknown_with_actual_invocation(input_tokens, output_tokens, complete):
    usage = example("usage")["provider_zero_output"]
    usage["attempts"][0].update(input_tokens=input_tokens, output_tokens=output_tokens)
    usage.update(input_tokens=input_tokens, output_tokens=output_tokens, usage_complete=complete)
    ledger = TurnUsage.model_validate(usage)
    assert ledger.llm_calls == 1 and len(ledger.attempts) == 1
    assert (ledger.input_tokens, ledger.output_tokens) == (input_tokens, output_tokens)
    result = example("evaluation")["result"]
    result.update(llm_calls=1, input_tokens=input_tokens, output_tokens=output_tokens, usage_complete=complete)
    EvaluationResult.model_validate(result).validate_usage(ledger)


def test_zero_model_call_requires_empty_ledger_and_no_invocation_trace():
    usage = example("usage")
    result = example("evaluation")["result"]
    result.update(llm_calls=0, input_tokens=0, output_tokens=0, usage_complete=True)
    with pytest.raises(ValidationError, match="no model invocation trace"):
        EvaluationResult.model_validate(result)
    result["trace"] = []
    response = EvaluationResult.model_validate(result)
    response.validate_usage(TurnUsage.model_validate(usage["zero"]))
    with pytest.raises(ValueError, match="ledger attempts"):
        response.validate_usage(TurnUsage.model_validate(usage["provider_zero_output"]))


def test_candidate_http_and_ws_artifacts_describe_review_boundaries_without_live_registration():
    openapi = json.loads((ROOT / "contracts/generated/v2/openapi.json").read_text(encoding="utf-8"))
    paths = openapi["paths"]
    control = paths["/api/v2/music/control"]["post"]
    history = paths["/api/v2/vehicle/history"]["get"]
    assert control["x-implemented"] is False and "202" in control["responses"]
    assert history["x-implemented"] is False and "409" in history["responses"]
    assert "MusicPlayerReceipt" in str(openapi["x-websocket"]["clientMessage"])
    with TestClient(create_app(ModelConfig()), base_url="http://127.0.0.1") as client:
        assert client.get("/api/v2/vehicle/state").status_code == 404
        assert client.get("/api/v2/music/state").status_code == 404
