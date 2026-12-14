"""Per-session navigation candidate state for multi-route follow-ups.

The state lives on ``Session`` (not on the tool's isolated state) so a later
deterministic turn can compare and switch among the routes returned by the most
recent successful navigation call.  Route items themselves are immutable
contract objects; this module only holds references and the selected id.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from drivemind.contracts import Location, RouteItem, Source


@dataclass(frozen=True)
class NavigationState:
    origin_label: str
    destination_label: str
    origin: Location | None
    destination: Location | None
    candidates: tuple[RouteItem, ...]
    selected_id: str
    selected_index: int
    source: Source
    updated_at: datetime
    strategy: str | None = None

    def with_selected(self, index: int) -> "NavigationState":
        if not 0 <= index < len(self.candidates):
            raise IndexError("navigation candidate index out of range")
        return NavigationState(
            origin_label=self.origin_label,
            destination_label=self.destination_label,
            origin=self.origin,
            destination=self.destination,
            candidates=self.candidates,
            selected_id=self.candidates[index].id,
            selected_index=index,
            source=self.source,
            updated_at=self.updated_at,
            strategy=self.strategy,
        )
