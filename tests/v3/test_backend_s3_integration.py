"""S3 integration: ten-domain extension hook, cross-domain execution and evidence."""

import asyncio
import json
from uuid import uuid4

import pytest
from pydantic import SecretStr

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Domain, Fault, Plan, SeatItem, TurnRequest, ViewReference
from drivemind.core.state import Session
from drivemind.services.speech import create_speech
from evaluation_adapter.adapter import evaluate_turn
from evaluation_adapter.runner import ScriptedPlanner, registry_tool_names

BASE_TOOLS = {
    "temperature_set", "volume_set", "volume_adjust", "climate_mode", "vehicle_status", "vehicle_recovery",
    "weather_lookup", "music_playback", "music_search",
}
EXTENSION_TOOLS = {
    "navigation_poi", "navigation_route",
    "dining_search", "dining_detail",
    "energy_charging", "energy_station_detail", "energy_fuel_search", "energy_fuel_detail",
    "cinema_movies", "cinema_showtimes", "cinema_seats", "cinema_book",
    "parking_search", "parking_detail",
    "trip_plan",
    "manual_search", "manual_read",
    "cabin_climate_set", "seat_comfort_set", "window_control_set", "ambient_light_set", "cabin_status",
}


@pytest.fixture
def settings(tmp_path):
    return Settings(catalog="all10", ledger_path=tmp_path / "ledger.jsonl")


def runtime_for(settings, planner=None):
    return create_runtime(settings, planner=planner)


def run_plan(settings, plan, speaker="driver", fault=None):
    async def go():
        runtime = runtime_for(settings)
        outcomes = await runtime.executor.execute(Plan.model_validate(plan), Session(), uuid4(), speaker, fault)
        return outcomes

    return asyncio.run(go())


def test_public_extension_hook_registers_seven_domains_without_core_changes(settings):
    runtime = runtime_for(settings)
    names = registry_tool_names(runtime.registry)
    assert names == BASE_TOOLS | EXTENSION_TOOLS
    assert {domain for tool in runtime.registry.schemas() for domain in [tool["domain"]]} == {
        domain.value for domain in Domain
    }
    base = runtime_for(Settings(catalog="base3", ledger_path=settings.ledger_path))
    assert registry_tool_names(base.registry) == BASE_TOOLS
    assert len(EXTENSION_TOOLS) == 22


def test_registered_tool_schemas_are_serialisable_and_concise(settings):
    runtime = runtime_for(settings)
    for schema in runtime.registry.schemas():
        assert schema["name"] and schema["domain"] and schema["description"]
        assert len(schema["description"]) <= 240, schema["name"]
        assert schema["parameters"]["type"] == "object"
        json.dumps(schema)  # must be JSON-serialisable for the planner payload
    payload = json.dumps(runtime.registry.schemas(), ensure_ascii=False)
    assert "sk-" not in payload and "Bearer" not in payload


def test_cross_domain_conditional_plan_runs_in_order_with_failure_isolation(settings):
    plan = {"steps": [
        {"id": "w", "tool": "weather_lookup", "arguments": {"city": "上海"}},
        {"id": "drain", "tool": "climate_mode", "arguments": {"mode": "dry"},
         "condition": {"step_id": "w", "is_weather": "rain"}},
        {"id": "eat", "tool": "dining_search", "arguments": {"city": "上海", "limit": 3}},
        {"id": "manual", "tool": "manual_search", "arguments": {"query": "胎压"}},
        {"id": "park", "tool": "parking_search", "arguments": {"city": "上海", "limit": 3},
         "requires": ["eat"]},
    ]}
    outcomes = run_plan(settings, plan, fault=Fault(kind="tool_failure", tool="dining_search"))
    assert [item.tool for item in outcomes] == [
        "weather_lookup", "climate_mode", "dining_search", "manual_search", "parking_search",
    ]
    assert [item.status for item in outcomes] == ["succeeded", "succeeded", "failed", "succeeded", "skipped"]
    assert outcomes[2].injected is True and outcomes[2].invoked is False
    assert outcomes[4].code == "dependency_failed"
    assert outcomes[3].result is not None and outcomes[3].result.source == "mock"


