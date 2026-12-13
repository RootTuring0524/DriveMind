"""Closed set of read-only, structured references to completed steps."""
from datetime import UTC, datetime

from drivemind.contracts import Outcome, Step, ViewEntry

ITEM_TARGETS = {
    "navigation_route": "item_id", "parking_detail": "lot_id",
    "dining_detail": "restaurant_id", "energy_station_detail": "station_id",
}


def resolve_item(step: Step, outcomes: dict[str, Outcome]) -> ViewEntry | None:
    """Only explicitly required, unique place results can become domain context."""
    expression = step.arguments.get(ITEM_TARGETS.get(step.tool, "item_id"))
    if not isinstance(expression, dict) or set(expression) != {"$result"}:
        return None
    ref = expression["$result"]
    if (not isinstance(ref, dict) or set(ref) != {"step_id", "field"}
            or ref["field"] != "item_id" or ref["step_id"] not in step.requires or step.tool not in ITEM_TARGETS):
        return None
    prior = outcomes.get(ref["step_id"])
    if prior is None or prior.status != "succeeded":
        return None
    result = prior.result
    if not result or result.degraded or result.source not in {"real", "mock", "simulator"} or not result.data or len(result.data.items) != 1:
        return None
    item, = result.data.items
    if item.kind not in {"poi", "dining"} or item.source != result.source:
        return None
    now = datetime.now(UTC)
    # Only the current plan's direct, transient simulator outputs can have a
    # legacy source without timestamps. Provider facts need explicit evidence.
    if result.source == "real" and any(
            not p or p.provider != item.provider or p.observed_at is None or p.valid_until is None
            for p in (result.provenance, item.provenance)):
        return None
    for provenance in (result.provenance, item.provenance):
        if provenance is not None and (
            provenance.degraded or provenance.unknowns
            or (provenance.valid_until and now >= provenance.valid_until)
            or (provenance.observed_at and now < provenance.observed_at)
        ):
            return None
    return ViewEntry(id=f"{prior.step_id}.{item.id}", label=item.label, source=item.source, item=item)
