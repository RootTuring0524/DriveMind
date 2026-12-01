from contracts.enums import Decision, Permission
from contracts.schemas import ToolSpec, VehicleState


def evaluate(tool: ToolSpec, permissions: frozenset[Permission], state: VehicleState) -> tuple[Decision, str]:
    if tool.required_permission not in permissions:
        return Decision.DENY, "permission_denied"
    if tool.requires_confirmation:
        return Decision.CONFIRM, "confirmation_unavailable"
    if tool.modifies_state and state.speed_kph > 0:
        return Decision.DENY, "vehicle_moving"
    return Decision.ALLOW, "allowed"
