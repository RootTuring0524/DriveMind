from dataclasses import dataclass

import httpx

from backend.agent.runtime import AgentRuntime
from backend.context.manager import RequestContext
from backend.observability.trace import TraceBuffer
from backend.providers.config import ModelConfig
from backend.providers.factory import create_gateway
from backend.providers.gateway import ModelGateway
from backend.security.secure_executor import DriveGuard
from backend.simulator.state_store import Simulator
from backend.tools.registry import Registry


@dataclass(frozen=True)
class Services:
    simulator: Simulator
    registry: Registry
    gateway: ModelGateway
    traces: TraceBuffer
    runtime: AgentRuntime


def initialize(config: ModelConfig, client: httpx.AsyncClient, *, testing: bool = False) -> Services:
    simulator = Simulator(testing=testing)
    registry = Registry()
    gateway = create_gateway(config, client)
    traces = TraceBuffer()
    executor = DriveGuard(registry, simulator._transaction)
    # DriveGuard checks the bound state version in the same simulator transaction as the write.
    runtime = AgentRuntime(
        RequestContext(), gateway, registry, executor, traces, vehicle=simulator, relative_execution_enabled=True,
    )
    return Services(simulator, registry, gateway, traces, runtime)
