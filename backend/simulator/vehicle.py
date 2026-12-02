from datetime import datetime, timezone

from contracts.schemas import VehicleState, utc_now
from contracts.v2.vehicle import VehicleSnapshot


def next_timestamp(state: VehicleState | VehicleSnapshot) -> datetime:
    return max(utc_now(), state.timestamp.astimezone(timezone.utc))
