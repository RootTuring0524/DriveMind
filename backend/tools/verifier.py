from datetime import timedelta

from pydantic import BaseModel

from backend.tools.base import ToolDefinition
from contracts.schemas import VehicleState


def verify_result(tool: ToolDefinition, before: VehicleState, after: VehicleState, arguments: BaseModel) -> bool:
    if not tool.expected_fields:
        return before == after and before.timestamp.isoformat() == after.timestamp.isoformat()

    metadata = {"version", "timestamp"}
    expected = before.model_dump(exclude=metadata)
    expected.update({field: getattr(arguments, argument) for field, argument in tool.expected_fields})
    return (
        after.version == before.version + 1
        and after.timestamp >= before.timestamp
        and after.timestamp.utcoffset() == timedelta(0)
        and after.model_dump(exclude=metadata) == expected
    )
