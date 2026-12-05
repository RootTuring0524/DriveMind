import asyncio
import json
from dataclasses import replace

import pytest

from drivemind.assembly import create_runtime
from drivemind.config import Settings
from drivemind.contracts import Fault, Mode, Plan, TurnRequest
from drivemind.services.model import MockPlanner


@pytest.fixture
def settings(tmp_path):
    return Settings(ledger_path=tmp_path / "s3-ledger.jsonl")


def test_recall_after_thirty_turns_keeps_speaker_values_and_verified_place(settings):
    async def scenario():
        runtime = create_runtime(settings)
        initial = await runtime.turn(TurnRequest(query="把主驾的空调定在二十四度"))

        async def turn(query, speaker="driver"):
            return await runtime.turn(TurnRequest(session_id=initial.session_id, query=query, speaker=speaker))

        await turn("我喜欢爵士乐")
        await turn("我喜欢民谣", "passenger")
        await turn("广州今天会下雨吗", "passenger")
        await turn("把音量调成三十五", "passenger")
        for i in range(25):
            result = await turn(f"记住这次行程的备忘编号是{i + 1}")
            assert result.reply == "这条信息会保留在本次会话里。"
            assert result.vehicle.temperature_c == 24

        expected = [
            ("司机之前喜欢什么音乐", "driver", "主驾之前说过：“我喜欢爵士乐”"),
            ("副驾之前喜欢什么音乐", "driver", "副驾之前说过：“我喜欢民谣”"),
            ("我之前喜欢什么", "passenger", "副驾之前说过：“我喜欢民谣”"),
            ("我之前喜欢什么", "driver", "主驾之前说过：“我喜欢爵士乐”"),
            ("主驾一开始设定的空调温度是多少", "passenger", "主驾那次操作后，主驾温度是24度。"),
            ("主驾之前调整前的空调温度是多少", "passenger", "主驾操作前，主驾温度是22度。"),
            ("副驾之前设定的音量是多少", "driver", "副驾那次操作后，音量是35%。"),
            ("是谁之前查过广州天气", "driver", "副驾之前说过：“广州今天会下雨吗”"),
        ]
        for query, speaker, answer in expected:
            result = await turn(query, speaker)
            assert result.reply == answer
            assert not result.actual_calls and not result.operations

        weather = await turn("再查一下那里的天气", "passenger")
        assert weather.actual_calls[0].arguments == {"city": "广州"}
        relative = await turn("温度再往上调两度")
        assert relative.vehicle.temperature_c == 26
        assert relative.usage.llm_calls == 0 and relative.usage.input_tokens == 0
        assert relative.operations[0].before.temperature_c == 24

    asyncio.run(scenario())
    ledger = [json.loads(line) for line in settings.ledger_path.read_text(encoding="utf-8").splitlines()]
    outbound = [attempt for row in ledger for attempt in row["model_attempts"]]
    payloads = [json.loads(attempt["messages"][-1]["content"]) for attempt in outbound]
    assert len(ledger) == 40
    assert all(len(payload["recent_turns"]) <= 3 and len(payload["recalled_turns"]) <= 3 for payload in payloads)
    assert all(not attempt["outbound"] and attempt["usage"] is None for attempt in outbound)
    assert next(turn for turn in payloads[-1]["recalled_turns"] if turn["turn"] == 4)["speaker"] == "passenger"


def test_memory_isolation_and_ledger_transaction(settings, monkeypatch):
    async def scenario():
        runtime = create_runtime(settings)
        first = await runtime.turn(TurnRequest(query="我喜欢爵士乐"))
        other = await runtime.turn(TurnRequest(query="还记得我之前喜欢什么"))
        assert "爵士" not in other.reply
        assert len(runtime.sessions[first.session_id].recent) == 1

        def broken(record):
            raise OSError("broken ledger fixture")

        monkeypatch.setattr(runtime.ledger, "append", broken)
        with pytest.raises(OSError):
            await runtime.turn(TurnRequest(session_id=first.session_id, query="把温度调到24度"))
        session = runtime.sessions[first.session_id]
        assert len(session.recent) == 1
        assert session.vehicle.temperature_c == 22
        assert not session.operations

    asyncio.run(scenario())


def test_fast_undo_redo_preserves_unrelated_changes_and_actor(settings):
    async def scenario():
        runtime = create_runtime(settings)
        first = await runtime.turn(TurnRequest(query="把温度调到24度"))

        async def turn(query, speaker="driver", fault=None):
            return await runtime.turn(TurnRequest(session_id=first.session_id, query=query, speaker=speaker), fault=fault)

        assert (await turn("再高两度")).vehicle.temperature_c == 26
        await turn("把音量设为45", "passenger")
        for query, temperature in [("撤销刚才的温度调整", 24), ("恢复之前的温度", 22),
                                   ("重做温度调整", 24), ("重做温度调整", 26)]:
            result = await turn(query)
            assert result.path == "fast" and result.usage.model_attempts == 0
            assert result.vehicle.temperature_c == temperature and result.vehicle.volume == 45
            assert result.operations[0].before.temperature_c != result.operations[0].after.temperature_c

        mismatch = await turn("撤销音量调整")
        assert mismatch.outcomes[0].code == "recovery_speaker_mismatch"
        assert not mismatch.operations
        fault = Fault(kind="tool_failure", tool="vehicle_recovery")
        failed = await turn("撤销音量调整", "passenger", fault)
        assert failed.vehicle.volume == 45 and not failed.operations
        assert (await turn("撤销音量调整", "passenger")).vehicle.volume == 30
        await turn("把音量设为22", "passenger")
        assert (await turn("重做音量调整", "passenger")).outcomes[0].code == "no_recoverable_operation"

    asyncio.run(scenario())


@pytest.mark.parametrize("query,field,value", [
    ("座舱感觉有点儿凉", "temperature_c", 23),
    ("车内不透气", "climate", "fan"),
    ("声音太大的话我会说的", "volume", 30),
])
def test_local_implicit_and_safe_ambiguity(settings, query, field, value):
    result = asyncio.run(create_runtime(settings).turn(TurnRequest(query=query)))
    assert getattr(result.vehicle, field) == value


@pytest.mark.parametrize("message,expected", [
    ("你想查哪个城市？", "你想查哪个城市？"),
    ("谢谢你，祝你一路顺风。", "谢谢你，祝你一路顺风。"),
    ("已经把温度调到了24度。", "请明确要操作的功能、城市或参数。"),
    ("操作成功，已完成。", "请明确要操作的功能、城市或参数。"),
])
def test_empty_plans_use_dialogue_without_claiming_execution(settings, message, expected):
    class Planner(MockPlanner):
        async def plan(self, messages, attempt):
            return Plan(message=message)

    runtime = create_runtime(replace(settings, mode=Mode.CONTEST), planner=Planner())
    result = asyncio.run(runtime.turn(TurnRequest(query="我刚上车")))
    assert result.reply == expected
    assert not result.actual_calls and result.vehicle.revision == 0
