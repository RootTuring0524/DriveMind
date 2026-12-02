import asyncio
import json
from uuid import uuid4

import httpx
import pytest

from backend.agent.planning_v2 import PLAN_FUNCTION
from backend.agent.runtime_v2 import Principal, RuntimeV2
from backend.context.v2 import ContextV2
from backend.observability.v2 import MemoryUsageLedger
from backend.providers.v2 import CompletionGateway, GatewaySettings, OpenAICompatibleCompletion, PROVIDER_ENDPOINTS
from contracts.v2.context import ActorRole
from contracts.v2.core import ErrorCode, ExecutionProfile
from contracts.v2.music import MusicDispatch
from contracts.v2.places import PlaceResolution
from contracts.v2.schemas import ModelTimeoutFault, ToolFailureFault
from contracts.v2.tools import ExecutionBudget, Permission
from tests.v2_support import VehicleDouble, ScriptedCompletion, assistant, chat, dev, fixture, make_runtime

WEATHER = {"location": {"kind": "current_location"}}
TOOLS = ("get_weather", "set_fan_level", "get_vehicle_state")


def conditional():
    first, second, third = uuid4(), uuid4(), uuid4()
    return {"steps": [
        {"call": {"call_id": str(first), "name": "get_weather", "arguments": WEATHER}},
        {
            "call": {"call_id": str(second), "name": "set_fan_level", "arguments": {"level": 3}},
            "depends_on": [str(first)],
            "condition": {"kind": "weather_condition", "source_call_id": str(first), "operator": "eq", "value": "rain"},
        },
        {"call": {"call_id": str(third), "name": "get_vehicle_state", "arguments": {}}},
    ]}


@pytest.mark.parametrize(("condition", "fault", "statuses", "overall"), [
    ("rain", False, ["succeeded", "succeeded", "succeeded"], "success"),
    ("clear", False, ["succeeded", "condition_false", "succeeded"], "success"),
    ("unknown", False, ["succeeded", "dependency_failed", "succeeded"], "success"),
    ("rain", True, ["failed", "dependency_failed", "dependency_failed"], "failed"),
])
def test_typed_conditions_and_dependency_failure_execute_only_observed_branches(condition, fault, statuses, overall):
    async def scenario():
        vehicle = VehicleDouble()
        vehicle.weather = vehicle.weather.model_copy(update={"condition": type(vehicle.weather.condition)(condition)})
        model = ScriptedCompletion(assistant((PLAN_FUNCTION, conditional())), assistant(content="反馈完成"))
        runtime = make_runtime(model, vehicle, TOOLS)
        turn = await runtime.run(chat(), Principal(), fault=ToolFailureFault(kind="tool_failure", tool_id="get_weather") if fault else None)
        response = turn.response
        assert [item.status for item in response.execution.outcomes] == statuses
        assert response.status == overall
        assert len(vehicle.calls) == statuses.count("succeeded")
        assert len(model.calls) == 2
        assert model.calls[1][0][-1].role == "tool"
        actual = json.loads(model.calls[1][0][-1].content)
        assert [item["status"] for item in actual] == statuses

    asyncio.run(scenario())


def test_feedback_drives_followup_and_model_only_sees_exposed_schema():
    async def scenario():
        def after_weather(messages, tools):
            assert json.loads(messages[-1].content)[0]["result"]["condition"] == "rain"
            advertised = next(tool for tool in tools if tool.tool_id == PLAN_FUNCTION)
            assert "set_window" not in json.dumps(advertised.parameters_schema)
            return assistant(("set_fan_level", {"level": 3}))

        vehicle = VehicleDouble()
        model = ScriptedCompletion(assistant(("get_weather", WEATHER)), after_weather, assistant(content="结果已收到"))
        turn = await make_runtime(model, vehicle, TOOLS).run(chat(), Principal())
        assert [step.call.name for step in turn.response.execution.plan.steps] == ["get_weather", "set_fan_level"]
        assert turn.evidence.usage().llm_calls == 3 and vehicle.current.fan_level == 3

    asyncio.run(scenario())


