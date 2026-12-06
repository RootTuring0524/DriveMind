import asyncio

import pytest

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import ListItem, Mode, TurnRequest, ViewEntry
from drivemind.core.ui import resolve_reference


@pytest.fixture
def runtime(tmp_path):
    return create_runtime(Settings(mode=Mode.DEV, ledger_path=tmp_path / "ledger.jsonl"))


@pytest.mark.parametrize("query", [
    "如果上海下雨，播放音乐",
    "查上海天气，如果下雨，打开除湿",
    "假如北京下雨，放歌",
    "若广州下雨，把音量设为40",
])
def test_unparsed_weather_antecedent_cannot_run_actions_unconditionally(runtime, query):
    turn = asyncio.run(runtime.turn(TurnRequest(query=query)))
    assert turn.status == "clarify"
    assert not turn.actual_calls and not turn.operations
    assert turn.vehicle.revision == 0


@pytest.mark.parametrize("query", ["温度调到26度？", "音量设为40?", "查杭州天气，然后开启通风？"])
def test_bare_vehicle_question_requires_confirmation(runtime, query):
    turn = asyncio.run(runtime.turn(TurnRequest(query=query)))
    assert turn.status == "clarify" and "请明确" in turn.reply
    assert not turn.operations and turn.vehicle.revision == 0


@pytest.mark.parametrize("query", ["请把温度调到26度？", "能不能帮我把温度调到26度？"])
def test_explicit_request_with_question_mark_remains_fast(runtime, query):
    turn = asyncio.run(runtime.turn(TurnRequest(query=query)))
    assert turn.path == "fast" and turn.status == "success"
    assert turn.vehicle.temperature_c == 26 and turn.usage.model_attempts == 0


def test_history_reports_committed_relative_and_undo_values_for_the_actual_speaker(runtime):
    async def scenario():
        first = await runtime.turn(TurnRequest(query="温度调到23度"))

        async def turn(query, speaker="driver"):
            return await runtime.turn(TurnRequest(query=query, speaker=speaker, session_id=first.session_id))

        relative = await turn("再高两度")
        assert relative.path == "fast" and relative.usage.model_attempts == 0
        assert relative.vehicle.temperature_c == 25
        after_relative = await turn("刚才温度调到多少度")
        assert after_relative.reply == "主驾那次操作后，主驾温度是25度。"

        await turn("温度调到20度", "passenger")
        as_passenger = await turn("我之前把主驾驶的空调温度调到多少度", "passenger")
        assert as_passenger.reply == "副驾那次操作后，主驾温度是20度。"
        undone = await turn("撤销刚才的操作", "passenger")
        assert undone.vehicle.temperature_c == 25 and undone.usage.model_attempts == 0
        after_undo = await turn("我之前把温度调到多少度", "passenger")
        assert after_undo.reply == "副驾那次操作后，主驾温度是25度。"
        assert not after_undo.operations

    asyncio.run(scenario())


def test_inline_nearest_reference_takes_precedence_over_selected_item():
    entries = [
        ViewEntry(id=entry_id, label=entry_id, source="mock", item=ListItem(
            id=entry_id, kind="item", label=entry_id, source="mock", provider="fixture",
            attributes={"distance_m": distance},
        ))
        for entry_id, distance in (("selected", 400), ("nearest", 120))
    ]
    target = resolve_reference("把最近的那个作为目的地", entries, "selected")
    assert target.id == "nearest"
    assert resolve_reference("把那个作为目的地", entries, "selected").id == "selected"
    assert resolve_reference("最近天气怎么样", entries, "selected") is None
