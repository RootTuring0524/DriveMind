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
    def resolve(self, request: AgentRequest) -> UIContext | None: ...


class ToolRegistry(Protocol):
    def list(self) -> list[ToolSpec]: ...


class SecureExecutor(Protocol):
    async def execute(self, call: ToolCall, permissions: frozenset[Permission]) -> ToolResult: ...


class VehicleStateStore(Protocol):
    async def read(self) -> VehicleState: ...