def test_extension_business_results_are_contract_safe_and_labelled(settings):
    plan = {"steps": [
        {"id": "nav", "tool": "navigation_poi", "arguments": {"keywords": "购物中心", "city": "上海"}},
        {"id": "energy", "tool": "energy_charging", "arguments": {"city": "上海", "limit": 3}},
        {"id": "park", "tool": "parking_search", "arguments": {"city": "上海", "limit": 3}},
        {"id": "movies", "tool": "cinema_movies", "arguments": {}},
        {"id": "shows", "tool": "cinema_showtimes", "arguments": {"movie_id": "movie-001"}},
        {"id": "trip", "tool": "trip_plan", "arguments": {"destination": "杭州", "days": 1}},
        {"id": "manual", "tool": "manual_search", "arguments": {"query": "胎压"}},
        {"id": "music", "tool": "music_search", "arguments": {"limit": 3}},
    ]}
    for outcome in run_plan(settings, plan):
        assert outcome.status == "succeeded", outcome.code
        value = outcome.result
        assert value is not None and value.source in {"mock", "real", "simulator", "cache"}
        assert value.text and "{" not in value.text  # no raw JSON dumped to the user
        if value.data is None:
            continue
        identifiers = [item.id for item in value.data.items]
        assert len(identifiers) == len(set(identifiers))
        for item in value.data.items:
            assert 1 <= len(item.id) <= 64
            assert item.provider and item.label
            assert item.attributes.get("domain")
            for attribute in item.attributes.values():
                assert attribute is None or type(attribute) in (str, int, float, bool)
            if item.kind in {"poi", "dining"}:
                assert item.location.crs == "gcj02"
            if item.kind == "seat":
                assert isinstance(item, SeatItem) and item.row and item.number >= 1
            if item.kind == "route":
                assert len(item.geometry.points) >= 2 and item.distance_m > 0 and item.duration_s > 0


def test_business_domains_do_not_touch_the_authoritative_vehicle_state(settings):
    async def go():
        runtime = runtime_for(settings)
        session = Session()
        plan = Plan.model_validate({"steps": [
            {"id": "a", "tool": "dining_search", "arguments": {"city": "上海"}},
            {"id": "b", "tool": "weather_lookup", "arguments": {"city": "上海"}},
            {"id": "c", "tool": "music_search", "arguments": {"limit": 2}},
            {"id": "d", "tool": "cinema_seats", "arguments": {"show_id": "show-004", "count": 2}},
        ]})
        outcomes = await runtime.executor.execute(plan, session, uuid4(), "driver", None)
        assert all(item.status == "succeeded" for item in outcomes)
        assert session.vehicle.revision == 0 and not session.operations
        return session

    asyncio.run(go())


def test_repeated_execution_is_deterministic(settings):
    plan = {"steps": [
        {"id": "a", "tool": "energy_charging", "arguments": {"city": "上海", "sort_by": "price"}},
        {"id": "b", "tool": "cinema_seats", "arguments": {"show_id": "show-003", "count": 3}},
        {"id": "c", "tool": "trip_plan", "arguments": {"destination": "杭州"}},
        {"id": "d", "tool": "music_search", "arguments": {"limit": 5}},
    ]}
    first = run_plan(settings, plan)
    second = run_plan(settings, plan)
    assert [item.result.model_dump(mode="json") for item in first] == [
        item.result.model_dump(mode="json") for item in second
    ]


