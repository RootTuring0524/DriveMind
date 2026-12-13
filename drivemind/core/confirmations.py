"""Interactive vehicle grants scoped to a server-held continuation."""
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from drivemind.contracts import (
    ConditionEvidence, Fault, Outcome, Plan, Step, TurnConfirmation, TurnRequest, ViewEntry,
)
from .language import may_offer_confirmation

if TYPE_CHECKING:
    from .state import Session

WAITING = {"confirmation_required", "awaiting_confirmation"}


@dataclass(frozen=True)
class Review:
    prompt: TurnConfirmation
    request: TurnRequest
    plan: Plan
    outcomes: tuple[Outcome, ...]
    fault: Fault | None
    ui_target: ViewEntry | None


def target_value(step: Step, session: "Session"):
    args = step.arguments
    vehicle = session.vehicle
    # Cabin controls live in the DSH service module; import lazily so the core
    # does not depend on service assembly at import time.  The same resolver is
    # used by the handler and by this preview, including relative values.
    try:
        from drivemind.services.vehicle_controls import (
            CABIN_TOOLS, FIELD_LABELS, impact_text, resolved_changes,
        )
    except ImportError:
        CABIN_TOOLS = frozenset()
    if step.tool in CABIN_TOOLS:
        from drivemind.core.registry import ToolFailure
        try:
            changes = resolved_changes(step.tool, args, vehicle)
        except ToolFailure:
            # A relative command with an unknown current value must be surfaced
            # explicitly, never converted into a guessed absolute target.
            raise
        except Exception:
            return None
        if not changes:
            return None
        canonical = ";".join(f"{field}={changes[field]}" for field in sorted(changes))
        return "cabin_control", canonical, "将模拟座舱设置为：" + impact_text(changes)
    if step.tool == "temperature_set":
        value = args.get("value")
        if value is None:
            value = vehicle.temperature_c + args["delta"]
        if 16 <= value <= 30:
            return "driver_temperature", value, f"将模拟主驾温度设为 {value}°C"
    if step.tool in {"volume_set", "volume_adjust"}:
        value = args["value"] if step.tool == "volume_set" else vehicle.volume + args["delta"]
        if 0 <= value <= 100:
            return "cabin_volume", value, f"将模拟座舱音量设为 {value}%"
    if step.tool == "climate_mode":
        modes = {"comfort": "舒适", "fan": "通风", "dry": "除湿"}
        return "cabin_climate", args["mode"], f"将模拟空调模式设为{modes[args['mode']]}"
    if step.tool == "music_playback":
        playing = args["action"] == "play"
        return "cabin_media", playing, "播放模拟音乐" if playing else "暂停模拟音乐"
    return None


class Proposal:
    """Build one review at the point all prerequisites have succeeded."""

    def __init__(self, request: TurnRequest, plan: Plan, session: "Session", turn_id: UUID, deadline: datetime,
                 fault: Fault | None, ui_target: ViewEntry | None):
        self.request, self.plan, self.session = request, plan, session
        self.turn_id, self.deadline = turn_id, deadline
        self.fault, self.ui_target = fault, ui_target
        self.prompt: TurnConfirmation | None = None

    def __call__(self, step: Step, prior: dict[str, Outcome]) -> str:
        if not may_offer_confirmation(self.request.query, step, self.plan):
            return "permission_denied"
        try:
            effect = target_value(step, self.session)
        except Exception as exc:
            code = getattr(exc, "code", None) or str(exc)
            if code in {"unknown_state", "temperature_out_of_range", "fan_out_of_range"}:
                return code
            return "invalid_arguments"
        if not effect:
            return "invalid_arguments"
        target, value, impact = effect
        condition = None
        deadline = self.deadline
        # Saved outcomes can be dependencies of later steps in the continuation.
        # A declared validity boundary must outlive every approval in this turn.
        for item in prior.values():
            provenance = item.result.provenance if item.result else None
            if provenance and provenance.valid_until:
                deadline = min(deadline, provenance.valid_until)
        if step.condition:
            upstream = prior[step.condition.step_id]
            weather = upstream.result
            condition = ConditionEvidence(condition=step.condition, city=upstream.arguments["city"],
                                          observed_weather=weather.weather, source=weather.source)
        if datetime.now(UTC) >= deadline:
            return "confirmation_expired"
        if len(self.session.pending) >= 16:
            return "confirmation_limit"
        self.prompt = TurnConfirmation(
            confirmation_id=uuid4(), session_id=self.request.session_id, turn_id=self.turn_id,
            speaker=self.request.speaker, step_id=step.id, tool=step.tool, target=target,
            arguments=step.arguments, final_value=value, impact=impact, requires=step.requires,
            vehicle_revision=self.session.vehicle.revision, expires_at=deadline, condition=condition,
        )
        return "confirmation_required"

    def remember(self, outcomes: tuple[Outcome, ...]):
        if self.prompt:
            review = Review(self.prompt, self.request, self.plan, outcomes, self.fault, self.ui_target)
            self.session.pending[self.prompt.confirmation_id] = review
        return self.prompt


def current_reviews(session: "Session", now: datetime) -> tuple[TurnConfirmation, ...]:
    return tuple(entry.prompt for entry in session.pending.values()
                 if entry.prompt.expires_at > now and entry.prompt.vehicle_revision == session.vehicle.revision)


def discard_inactive(session: "Session", now: datetime):
    session.pending = {item.confirmation_id: session.pending[item.confirmation_id]
                       for item in current_reviews(session, now)}


def next_proposal(review: Review, session: "Session") -> Proposal:
    return Proposal(review.request, review.plan, session, review.prompt.turn_id,
                    review.prompt.expires_at, review.fault, review.ui_target)
