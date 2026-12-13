"""Server-owned write permissions. Never derive a grant from a planner's history."""
import json
from collections.abc import Callable
from typing import get_args

from drivemind.contracts import ControlField, Plan
from drivemind.contracts_v4 import ActionPolicy

WRITES = {
    "temperature_set": ("temperature_c",),
    "volume_set": ("volume",),
    "volume_adjust": ("volume",),
    "music_playback": ("playing",),
    "climate_mode": ("climate",),
    "vehicle_recovery": get_args(ControlField),
}


def policy_for(name: str) -> ActionPolicy:
    if name not in WRITES:
        return ActionPolicy(tool=name, risk="read", permission="read")
    return ActionPolicy(tool=name, fields=WRITES[name], risk="simulated_write",
                        permission="explicit_request",
                        scenario="confirm_parked" if name in {"temperature_set", "music_playback"} else "deny")


def write_signature(plan: Plan, is_write: Callable[[str], bool] = WRITES.__contains__) -> list:
    """Compare ordered effects including their transitive prerequisites, independent of step IDs."""
    prior = {}
    effects = []
    for step in plan.steps:
        condition = step.condition
        signature = (step.tool, json.dumps(step.arguments, sort_keys=True, allow_nan=False),
                     tuple(prior[key] for key in step.requires),
                     (prior[condition.step_id], condition.is_weather, condition.negate) if condition else None)
        prior[step.id] = signature
        if is_write(step.tool):
            effects.append(signature)
    return effects
