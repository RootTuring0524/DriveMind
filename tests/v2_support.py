"""Synthetic ports used by the A-suite. These do not represent B or C integration."""

import json
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from backend.agent.runtime_v2 import RuntimePorts, RuntimeV2
from backend.agent.scheduling_v2 import ExecutionBindings
from backend.observability.v2 import MemoryUsageLedger
from backend.providers.v2 import Completion, CompletionGateway, GatewaySettings
from contracts.v2.core import DomainProfile, ErrorCode, ErrorDetail, ExecutionProfile
from contracts.v2.results import VehicleResult, Weather
from contracts.v2.schemas import ChatRequest
from contracts.v2.tools import ToolDenied, ToolSpec, ToolSucceeded
from contracts.v2.usage import ModelMessage, ModelToolInvocation
from contracts.v2.vehicle import VehicleCursor, VehicleHistory, VehicleOperation, VehicleSnapshot

ROOT = Path(__file__).resolve().parents[1]


def fixture(name):
    return json.loads((ROOT / "contracts/fixtures/v2" / f"{name}.json").read_text(encoding="utf-8"))


def now():
    return datetime.now(timezone.utc)


def chat(query="你好", session_id=None):
    return ChatRequest(request_id=uuid4(), session_id=session_id or uuid4(), query=query, input_source="text")


def dev(domain=DomainProfile.STEP2_EXTENSION):
    return ExecutionProfile(
        mode="dev", domain_profile=domain, model_backend="mock", business_backend="fixture", map_tiles="synthetic",
    )


def assistant(*tools, content=None):
    return ModelMessage(
        role="assistant", content=content or ("收到。" if not tools else None),
        tool_calls=tuple(ModelToolInvocation(
            tool_id=name, tool_call_id="call_" + uuid4().hex, arguments=json.dumps(params, ensure_ascii=False),
        ) for name, params in tools),
    )


class ScriptedCompletion:
    def __init__(self, *steps):
        self.steps = deque(steps)
        self.calls = []

    async def complete(self, messages, tools, usage):
        self.calls.append((messages, tools))
        selected = self.steps.popleft()
        if callable(selected):
            selected = selected(messages, tools)
        usage.input_tokens = len(self.calls) + 20
        usage.output_tokens = 0
        return Completion(selected)


class Catalog:
    def __init__(self, names):
        data = json.loads((ROOT / "contracts/generated/v2/tool_catalog.json").read_text(encoding="utf-8"))
        self.specs = tuple(ToolSpec.model_validate(item) for item in data["tools"] if item["tool_id"] in names)

    def list(self, profile):
        return self.specs


class VehicleDouble:
    def __init__(self, initial=None):
        if initial is None:
            self.current = VehicleSnapshot.model_validate(fixture("vehicle_review")["initial"]["state"])
            self.current = self.current.model_copy(update={"stream_id": uuid4(), "timestamp": now()})
        else:
            self.current = VehicleSnapshot(**initial.model_dump(), stream_id=uuid4(), version=0, timestamp=now())
        self.calls = []
        self.operations = []
        self.weather = Weather.model_validate(fixture("typed_results")["weather"])
        self.race = False
        self.error = False
        self.results = {}

    async def snapshot(self):
        return self.current

    async def history(self, after: VehicleCursor, limit):
        operations = tuple(item for item in self.operations if item.before.version >= after.version)[:limit]
        last = operations[-1].after.cursor if operations else after
        return VehicleHistory(after=after, state=self.current, operations=operations,
                              next_after=last if last.version < self.current.version else None)

    async def execute(self, call, profile):
        tool = call.proposal
        self.calls.append(call)
        if self.error:
            raise RuntimeError("Synthetic adapter error")
        if self.race or (call.expected_vehicle is not None and call.expected_vehicle != self.current.cursor):
            return ToolDenied(status="denied", attempted=False, call_id=tool.call_id,
                              error=ErrorDetail(code=ErrorCode.STATE_VERSION_CONFLICT, message="synthetic race"))
        if tool.name in self.results:
            result = self.results[tool.name]
        elif tool.name == "get_weather":
            result = self.weather
        else:
            before = self.current
            if tool.name.startswith("set_"):
                args = tool.arguments.model_dump()
                if tool.name == "set_fan_level":
                    field = "fan_level"
                    value = args["level"]
                else:
                    field = tool.name.removeprefix("set_") + "_c"
                    value = args["temperature_c"] if "temperature_c" in args else getattr(before, field) + args["delta_c"]
                self.current = VehicleSnapshot.model_validate({
                    **before.model_dump(), field: value, "version": before.version + 1, "timestamp": now(),
                })
                self.operations.append(VehicleOperation(call_id=tool.call_id, tool_id=tool.name, before=before, after=self.current))
            result = VehicleResult(
                kind="vehicle", state=self.current, provenance={
                    "provider": "synthetic_vehicle", "observed_at": now(), "source": "simulator",
                },
            )
        return ToolSucceeded(status="succeeded", attempted=True, call_id=tool.call_id, result=result)


def make_runtime(model, vehicle=None, names=(), *, profile=None, budget=None, publish=None):
    ports = RuntimePorts(Catalog(names), lambda session, location: ExecutionBindings(vehicle, vehicle)) if vehicle else None
    return RuntimeV2(
        profile or dev(), CompletionGateway(GatewaySettings("mock", "fixture", retries=0), model),
        ports=ports, ledger=MemoryUsageLedger(retain_synthetic_payloads=True), budget=budget, publish=publish,
    )
