from typing import Protocol

from contracts.enums import ModelMode, Permission
from contracts.schemas import (
    AgentRequest, ModelRequest, ModelResponse, ToolCall, ToolResult, ToolSpec, UIContext, VehicleState,
)


class ModelProvider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def mode(self) -> ModelMode: ...

    async def generate(self, request: ModelRequest) -> ModelResponse: ...


class ContextManager(Protocol):
    """Resolve the legacy UI hint without expanding the public request or granting permissions."""

    def resolve(self, request: AgentRequest) -> UIContext | None: ...


class ToolRegistry(Protocol):
    """Expose public metadata; the simulator's executable bindings remain internal."""

    def list(self) -> list[ToolSpec]: ...


class SecureExecutor(Protocol):
    """Single entry point for each attempted tool call with server-established permissions."""

    async def execute(self, call: ToolCall, permissions: frozenset[Permission]) -> ToolResult: ...


class VehicleStateStore(Protocol):
    """Provide the authoritative snapshot without exposing a write capability."""

    async def read(self) -> VehicleState: ...