@pytest.mark.parametrize("problem", ["denied", "unknown"])
def test_terminal_step_preserves_prior_result_and_never_retries_write(problem):
    async def scenario():
        vehicle = VehicleDouble()
        vehicle.race = problem == "denied"
        if problem == "unknown":
            original = vehicle.execute

            async def fail_write(call, profile):
                if call.proposal.name == "set_fan_level":
                    vehicle.error = True
                return await original(call, profile)
            vehicle.execute = fail_write
        else:
            # Permission denial is used here to isolate the read from the denied write.
            vehicle.race = False
        model = ScriptedCompletion(assistant((PLAN_FUNCTION, conditional())), assistant(("set_fan_level", {"level": 5})))
        permissions = Principal().permissions if problem == "unknown" else frozenset({Permission.INFORMATION_READ})
        response = (await make_runtime(model, vehicle, TOOLS).run(chat(), Principal(permissions=permissions))).response
        assert response.status == "partial"
        assert response.execution.outcomes[0].status == "succeeded"
        assert response.execution.outcomes[-1].status == "dependency_failed"
        assert response.error.code == (ErrorCode.WRITE_OUTCOME_UNKNOWN if problem == "unknown" else ErrorCode.PERMISSION_DENIED)
        assert len(vehicle.calls) == (2 if problem == "unknown" else 1)
        assert model.calls[-1][1] == ()

    asyncio.run(scenario())


@pytest.mark.parametrize("invalid", ["unregistered", "budget", "dependency"])
def test_invalid_entire_plan_dispatches_nothing(invalid):
    async def scenario():
        vehicle = VehicleDouble()
        plan = conditional()
        budget = None
        if invalid == "unregistered":
            plan["steps"][2]["call"].update(name="set_window", arguments={"open_percent": 20})
        elif invalid == "budget":
            budget = ExecutionBudget(max_tool_calls=2, max_steps=2, deadline_ms=1000)
        else:
            plan["steps"][0]["depends_on"] = [plan["steps"][2]["call"]["call_id"]]
        runtime = make_runtime(ScriptedCompletion(assistant((PLAN_FUNCTION, plan))), vehicle, TOOLS, budget=budget)
        response = await runtime.query(chat())
        assert response.error.code == ErrorCode.INVALID_PLAN
        assert vehicle.calls == []

    asyncio.run(scenario())


def test_ambiguous_place_returns_clarification_and_publishes_typed_location_view():
    async def scenario():
        vehicle = VehicleDouble()
        vehicle.results["resolve_place"] = PlaceResolution.model_validate(fixture("travel_review")["ambiguous"])
        model = ScriptedCompletion(assistant(("resolve_place", {"query": {"kind": "poi", "text": "合成地点"}})), assistant())
        views = []
        runtime = make_runtime(model, vehicle, ("resolve_place",), publish=views.append)
        request = chat()
        response = await runtime.query(request)
        assert response.status == "clarify" and len(views[0].visible) == 2
        first = views[0].visible[0]
        assert first.entity_id == "place_dest" and "address" in first.properties
        foreign = request.model_copy(update={"request_id": uuid4(), "session_id": uuid4(), "ui": {
            "result_set_id": views[0].result_set_id, "view_id": views[0].view_id, "revision": views[0].revision,
            "entity_id": first.entity_id, "position": 1,
        }})
        foreign = type(request).model_validate(foreign.model_dump(warnings=False))
        denied = await runtime.query(foreign)
        assert denied.error.code == ErrorCode.UI_CONTEXT_INVALID and len(model.calls) == 2

    asyncio.run(scenario())


