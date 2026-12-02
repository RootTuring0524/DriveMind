from datetime import datetime, timezone

from contracts.schemas import VehicleState, utc_now


def next_timestamp(state: VehicleState) -> datetime:
    return max(utc_now(), state.timestamp.astimezone(timezone.utc))
