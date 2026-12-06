import asyncio
import json

import pytest

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Mode, Outcome, Plan, ToolResult, TurnRequest
from drivemind.core.runtime import describe
from drivemind.services import fixtures
from drivemind.services.fixtures import mock_current_city
from drivemind.services.model import MockPlanner


class RecordingPlanner(MockPlanner):
    def __init__(self, answer=None):
        self.payloads = []
        self.answer = answer

    async def plan(self, messages, attempt):
        self.payloads.append(json.loads(messages[-1]["content"]))
        return self.answer or await super().plan(messages, attempt)


def make_runtime(tmp_path, mode=Mode.CONTEST, planner=None):
    return create_runtime(Settings(mode=mode, catalog="all10", ledger_path=tmp_path / f"{mode}.jsonl"),
                          planner=planner or MockPlanner())


def test_music_preference_and_compound_requests_keep_needed_schemas(tmp_path):
    planner = RecordingPlanner()
    runtime = make_runtime(tmp_path, planner=planner)

    async def scenario():
        await runtime.turn(TurnRequest(query="记住我喜欢古典作品，然后播放音乐"))
        await runtime.turn(TurnRequest(query="我偏好摇滚乐，然后查北京天气并播放音乐"))
        await runtime.turn(TurnRequest(query="查北京天气，然后看看下一步怎么办"))

    asyncio.run(scenario())
    assert {tool["domain"] for tool in planner.payloads[0]["tools"]} == {"music"}
    assert {tool["domain"] for tool in planner.payloads[1]["tools"]} == {"music", "weather"}
    assert len(planner.payloads[2]["tools"]) == len(runtime.registry.names())


def test_domain_guidance_distinguishes_cinema_and_direct_navigation(tmp_path):
    planner = RecordingPlanner()
    runtime = make_runtime(tmp_path, planner=planner)

    async def scenario():
        await runtime.turn(TurnRequest(query="看看广州今晚有哪些电影场次"))
        await runtime.turn(TurnRequest(query="规划去北京南站的路线"))

    asyncio.run(scenario())
    cinema, navigation = ({tool["name"]: tool for tool in p["tools"]} for p in planner.payloads)
    assert "没有影院、开场时间或排片信息" in cinema["cinema_movies"]["description"]
    assert "可省略 movie_id" in cinema["cinema_showtimes"]["description"]
    assert "无需先查 POI" in navigation["navigation_route"]["description"]
    assert "消解歧义" in navigation["navigation_poi"]["description"]


@pytest.mark.parametrize("query", ["喉咙很干", "我有点渴了", "嘴巴有点干"])
def test_thirst_uses_only_contest_mock_city(tmp_path, query):
    async def scenario():
        contest = await make_runtime(tmp_path).turn(TurnRequest(query=query))
        assert [call.tool for call in contest.actual_calls] == ["dining_search"]
        assert contest.actual_calls[0].arguments == {"city": mock_current_city(), "sort_by": "distance"}
        assert f"模拟当前位置（{mock_current_city()}）" in contest.reply
        assert contest.actual_calls[0].result.source == "mock"
        live = await make_runtime(tmp_path, Mode.LIVE).turn(TurnRequest(query=query))
        assert live.status == "clarify" and not live.actual_calls and "城市" in live.reply

    asyncio.run(scenario())


def test_mock_current_city_in_planning_context_never_reaches_live(tmp_path, monkeypatch):
    monkeypatch.setattr(fixtures, "CURRENT_CITY", "北京")
    async def scenario():
        for mode in (Mode.CONTEST, Mode.LIVE):
            planner = RecordingPlanner()
            await make_runtime(tmp_path, mode, planner).turn(TurnRequest(query="外面现在的天气如何"))
            expected = {"city": mock_current_city(), "source": "mock", "label": "模拟当前位置"}
            assert planner.payloads[0].get("current_location") == (expected if mode == Mode.CONTEST else None)

    asyncio.run(scenario())


def test_implicit_noise_requires_playback_or_volume_context(tmp_path):
    runtime = make_runtime(tmp_path)

    async def scenario():
        first = await runtime.turn(TurnRequest(query="太吵了"))
        assert first.status == "clarify" and not first.operations
        cabin = await runtime.turn(TurnRequest(query="车里太吵了", session_id=first.session_id))
        assert cabin.status == "clarify" and not cabin.operations
        await runtime.turn(TurnRequest(query="播放音乐", session_id=first.session_id))
        question = await runtime.turn(TurnRequest(query="太吵了？", session_id=first.session_id))
        assert question.status == "clarify" and not question.operations
        playing = await runtime.turn(TurnRequest(query="有点吵", session_id=first.session_id))
        assert playing.vehicle.volume == 25 and playing.vehicle.playing
        assert playing.actual_calls[0].arguments == {"delta": -5}
        low = await runtime.turn(TurnRequest(query="音量设为2"))
        followup = await runtime.turn(TurnRequest(query="还是太吵了", session_id=low.session_id))
        assert followup.vehicle.volume == 0 and followup.actual_calls[0].arguments == {"delta": -2}
        other = await runtime.turn(TurnRequest(query="太吵了", speaker="passenger", session_id=low.session_id))
        assert other.status == "clarify" and not other.operations

    asyncio.run(scenario())


def test_history_uses_latest_same_speaker_and_keeps_true_ambiguity(tmp_path):
    runtime = make_runtime(tmp_path)

    async def scenario():
        first = await runtime.turn(TurnRequest(query="查上海天气", speaker="passenger"))

        async def turn(query, speaker="driver"):
            return await runtime.turn(TurnRequest(query=query, speaker=speaker, session_id=first.session_id))

        await turn("查北京天气", "passenger")
        ambiguous = await turn("再查一下那边的天气")
        assert ambiguous.status == "clarify" and not ambiguous.actual_calls
        await turn("查北京天气")
        await turn("查广州天气")
        await turn("查询杭州天气", "passenger")
        recalled = await turn("我刚才查的是哪里的天气")
        assert recalled.status == "success" and "广州" in recalled.reply and not recalled.actual_calls
        refreshed = await turn("看看那边的天气")
        assert refreshed.actual_calls[0].arguments == {"city": "广州"}
        assert refreshed.usage.llm_calls == 0

    asyncio.run(scenario())


def test_explicit_answer_is_distinct_from_a_clarification(tmp_path):
    async def scenario():
        for message, kind, expected in (
            ("先前你喜欢民谣。", "answer", "success"),
            ("你是说昨晚那次吗？", "clarification", "clarify"),
            ("能确认一下吗？", "answer", "clarify"),
        ):
            planner = RecordingPlanner(Plan(message=message, message_kind=kind))
            result = await make_runtime(tmp_path, planner=planner).turn(TurnRequest(query="先前那次呢"))
            assert result.status == expected and not result.actual_calls

    asyncio.run(scenario())


def test_long_list_speech_summarizes_without_changing_display():
    result = ToolResult(source="mock", title="检索结果", text="项目详情与属性。" * 50, data={"items": [
        {"id": str(idx), "kind": "item", "label": f"选项{idx}", "source": "mock", "provider": "fixture"}
        for idx in range(5)
    ]})
    outcome = Outcome(step_id="s1", tool="music_search", arguments={}, status="succeeded", result=result)
    _, reply, speech = describe((outcome,), None)
    assert result.text in reply and len(result.data.items) == 5
    assert "共5项" in speech and "选项0、选项1" in speech and "请看屏幕" in speech
    assert len(speech) < 90