def test_pending_music_has_no_confirmation_even_if_model_claims_playback():
    async def scenario():
        vehicle = VehicleDouble()
        request = chat()
        data = fixture("music_review")["dispatch"]
        data["session_id"] = str(request.session_id)
        vehicle.results["control_music"] = MusicDispatch.model_validate(data)
        model = ScriptedCompletion(assistant(("control_music", {"action": "play"})), assistant(content="已经开始播放"))
        response = await make_runtime(model, vehicle, ("control_music",)).query(request)
        assert response.execution.outcomes[0].result.status == "pending"
        assert "等待播放器确认" in response.reply and "已经开始播放" not in response.reply

    asyncio.run(scenario())


def test_deadline_bounds_attempt_and_cannot_start_next_tool():
    async def scenario():
        vehicle = VehicleDouble()
        begun = []

        async def slow(call, profile):
            begun.append(call.proposal.name)
            await asyncio.sleep(5)

        vehicle.execute = slow
        runtime = make_runtime(ScriptedCompletion(assistant((PLAN_FUNCTION, conditional()))), vehicle, TOOLS,
                               budget=ExecutionBudget(max_steps=10, max_tool_calls=10, deadline_ms=150))
        turn = await runtime.run(chat(), Principal())
        assert begun == ["get_weather"]
        assert turn.latency_ms < 1500
        assert turn.response.execution.outcomes[0].attempted
        assert turn.response.execution.outcomes[-1].status == "dependency_failed"

    asyncio.run(scenario())


def test_ten_continuous_turns_keep_cross_domain_entities_and_exact_wire_usage(tmp_path):
    async def scenario():
        vehicle = VehicleDouble()
        vehicle.results["resolve_place"] = PlaceResolution.model_validate(fixture("travel_review")["resolved"])
        # First and ninth observations are followed by native tool feedback. Other turns send ordinary conversation.
        next_provider = [
            ("set_driver_temperature", {"temperature_c": 25}), None,
            ("resolve_place", {"query": {"kind": "poi", "text": "合成园区"}}), None,
            None, None, None, None, None, None, None,
            ("resolve_place", {"query": {"kind": "place_ref", "entity_id": "place_dest"}}), None,
        ]
        bodies = []

        def handler(request):
            body = json.loads(request.content)
            bodies.append(body)
            item = next_provider[len(bodies) - 1] if len(bodies) <= len(next_provider) else None
            out = {"role": "assistant", "content": "合成回复"}
            if item is not None:
                name, params = item
                out.update(content=None, tool_calls=[{"id": "call_" + uuid4().hex, "type": "function", "function": {
                    "name": name, "arguments": json.dumps(params, ensure_ascii=False),
                }}])
            return httpx.Response(200, json={"choices": [{"message": out}], "usage": {
                "prompt_tokens": 100 + len(bodies), "completion_tokens": 0,
            }})

        scripted_ports = make_runtime(ScriptedCompletion(), vehicle, ("set_driver_temperature", "resolve_place")).ports
        session = uuid4()
        profile = ExecutionProfile(mode="contest", domain_profile="step2_extension", model_backend="real",
                                   business_backend="fixture", map_tiles="synthetic")
        model = GatewaySettings("qwen", "synthetic", PROVIDER_ENDPOINTS["qwen"][0], "fake", retries=0)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            runtime = RuntimeV2(profile, CompletionGateway(model, OpenAICompatibleCompletion(model, client)),
                                ports=scripted_ports, ledger=MemoryUsageLedger(retain_synthetic_payloads=True))
            topics = ["主驾驶调温", "合成园区在哪", "我偏好轻音乐", "聊聊影音", "需要天气摘要", "看看路线概念",
                      "谈谈座椅", "聊聊阅读", "记住现在的会话", "还是之前那个园区"]
            turns = [await runtime.run(chat(query, session), Principal()) for query in topics]
            assert all(turn.response.status == "success" for turn in turns)
            tenth = turns[-1].evidence.usage()
            assert tenth.input_tokens == 225 and tenth.llm_calls == 2 and tenth.output_tokens == 0
            evidence = {
                "scope": "synthetic HTTP built into test; not a commercial provider response",
                "turn": 10, "requests": bodies[-2:], "usage": tenth.model_dump(mode="json"),
                "trace": [item.model_dump(mode="json") for item in turns[-1].evidence.trace],
            }
            (tmp_path / "s2-a-third-party-protocol-tenth-turn.json").write_text(
                json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
            )
            assert "place_dest" in tenth.attempts[0].messages[-1].content
            historical = json.loads(tenth.attempts[0].messages[-1].content)["context"]["operations"]
            assert historical[0]["source"] == "vehicle_history"
            assert historical[0]["before"] == {"version": 0, "value": 22}
            assert historical[0]["after"] == {"version": 1, "value": 25}
            assert "我偏好轻音乐" in "".join(message.content or "" for message in tenth.attempts[0].messages)
            assert vehicle.calls[-1].proposal.arguments.query.entity_id == "place_dest"
            saved = await runtime.context.read(session)
            assert len(saved.recent_turns) == 20 and saved.transitions[0].after.driver_temperature_c == 25
            assert saved.preferences[0].value == "轻音乐"
            relative = await runtime.run(chat("再调低2度", session), Principal())
            assert relative.evidence.usage().attempts == () and vehicle.current.driver_temperature_c == 23
            assert vehicle.calls[-1].expected_vehicle.version == 1
            absent = await runtime.run(chat("再调低2度"), Principal())
            assert absent.response.status == "clarify" and not absent.evidence.usage().attempts
            passenger = await runtime.run(chat("再调低2度", session), Principal(role=ActorRole.PASSENGER))
            assert passenger.response.status == "clarify"

    asyncio.run(scenario())


