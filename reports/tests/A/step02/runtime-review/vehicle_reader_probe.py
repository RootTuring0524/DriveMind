import asyncio
import importlib.util
import json
import sys
from uuid import uuid4

from backend.agent.runtime_v2 import Principal
from backend.agent import scheduling_v2 as current
from backend.providers.v2 import TurnEvidence
from contracts.v2.tools import ExecutionPlan
from tests.v2_support import VehicleDouble, dev


async def main():
    spec = importlib.util.spec_from_file_location("schedule_before", sys.argv[1])
    before = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = before
    spec.loader.exec_module(before)
    for name, scheduler in [("reviewed-head", before), ("fixed-tree", current)]:
        vehicle = VehicleDouble()
        started = vehicle.current.version
        plan = ExecutionPlan.model_validate({"steps": [{"call": {
            "call_id": uuid4(), "name": "set_fan_level", "arguments": {"level": 3},
        }}]})
        result = await scheduler.schedule(
            plan, scheduler.ExecutionBindings(vehicle), dev(), permissions=Principal().permissions,
            deadline=asyncio.get_running_loop().time() + 1, session_id=uuid4(), evidence=TurnEvidence(uuid4()),
        )
        data = {
            "tree": name, "scope": "synthetic simulator and no reader",
            "guard_calls": len(vehicle.calls), "before_version": started, "after_version": vehicle.current.version,
            "status": result.outcomes[0].status, "attempted": result.outcomes[0].attempted,
            "submitted_expected_vehicle": repr(vehicle.calls[0].expected_vehicle) if vehicle.calls else "not submitted",
        }
        print(json.dumps(data))
        assert data["guard_calls"] == int(name == "reviewed-head")
        assert data["after_version"] - started == int(name == "reviewed-head")


asyncio.run(main())
