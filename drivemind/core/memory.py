"""Bounded, session-local recall of user statements and verified execution."""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import get_args

from drivemind.contracts import ControlField, Operation, Outcome, TurnRequest

RECENT_LIMIT = 3
RECALL_LIMIT = 3
MEMORY_LIMIT = 128
SPEAKER = re.compile(r"(?:副驾|主驾)(?!(?:驶)?\s*(?:的\s*)?(?:空调|温度|座椅))(?:驶)?|乘客|司机")
TOPICS = {
    "temperature": ("温度", "几度", "空调", "冷", "暖", "调高", "调低"),
    "volume": ("音量", "声音"),
    "climate": ("除湿", "通风", "换风", "空调"),
    "weather": ("天气", "下雨", "下雪", "气温"),
    "music": ("音乐", "歌手", "歌曲", "播放", "唱"),
    "location": ("目的地", "去哪里", "去哪", "哪儿", "导航", "地点", "路线", "那里"),
    "preference": ("喜欢", "偏好", "爱听", "习惯"),
}
TOOL_TOPICS = {
    "temperature_set": "temperature", "volume_set": "volume", "climate_mode": "climate",
    "weather_lookup": "weather", "music_playback": "music",
}
REMEMBER = re.compile(r"记得|记住|喜欢|偏好|爱听|习惯|目的地|想去|要去")
EARLIEST = re.compile(r"最初|一开始|第一次")
RECALL = re.compile(r"记得|记不记得|还记得|之前|先前|最初|一开始|第一次|刚才|上次|说过|提过|是谁")
STATE_FIELDS = {
    "temperature": "temperature_c", "volume": "volume", "climate": "climate", "music": "playing",
}
CABIN_FIELDS = tuple(field for field in get_args(ControlField) if field.startswith("cabin."))
SEGMENT = re.compile(r"[\u4e00-\u9fff]+|[a-zA-Z0-9_-]+")


def topic_set(text: str) -> frozenset[str]:
    return frozenset(topic for topic, words in TOPICS.items() if any(word in text for word in words))


def speaker_filter(query: str) -> str | None:
    matches = {("passenger" if text.startswith("副") or text == "乘客" else "driver")
               for text in SPEAKER.findall(query)}
    return matches.pop() if len(matches) == 1 else None


def terms(text: str) -> set[str]:
    return {part[i:i + 2] for part in SEGMENT.findall(text.lower()) for i in range(len(part) - 1)}


@dataclass(frozen=True)
class MemoryTurn:
    number: int
    speaker: str
    query: str
    reply: str
    evidence: tuple[dict, ...]
    topics: frozenset[str]
    statement: bool

    def payload(self) -> dict:
        return {"turn": self.number, "speaker": self.speaker, "query": self.query,
                "verified_results": list(self.evidence)}


def remember(number: int, request: TurnRequest, query: str, reply: str,
             outcomes: tuple[Outcome, ...], operations: tuple[Operation, ...], clean_data: Callable[[dict], dict]) -> MemoryTurn:
    evidence = []
    topics = set(topic_set(query))
    committed = {operation.step_id: operation for operation in operations}
    for outcome in outcomes:
        result = outcome.result
        if outcome.status != "succeeded" or result is None:
            continue
        if topic := TOOL_TOPICS.get(outcome.tool):
            topics.add(topic)
        fact = {
            "tool": outcome.tool, "title": result.title[:50], "text": result.text[:100],
            "source": result.source, "degraded": result.degraded,
        }
        if "city" in outcome.arguments:
            fact["city"] = str(outcome.arguments["city"])[:30]
        if result.data is not None:
            fact["items"] = [{"id": item.id, "kind": item.kind, "label": item.label[:60], "source": item.source}
                             for item in result.data.items[:2]]
        if operation := committed.get(outcome.step_id):
            changes = {}
            for topic, field in STATE_FIELDS.items():
                before, after = getattr(operation.before, field), getattr(operation.after, field)
                if before != after:
                    topics.add(topic)
                    changes[field] = {"before": before, "after": after}
            for field in CABIN_FIELDS:
                before, after = operation.before.control_value(field), operation.after.control_value(field)
                if before != after:
                    topic = "temperature" if field.endswith("temperature_c") else "climate"
                    topics.add(topic)
                    changes[field] = {"before": before, "after": after}
            if changes:
                fact["changes"] = changes
        evidence.append(clean_data(fact))
    return MemoryTurn(number, request.speaker, query[:220], reply[:140], tuple(evidence[:4]),
                      frozenset(topics), bool(REMEMBER.search(query) and not RECALL.search(query)))


def recall(history: Iterable[MemoryTurn], query: str, speaker: str) -> tuple[list[dict], list[dict]]:
    history = list(history)
    recent = history[-RECENT_LIMIT:]
    topics = topic_set(query)
    words = terms(query)
    subject = speaker_filter(query)
    if subject is None and "我" in query:
        subject = speaker

    def score(turn: MemoryTurn) -> tuple[int, int, int]:
        matches = len(topics & turn.topics)
        overlap = len(words & terms(turn.query))
        position = -turn.number if EARLIEST.search(query) else turn.number
        return matches * 5 + overlap + 3 * turn.statement, int(turn.speaker == speaker), position

    candidates = [turn for turn in history[:-RECENT_LIMIT]
                  if (subject is None or turn.speaker == subject)
                  and (turn.statement or turn.evidence)
                  and (topics & turn.topics or len(words & terms(turn.query)) >= 2
                       or (RECALL.search(query) and not topics))]
    older = sorted(candidates, key=score, reverse=True)[:RECALL_LIMIT]
    return [turn.payload() | {"reply": turn.reply} for turn in recent], [turn.payload() for turn in older]


def previous_weather(history: Iterable[MemoryTurn], speaker: str) -> dict | None:
    other_cities = {}
    for turn in reversed(list(history)):
        for fact in reversed(turn.evidence):
            if fact["tool"] != "weather_lookup" or not fact.get("city") or fact.get("degraded"):
                continue
            if turn.speaker == speaker:
                return fact
            other_cities.setdefault(fact["city"], fact)
    return next(iter(other_cities.values())) if len(other_cities) == 1 else None
