"""Offline V4 trip-planning tests: explicit departure, stay and windows."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

from drivemind.config import Settings
from drivemind.contracts import Mode
from drivemind.core.state import Session, ToolContext
from drivemind.services.amap import Amap
from drivemind.services.trip import TripPlanV2, trip_plan


def run(args: TripPlanV2):
    settings = Settings(mode=Mode.DEV, catalog="all10")
    session = Session(managed=True)
    context = ToolContext(session, uuid4(), "s1", "trip_plan", "driver")
    return asyncio.run(trip_plan(context, args, settings, Amap(settings)))


def test_user_departure_time_and_stay_are_honoured():
    depart = datetime(2026, 12, 13, 10, 30, tzinfo=timezone(timedelta(hours=8)))
    result = run(TripPlanV2(destination="镜湖景区", depart_at=depart,
                          stay_minutes=(15, 20, 25, 30)))
    assert result.source == "mock" and result.data is not None
    items = list(result.data.items)
    assert len(items) == 4
    arrivals = [item.attributes["arrive_time"] for item in items]
    assert all(value >= "10:30" for value in arrivals)
    assert [item.attributes["stay_min"] for item in items] == [15, 20, 25, 30]
    assert "10:30" in result.text


def test_relative_clock_is_labelled_and_not_hardcoded_0900():
    result = run(TripPlanV2(destination="镜湖景区"))
    assert result.data is not None
    assert "未指定出发时间" in result.text
    assert "09:00" not in result.text


def test_time_window_conflict_is_explicit_without_fake_itinerary():
    depart = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
    arrive = depart + timedelta(minutes=1)
    result = run(TripPlanV2(destination="镜湖景区", depart_at=depart, arrive_by=arrive))
    assert result.degraded is True
    assert result.detail == "time_window_infeasible"
    assert result.data is None or result.data.items == ()
    assert "超过用户时间窗" in result.text


def test_days_still_group_stops_and_remain_deterministic():
    first = run(TripPlanV2(destination="镜湖景区", days=2))
    second = run(TripPlanV2(destination="镜湖景区", days=2))
    assert first.text == second.text
    assert first.data is not None
    assert {item.attributes["day"] for item in first.data.items} == {1, 2}
