import json
from datetime import datetime
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError

from backend.main import create_app
from backend.providers.config import ModelConfig
from contracts.v2 import CANDIDATE_VERSION
from contracts.v2.context import ContextSnapshot, ServerResultSet, UIReference
from contracts.v2.core import DomainId, DomainProfile, ExecutionProfile
from contracts.v2.events import AudioUpload, ClientEvent, ServerEvent
from contracts.v2.results import BusinessResult
from contracts.v2.schemas import ChatRequest, ChatResponse, EvaluationRequest, EvaluationResponse
from contracts.v2.tools import CATALOG, AuthorizedCall, ExecutionBudget, ExecutionPlan, ToolCall, ToolSpec
from contracts.v2.usage import TurnUsage

ROOT = Path(__file__).resolve().parents[2]


def fixture(name):
    return json.loads((ROOT / "contracts/fixtures/v2" / f"{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("variant", ["no_tool", "conditional_true", "conditional_false", "partial", "clarify"])
def test_candidate_chat_outcomes(variant):
    response = ChatResponse.model_validate(fixture("dialogue")[variant])
    if variant == "no_tool":
        assert response.execution is None and response.error is None
    elif variant == "conditional_true":
        assert [outcome.status for outcome in response.execution.outcomes] == ["succeeded"] * 3
    elif variant == "conditional_false":
        prior, skipped, unrelated = response.execution.outcomes
        assert prior.result.condition == "clear"
        assert skipped.status == "condition_false" and not skipped.attempted
        assert unrelated.attempted and unrelated.result.state.media_volume == 20
    elif variant == "partial":
        assert [outcome.status for outcome in response.execution.outcomes] == ["succeeded", "denied", "dependency_failed"]
        assert response.execution.outcomes[0].result.kind == "weather"
    else:
        assert response.error.code == "ui_context_invalid" and response.execution is None


@pytest.mark.parametrize("invalid", [
    "duplicate_call", "unknown_dependency", "self_dependency", "forward_dependency", "duplicate_dependency",
    "arbitrary_predicate", "predicate_not_dependency", "predicate_wrong_source", "wrong_argument_type",
    "model_auth_fields", "unknown_tool", "unknown_field", "fake_version_in_arguments", "over_limit",
])
def test_plan_rejects_invalid_proposals(invalid):
    plan = fixture("dialogue")["conditional_true"]["execution"]["plan"]
    first, second, third = plan["steps"]
    condition = second["condition"]
    invalid_fixture = fixture("invalid_plan")
    if invalid == "duplicate_call":
        third["call"]["call_id"] = first["call"]["call_id"]
    elif invalid == "unknown_dependency":
        second["depends_on"][0] = "f0000000-0000-4000-8000-000000000000"
    elif invalid == "self_dependency":
        second["depends_on"] = [second["call"]["call_id"]]
    elif invalid == "forward_dependency":
        second["depends_on"] = invalid_fixture["forward_dependency"]
    elif invalid == "duplicate_dependency":
        second["depends_on"] *= 2
    elif invalid == "arbitrary_predicate":
        condition["kind"] = invalid_fixture["wrong_condition_type"]
    elif invalid == "predicate_not_dependency":
        second["depends_on"] = []
    elif invalid == "predicate_wrong_source":
        first["call"].update(name="get_vehicle_state", arguments={})
    elif invalid == "wrong_argument_type":
        second["call"]["arguments"]["level"] = "3"
    elif invalid == "model_auth_fields":
        second["call"].update(invalid_fixture["model_auth_fields"])
    elif invalid == "unknown_tool":
        third["call"]["name"] = "unregistered"
    elif invalid == "unknown_field":
        third["unexpected"] = True
    elif invalid == "fake_version_in_arguments":
        third["call"]["arguments"]["expected_state_version"] = 10
    else:
        plan["steps"] *= 4
    with pytest.raises(ValidationError):
        ExecutionPlan.model_validate(plan)


@pytest.mark.parametrize("invalid", ["ignored_condition", "run_after_denied", "different_call", "wrong_result", "missing_step"])
def test_result_report_does_not_invent_execution(invalid):
    cases = fixture("dialogue")
    response = cases["conditional_false"] if invalid == "ignored_condition" else cases["partial"]
    outcomes = response["execution"]["outcomes"]
    if invalid == "ignored_condition":
        outcomes[1] = cases["conditional_true"]["execution"]["outcomes"][1]
    elif invalid == "run_after_denied":
        outcomes[2] = cases["conditional_true"]["execution"]["outcomes"][2]
    elif invalid == "different_call":
        outcomes[0]["call_id"] = outcomes[1]["call_id"]
    elif invalid == "wrong_result":
        outcomes[0]["result"] = fixture("typed_results")["vehicle"]
    else:
        outcomes.pop()
    with pytest.raises(ValidationError):
        ChatResponse.model_validate(response)


def test_failed_and_unknown_write_report_stops_with_prior_results():
    response = fixture("dialogue")["partial"]
    outcome = response["execution"]["outcomes"][1]
    outcome.update(
        status="failed", attempted=True, write_effect="unknown",
        error={"code": "write_outcome_unknown", "message": "Commit status not known"},
    )
    response["error"] = outcome["error"]
    checked = ChatResponse.model_validate(response)
    assert checked.status == "partial"
    assert checked.execution.outcomes[0].result.kind == "weather"
    assert checked.execution.outcomes[-1].status == "dependency_failed"
    outcome["write_effect"] = "none"
    with pytest.raises(ValidationError, match="unknown write effect"):
        ChatResponse.model_validate(response)


def test_unavailable_categorical_observation_cannot_trigger_write():
    response = fixture("dialogue")["conditional_false"]
    first, conditional, unrelated = response["execution"]["outcomes"]
    first["result"]["condition"] = "unknown"
    conditional["status"] = "dependency_failed"
    checked = ChatResponse.model_validate(response)
    assert [outcome.status for outcome in checked.execution.outcomes] == ["succeeded", "dependency_failed", "succeeded"]
    conditional["status"] = "condition_false"
    with pytest.raises(ValidationError, match="prerequisite"):
        ChatResponse.model_validate(response)


def test_temperature_predicate_is_numeric_and_permission_binding_is_server_only():
    response = fixture("dialogue")["conditional_true"]
    step = response["execution"]["plan"]["steps"][1]
    step["condition"].update(kind="weather_temperature_c", operator="lt", value=14)
    assert ChatResponse.model_validate(response).execution.outcomes[1].attempted
    step["condition"]["value"] = "14"
    with pytest.raises(ValidationError):
        ChatResponse.model_validate(response)
    call = dict(step["call"], name="set_passenger_temperature", arguments={"delta_c": -2})
    fields = {"proposal": call, "permissions": ["vehicle:control"]}
    with pytest.raises(ValidationError, match="server-bound"):
        AuthorizedCall.model_validate(fields)
    initial = fixture("vehicle_review")["initial"]["state"]
    expected_vehicle = {"stream_id": initial["stream_id"], "version": 3}
    bound = AuthorizedCall.model_validate(dict(fields, expected_vehicle=expected_vehicle))
    assert bound.expected_vehicle.version == 3 and str(bound.expected_vehicle.stream_id) == initial["stream_id"]
    with pytest.raises(ValidationError, match="grant"):
        AuthorizedCall.model_validate(dict(fields, permissions=["vehicle:read"], expected_vehicle=expected_vehicle))


def test_catalog_domain_scope_and_server_budget():
    assert set(definition.domain for definition in CATALOG.values()) == set(DomainId)
    assert DomainProfile.BASE3.domains == {DomainId.VEHICLE, DomainId.INFORMATION, DomainId.ENTERTAINMENT}
    assert DomainProfile.STEP2_EXTENSION.domains - DomainProfile.BASE3.domains == {DomainId.NAVIGATION, DomainId.ENERGY}
    assert DomainProfile.EXPANDED10.domains == set(DomainId)
    data = fixture("dialogue")["conditional_true"]["execution"]["plan"]
    plan = ExecutionPlan.model_validate(data)
    budget = ExecutionBudget(max_steps=4, max_tool_calls=3, deadline_ms=5000)
    plan.validate_for(DomainProfile.BASE3, budget)
    with pytest.raises(ValueError, match="budget"):
        plan.validate_for(DomainProfile.BASE3, ExecutionBudget(max_steps=4, max_tool_calls=2, deadline_ms=5000))
    data["steps"][2]["call"].update(name="plan_route", arguments=fixture("tool_arguments")["plan_route"])
    plan = ExecutionPlan.model_validate(data)
    plan.validate_for(DomainProfile.STEP2_EXTENSION, budget)
    with pytest.raises(ValueError, match="domain"):
        plan.validate_for(DomainProfile.BASE3, budget)


@pytest.mark.parametrize("kind", ["vehicle", "weather", "place", "route", "song", "places"])
def test_typed_result_examples_and_strict_provenance(kind):
    data = fixture("typed_results")[kind]
    adapter = TypeAdapter(BusinessResult)
    result = adapter.validate_python(data)
    assert result.kind == ("list" if kind == "places" else kind)
    assert ("state" in result.model_dump()) == (kind == "vehicle")
    assert result.provenance.observed_at.tzinfo is not None
    if kind == "place":
        assert result.price_minor is None and result.available_spaces is None and result.driving_m is None
    if result.provenance.source == "fixture":
        data["provenance"]["fixture_id"] = None
    else:
        data["provenance"]["observed_at"] = "2026-12-02T00:00:00"
    with pytest.raises(ValidationError):
        adapter.validate_python(data)


def test_music_remains_fixture_only_and_business_results_cannot_fake_vehicle():
    song = fixture("typed_results")["song"]
    song["provenance"].update(source="live", fixture_id=None)
    with pytest.raises(ValidationError, match="fixture-only"):
        TypeAdapter(BusinessResult).validate_python(song)
    weather = fixture("typed_results")["weather"]
    weather["state"] = fixture("typed_results")["vehicle"]["state"]
    with pytest.raises(ValidationError, match="Extra inputs"):
        TypeAdapter(BusinessResult).validate_python(weather)


@pytest.mark.parametrize("variant", ["expired", "forged", "wrong_session", "wrong_view", "wrong_revision", "bad_order"])
def test_ui_only_resolves_an_authoritative_visible_selection(variant):
    data = fixture("context_ui")
    result_set = ServerResultSet.model_validate(data["result_set"])
    reference = UIReference.model_validate(data["reference"])
    session = result_set.session_id
    at = datetime.fromisoformat(data["valid_at"])
    assert result_set.resolve(session, reference, at).entity_id == "poi_demo"
    if variant == "expired":
        at = datetime.fromisoformat(data["expired_at"])
    elif variant == "forged":
        reference = UIReference.model_validate(data["forged_reference"])
    elif variant == "wrong_session":
        session = UUID(int=0)
    elif variant == "wrong_view":
        reference = reference.model_copy(update={"view_id": UUID(int=0)})
    elif variant == "wrong_revision":
        reference = reference.model_copy(update={"revision": 1})
    else:
        reference = reference.model_copy(update={"position": 2})
    with pytest.raises(ValueError, match="ui_context_invalid"):
        result_set.resolve(session, reference, at)


@pytest.mark.parametrize("invalid", ["scope", "ttl", "budget", "trust", "write_version"])
def test_context_dimensions_are_bounded_and_session_isolated(invalid):
    context = fixture("context_ui")["context"]
    snapshot = ContextSnapshot.model_validate(context)
    assert snapshot.preferences[0].role == "driver" and snapshot.transitions[0].after.version == 2
    if invalid == "scope":
        context["entities"][0]["session_id"] = str(UUID(int=0))
    elif invalid == "ttl":
        context["budget"]["ttl_seconds"] = 10
    elif invalid == "budget":
        context["budget"]["max_records"] = 5
    elif invalid == "trust":
        context["facts"][0]["source"] = "model"
    else:
        context["transitions"][0]["after"]["version"] = 1
    with pytest.raises(ValidationError):
        ContextSnapshot.model_validate(context)


def test_actual_usage_preserves_known_totals_unknown_and_true_zero():
    data = fixture("usage")
    zero = TurnUsage.model_validate(data["zero"])
    assert (zero.llm_calls, zero.input_tokens, zero.usage_complete) == (0, 0, True)
    retry = TurnUsage.model_validate(data["unknown_retry"])
    assert (retry.llm_calls, retry.successful_calls, retry.input_tokens, retry.usage_complete) == (2, 1, None, False)
    reports = data["unknown_retry"]
    reports["attempts"][0].update(input_tokens=10, output_tokens=1)
    reports.update(input_tokens=25, output_tokens=5, usage_complete=True)
    assert TurnUsage.model_validate(reports).input_tokens == 25


@pytest.mark.parametrize("invalid", ["fake_zero", "fake_count", "hidden_retry", "duplicate_invocation", "model_swap", "secret_field"])
def test_usage_ledger_records_physical_attempts_and_rejects_extra_transport_fields(invalid):
    data = fixture("usage")["unknown_retry"]
    first, retry = data["attempts"]
    if invalid == "fake_zero":
        data["input_tokens"] = 0
    elif invalid == "fake_count":
        data["llm_calls"] = 1
    elif invalid == "hidden_retry":
        retry["attempt"] = 3
    elif invalid == "duplicate_invocation":
        retry["invocation_id"] = first["invocation_id"]
    elif invalid == "model_swap":
        retry["model"] = "another-model"
    else:
        first["authorization"] = "synthetic-rejected-value"
    with pytest.raises(ValidationError):
        TurnUsage.model_validate(data)


@pytest.mark.parametrize("mode,model,business,tiles", [
    ("live", "real", "authorized", "authorized"), ("contest", "real", "fixture", "synthetic"),
    ("dev", "mock", "fixture", "synthetic"),
])
def test_server_mode_has_no_implicit_fallback(mode, model, business, tiles):
    data = dict(mode=mode, domain_profile="base3", model_backend=model, business_backend=business, map_tiles=tiles)
    assert ExecutionProfile.model_validate(data).business_backend == business
    data["model_backend"] = "mock" if model == "real" else "real"
    with pytest.raises(ValidationError):
        ExecutionProfile.model_validate(data)


@pytest.mark.parametrize("variant", ["query", "tool_failure", "model_timeout", "model_error", "reset"])
def test_evaluation_only_accepts_matching_server_profile_and_sandbox(variant):
    request = TypeAdapter(EvaluationRequest).validate_python(fixture("evaluation")[variant])
    profile = ExecutionProfile(mode="contest", domain_profile="base3", model_backend="real",
                               business_backend="fixture", map_tiles="synthetic")
    request.validate_for(profile, request.sandbox)
    with pytest.raises(ValueError, match="server-provisioned"):
        request.validate_for(profile, request.sandbox.model_copy(update={"sandbox_id": UUID(int=0)}))
    live = ExecutionProfile(mode="live", domain_profile="base3", model_backend="real",
                            business_backend="authorized", map_tiles="authorized")
    with pytest.raises(ValueError):
        request.validate_for(live, request.sandbox)


@pytest.mark.parametrize("invalid", ["live_fault", "no_sandbox", "other_session", "out_of_domain", "live_reset"])
def test_evaluation_reset_and_faults_cannot_cross_mode_or_session(invalid):
    data = fixture("evaluation")
    query = data["tool_failure"]
    if invalid == "live_fault":
        query = data["invalid_live_fault"]
    elif invalid == "no_sandbox":
        query["sandbox"] = None
    elif invalid == "other_session":
        query["sandbox"]["session_id"] = str(UUID(int=0))
    elif invalid == "out_of_domain":
        query["fault"]["tool_id"] = "plan_route"
    else:
        query = dict(data["reset"], profile="live")
    with pytest.raises(ValidationError):
        TypeAdapter(EvaluationRequest).validate_python(query)


def test_evaluation_preserves_actual_order_and_checks_usage_separately():
    data = fixture("evaluation")["result"]
    adapter = TypeAdapter(EvaluationResponse)
    result = adapter.validate_python(data)
    ledger = TurnUsage.model_validate(fixture("usage")["unknown_retry"])
    result.validate_usage(ledger)
    assert [entry.call.name for entry in result.actual_calls] == ["get_weather"]
    with pytest.raises(ValidationError, match="attempted"):
        adapter.validate_python(dict(data, actual_calls=[]))
    with pytest.raises(ValueError, match="ledger"):
        result.validate_usage(ledger.model_copy(update={"input_tokens": 42}))


def test_speech_metadata_transcript_and_separate_ws_stream_versions():
    data = fixture("speech_events")
    assert AudioUpload.model_validate(data["upload"]).mime_type == "audio/webm"
    with pytest.raises(ValidationError):
        AudioUpload.model_validate(data["invalid_upload"])
    server = TypeAdapter(ServerEvent)
    assert server.validate_python(data["transcript"]).status == "low_confidence"
    assert server.validate_python(data["cancellation"]).text is None
    assert server.validate_python(data["vehicle"]).state.version == 2
    assert server.validate_python(data["ui"]).result_set.revision == 2
    assert server.validate_python(data["media"]).revision == 2
    assert TypeAdapter(ClientEvent).validate_python(data["receipt"]).status == "interrupted"
    with pytest.raises(ValidationError):
        server.validate_python(dict(data["media"], vehicle_version=2))
    with pytest.raises(ValidationError):
        server.validate_python(dict(data["cancellation"], text="should have been cancelled"))
    with pytest.raises(ValidationError):
        TypeAdapter(ClientEvent).validate_python(dict(data["receipt"], status="error"))


def test_edited_transcript_does_not_accept_mode_or_untrusted_permission_fields():
    request = fixture("evaluation")["query"]
    request = {key: request[key] for key in ("request_id", "session_id", "query", "input_source")}
    request.update(input_source="edited_transcript", recording_id=fixture("speech_events")["upload"]["recording_id"])
    assert ChatRequest.model_validate(request).recording_id is not None
    with pytest.raises(ValidationError):
        ChatRequest.model_validate(dict(request, mode="live", permissions=["vehicle:control"]))
    with pytest.raises(ValidationError):
        ChatRequest.model_validate(dict(request, recording_id=None))


def _pointers(node):
    if isinstance(node, dict):
        for key, child in node.items():
            if key == "$ref" and child.startswith("#"):
                yield child
            yield from _pointers(child)
    if isinstance(node, list):
        for child in node:
            yield from _pointers(child)


def _resolve(document, pointer):
    current = document
    for key in pointer.removeprefix("#/").split("/"):
        current = current[key.replace("~1", "/").replace("~0", "~")]
    return current


def test_generated_catalog_and_all_candidate_schema_references_resolve():
    generated = ROOT / "contracts/generated/v2"
    bundle, openapi, catalog = (
        json.loads((generated / name).read_text(encoding="utf-8"))
        for name in ("contracts.schema.json", "openapi.json", "tool_catalog.json")
    )
    for document in (bundle, openapi):
        assert document["x-contract"]["implemented"] is False
        assert document["x-contract"]["version"] == CANDIDATE_VERSION
        for reference in _pointers(document):
            assert isinstance(_resolve(document, reference), dict)
    assert set(CATALOG) == {spec["tool_id"] for spec in catalog["tools"]}
    for data in catalog["tools"]:
        spec = ToolSpec.model_validate(data)
        assert _resolve(bundle, spec.parameters_schema["$ref"].split(".json", 1)[1])
        refs = spec.result_schema.get("allOf", [spec.result_schema])
        assert _resolve(bundle, refs[0]["$ref"].split(".json", 1)[1])
    with pytest.raises(ValidationError, match="trusted catalog"):
        ToolSpec.model_validate(dict(catalog["tools"][0], required_permission="vehicle:control"))


def test_live_v1_health_tools_and_openapi_do_not_advertise_candidate():
    with TestClient(create_app(ModelConfig()), base_url="http://127.0.0.1") as client:
        assert client.get("/api/v1/health").json()["version"] == "0.2.0"
        assert len(client.get("/api/v1/tools").json()) == 8
        assert client.post("/api/v2/chat", json={}).status_code == 404
        assert not any(path.startswith("/api/v2") for path in client.get("/openapi.json").json()["paths"])


def test_candidate_vehicle_result_requires_full_state_and_strict_version():
    data = fixture("typed_results")["vehicle"]
    adapter = TypeAdapter(BusinessResult)
    assert adapter.validate_python(data).state.version == 2
    with pytest.raises(ValidationError):
        adapter.validate_python(dict(data, state={}))
    data["state"]["version"] = "2"
    with pytest.raises(ValidationError):
        adapter.validate_python(data)


def test_a_committed_vehicle_write_survives_a_later_security_refusal():
    response = fixture("dialogue")["conditional_true"]
    steps = response["execution"]["plan"]["steps"]
    outcomes = response["execution"]["outcomes"]
    third = outcomes[2]
    error = {"code": "state_version_conflict", "message": "Version changed"}
    outcomes[2] = {"call_id": third["call_id"], "status": "denied", "attempted": False, "error": error}
    response.update(status="partial", error=error)
    checked = ChatResponse.model_validate(response)
    assert checked.execution.outcomes[1].result.state.fan_level == steps[1]["call"]["arguments"]["level"]
    assert checked.execution.outcomes[1].result.state.version == 2


@pytest.mark.parametrize("message", [
    {"role": "assistant", "content": None, "tool_calls": [
        {"tool_call_id": "synthetic-tool", "tool_id": "get_weather", "arguments": "{}"},
    ]},
    {"role": "tool", "content": "synthetic", "tool_call_id": "synthetic-tool"},
])
def test_model_attempt_can_capture_multi_round_tool_messages(message):
    data = fixture("usage")["unknown_retry"]
    data["attempts"][1]["messages"].append(message)
    ledger = TurnUsage.model_validate(data)
    assert ledger.attempts[1].messages[-1].role == message["role"]


@pytest.mark.parametrize("name", fixture("tool_arguments"))
def test_catalog_each_tool_has_closed_typed_arguments(name):
    adapter = TypeAdapter(ToolCall)
    arguments = fixture("tool_arguments")[name]
    call = {"name": name, "call_id": str(UUID(int=1)), "arguments": arguments}
    assert adapter.validate_python(call).name == name
    with pytest.raises(ValidationError, match="Extra inputs"):
        adapter.validate_python(dict(call, arguments=dict(arguments, injected=True)))


@pytest.mark.parametrize(("example", "outcome", "number"), [
    ("conditional_true", 0, 1), ("partial", 1, 0), ("conditional_false", 1, 0),
])
def test_attempted_is_a_strict_flag(example, outcome, number):
    data = fixture("dialogue")[example]
    data["execution"]["outcomes"][outcome]["attempted"] = number
    with pytest.raises(ValidationError, match="expected a JSON boolean"):
        ChatResponse.model_validate(data)
