from datetime import datetime, timezone
from uuid import uuid4

import pytest

from backend.agent.route_dialogue import prepare_route
from contracts.v2.context import ContextBudget, ContextSnapshot
from contracts.v2.schemas import ChatRequest


@pytest.mark.parametrize("query, source", [
    ("我想去合肥工业大学并把主驾温度调高一点", "text"),
    ("导航到合肥大学顺便查天气", "text"),
    ("导航到合肥大学，同时把温度调高", "edited_transcript"),
])
def test_compound_navigation_is_not_claimed_by_deterministic_route_handler(query, source):
    now = datetime.now(timezone.utc)
    sid = uuid4()
    snapshot = ContextSnapshot(
        session_id=sid, captured_at=now,
        budget=ContextBudget(max_records=30, ttl_seconds=300),
        recent_turns=(), facts=(), entities=(), tasks=(), transitions=(), preferences=(),
    )
    request = ChatRequest(
        request_id=uuid4(), session_id=sid, query=query, input_source=source,
        recording_id=uuid4() if source == "edited_transcript" else None,
    )
    assert prepare_route(request, snapshot, None, None, now) is None


def test_single_navigation_still_uses_route_handler():
    now = datetime.now(timezone.utc)
    sid = uuid4()
    snapshot = ContextSnapshot(
        session_id=sid, captured_at=now,
        budget=ContextBudget(max_records=30, ttl_seconds=300),
        recent_turns=(), facts=(), entities=(), tasks=(), transitions=(), preferences=(),
    )
    request = ChatRequest(
        request_id=uuid4(), session_id=sid, query="导航到合肥大学", input_source="text",
    )
    turn = prepare_route(request, snapshot, None, None, now)
    assert turn is not None and turn.search == "合肥大学"
