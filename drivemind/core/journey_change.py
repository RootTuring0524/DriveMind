"""An amendment is user intent; only a trusted, freshly evidenced plan can fulfill it."""
import re
from datetime import datetime

from drivemind.contracts import Location
from drivemind.contracts_v4 import JourneyEdit, JourneyPlan

from .language import blocked, clean

AMEND = re.compile(r"^(?:请)?(?:把|将)(?:刚才|之前|当前|这个|该)?(?:的)?行程"
                   r"(?:的)?(目的地|到达时间|最晚到达时间)(?:修改为|修改|改为|改|设为|设)(?:到|成)?[：:\s]*(.+)$")


def spoken_edit(query: str) -> tuple[str, str | datetime] | None:
    if blocked(query) or not (match := AMEND.fullmatch(clean(query))):
        return None
    field, value = match.groups()
    if value.startswith("为"):
        value = value[1:].strip()
    if field == "目的地":
        return ("destination_query", value) if 0 < len(value) <= 120 else None
    try:
        timestamp = datetime.fromisoformat(value)
        return ("arrive_by", timestamp) if timestamp.utcoffset() is not None else None
    except ValueError:
        return None


def fulfills(edit: JourneyEdit, plan: JourneyPlan, old: JourneyPlan, resolved: Location | None) -> bool:
    if plan.plan_id != old.plan_id or plan.arrive_by != (edit.arrive_by or old.arrive_by):
        return False
    needed = edit.required_stops if edit.required_stops is not None else old.required_stops
    if needed != plan.required_stops:
        return False
    stops = edit.stops if edit.stops is not None else old.stops

    def intent(stop):
        return (stop.stop_id, stop.place_id, stop.location.point, stop.dwell_s, stop.required,
                stop.arrive_by, stop.depart_by)
    if tuple(map(intent, plan.stops)) != tuple(map(intent, stops)):
        return False
    if edit.destination_query is not None and resolved is None:
        return False
    destination = edit.destination or (resolved if edit.destination_query is not None else None)
    if destination is None and old.selected_id is not None:
        geometry = next(c.route.geometry for c in old.candidates if c.route.id == old.selected_id)
        destination = Location(crs=geometry.crs, **geometry.points[-1].model_dump())
    if destination is not None:
        return bool(plan.candidates) and all(
            route.geometry.crs == destination.crs
            and abs(route.geometry.points[-1].latitude - destination.latitude) <= .001
            and abs(route.geometry.points[-1].longitude - destination.longitude) <= .001
            for candidate in plan.candidates for route in (candidate.route,))
    return True