def test_isolated_model_failure_before_provider_records_zero_invocations():
    async def scenario():
        model = ScriptedCompletion()
        turn = await make_runtime(model).run(chat(), Principal(), fault=ModelTimeoutFault(kind="model_timeout"))
        assert turn.response.error.code == ErrorCode.MODEL_TIMEOUT
        assert turn.evidence.usage().llm_calls == 0 and model.calls == []

    asyncio.run(scenario())


def test_context_capacity_preserves_busy_session_and_separates_records():
    async def scenario():
        from backend.context.v2 import BusySessions
        manager = ContextV2(capacity=1)
        session = uuid4()
        async with manager.access(session):
            with pytest.raises(BusySessions):
                await manager.read(uuid4())
        assert (await manager.read(session)).session_id == session

    asyncio.run(scenario())


def test_v2_cutoff_returns_true_prefix_without_fabricated_attempt():
    async def scenario():
        vehicle = VehicleDouble()

        async def cannot_bind():
            raise TimeoutError

        vehicle.snapshot = cannot_bind
        model = ScriptedCompletion(assistant((PLAN_FUNCTION, conditional())))
        turn = await make_runtime(model, vehicle, TOOLS).run(chat(), Principal())
        assert [step.call.name for step in turn.response.execution.plan.steps] == ["get_weather"]
        assert len(turn.response.execution.outcomes) == len(vehicle.calls) == 1
        assert "未开始的操作未执行" in turn.response.reply

    asyncio.run(scenario())


def test_fixture_mode_does_not_accept_live_tool_provenance():
    async def scenario():
        from contracts.v2.core import Provenance

        vehicle = VehicleDouble()
        vehicle.weather = vehicle.weather.model_copy(update={"provenance": Provenance(
            provider="unapproved_live_data", source="live", observed_at=vehicle.weather.provenance.observed_at,
        )})
        model = ScriptedCompletion(assistant(("get_weather", WEATHER)), assistant())
        turn = await make_runtime(model, vehicle, ("get_weather",)).run(chat(), Principal())
        assert turn.response.status == "failed"
        assert turn.response.execution.outcomes[0].error.code == ErrorCode.TOOL_FAILURE

    asyncio.run(scenario())
