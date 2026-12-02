from pydantic import BaseModel

from backend.simulator.vehicle import next_timestamp
from backend.tools.base import ToolDefinition
from contracts.schemas import VehicleState


def propose_update(state: VehicleState, **changes: object) -> VehicleState:
    return VehicleState.model_validate({
        **state.model_dump(), **changes, "version": state.version + 1, "timestamp": next_timestamp(state),
    })


def proposed_state(tool: ToolDefinition, state: VehicleState, arguments: BaseModel) -> VehicleState:
    # A handler receives detached inputs and has no simulator or transaction reference.
    candidate = tool.handler(state.model_copy(deep=True), arguments.model_copy(deep=True))
    if type(candidate) is not VehicleState:
        raise ValueError("Tool must return a vehicle state")
    # Pydantic copies can bypass validation. Only a newly validated snapshot can be committed.
    return VehicleState.model_validate(candidate.model_dump(warnings="error"), strict=True)