def test_ui_target_flows_from_seeded_view_into_domain_tools(settings):
    async def go():
        scripted = ScriptedPlanner()
        runtime = runtime_for(settings, planner=scripted)
        session_id = uuid4()
        seed = {"steps": [{"id": "s1", "tool": "dining_search",
                           "arguments": {"city": "上海", "limit": 4}}]}
        scripted.next_plan = Plan.model_validate(seed)
        try:
            listed = await runtime.turn(TurnRequest(query="找一下上海的餐厅", session_id=session_id))
        finally:
            scripted.next_plan = None
        assert listed.view is not None
        visible = [entry.id for entry in listed.view.entries().values()]
        ui = ViewReference(view_id=listed.view.view_id, revision=listed.view.revision,
                           visible_ids=tuple(visible), selected_id="s1.dining-sh-002")
        scripted.next_plan = Plan.model_validate({"steps": [
            {"id": "s2", "tool": "dining_detail", "arguments": {}}]})
        try:
            detail = await runtime.turn(TurnRequest(query="查看这个餐厅的详情", session_id=session_id, ui=ui))
        finally:
            scripted.next_plan = None
        assert detail.path == "slow"
        assert detail.ui_target is not None and detail.ui_target.item.id == "dining-sh-002"
        assert [item.tool for item in detail.actual_calls] == ["dining_detail"]
        assert detail.status == "success"

        seats_session = uuid4()
        scripted.next_plan = Plan.model_validate({"steps": [
            {"id": "s1", "tool": "cinema_showtimes", "arguments": {"movie_id": "movie-001"}}]})
        try:
            shows = await runtime.turn(TurnRequest(query="查一下这部电影的场次", session_id=seats_session))
        finally:
            scripted.next_plan = None
        show_entries = [entry.id for entry in shows.view.entries().values()]
        show_ui = ViewReference(view_id=shows.view.view_id, revision=shows.view.revision,
                                visible_ids=tuple(show_entries), selected_id="s1.show-001")
        scripted.next_plan = Plan.model_validate({"steps": [
            {"id": "s2", "tool": "cinema_seats", "arguments": {"count": 2}}]})
        try:
            seats = await runtime.turn(TurnRequest(query="选这个场次的两个座位", session_id=seats_session, ui=show_ui))
        finally:
            scripted.next_plan = None
        assert seats.status == "success"
        seat_card = seats.actual_calls[0].result
        assert seat_card is not None and seat_card.data is not None
        assert all(isinstance(item, SeatItem) for item in seat_card.data.items)

        dining_session = uuid4()
        scripted.next_plan = Plan.model_validate(seed)
        try:
            dining_view = await runtime.turn(TurnRequest(query="找餐厅", session_id=dining_session))
        finally:
            scripted.next_plan = None
        dining_entries = [entry.id for entry in dining_view.view.entries().values()]
        dining_ui = ViewReference(view_id=dining_view.view.view_id, revision=dining_view.view.revision,
                                  visible_ids=tuple(dining_entries), selected_id="s1.dining-sh-001")
        scripted.next_plan = Plan.model_validate({"steps": [
            {"id": "s2", "tool": "cinema_seats", "arguments": {"count": 2}}]})
        try:
            rejected = await runtime.turn(TurnRequest(query="选这个场次的座位", session_id=dining_session,
                                                      ui=dining_ui))
        finally:
            scripted.next_plan = None
        assert rejected.status == "failed"
        assert rejected.outcomes[-1].code == "ui_target_invalid"
        return detail, seats

    asyncio.run(go())


def test_ledger_evidence_contains_plan_messages_and_actual_calls(settings):
    async def go():
        scripted = ScriptedPlanner()
        runtime = runtime_for(settings, planner=scripted)
        session_id = uuid4()
        scripted.next_plan = Plan.model_validate({"steps": [
            {"id": "a", "tool": "dining_search", "arguments": {"city": "上海", "limit": 2}},
        ]})
        try:
            await runtime.turn(TurnRequest(query="找一下上海的餐厅", session_id=session_id))
        finally:
            scripted.next_plan = None
        await runtime.turn(TurnRequest(query="把温度调到24度", session_id=session_id))
        return session_id

    asyncio.run(go())
    rows = [json.loads(line) for line in settings.ledger_path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2
    slow, fast = rows
    assert slow["plan"]["steps"][0]["tool"] == "dining_search"
    assert slow["actual_calls"][0]["tool"] == "dining_search"
    assert slow["model_attempts"] and slow["model_attempts"][0]["messages"]
    assert slow["model_attempts"][0]["outbound"] is False  # scripted planner made no provider call
    assert fast["model_attempts"] == [] and fast["usage"]["llm_calls"] == 0
    ledger_text = settings.ledger_path.read_text(encoding="utf-8")
    assert "fake-key" not in ledger_text and "Bearer" not in ledger_text


def test_scripted_plan_through_python_evaluation_adapter(settings):
    async def go():
        scripted = ScriptedPlanner()
        runtime = runtime_for(settings, planner=scripted)
        scripted.next_plan = Plan.model_validate({"steps": [
            {"id": "a", "tool": "manual_search", "arguments": {"query": "胎压"}},
            {"id": "b", "tool": "energy_charging", "arguments": {"city": "上海", "limit": 2}},
        ]})
        try:
            record = await evaluate_turn(runtime, "查胎压手册和附近充电站")
        finally:
            scripted.next_plan = None
        assert [call["tool"] for call in record["actual_calls"]] == ["manual_search", "energy_charging"]
        assert record["status"] == "success"
        assert record["llm_calls"] == 0  # scripted planner did not attempt an external call
        assert record["input_tokens"] is None  # missing provider usage stays unknown
        return record

    asyncio.run(go())


def test_speech_factory_matches_core_contract():
    assert create_speech(Settings()) is None
    assert create_speech(Settings(dashscope_key=SecretStr("secret-key"))) is None
    speech = create_speech(Settings(dashscope_key=SecretStr("secret-key"),
                                    asr_model="asr-model", tts_model="tts-model"))
    assert speech is not None
    assert callable(speech.transcribe) and callable(speech.synthesize)
    assert "secret-key" not in repr(speech)
    assert create_speech(Settings(dashscope_key=SecretStr("secret-key"), tts_model="tts-model")) is not None
