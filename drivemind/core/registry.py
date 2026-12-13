"""Tool registration shared by the planner and executor."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from drivemind.contracts import BASE_DOMAINS, Domain, ToolResult, Wire
from .state import ToolContext
from .policy import policy_for


@dataclass(frozen=True)
class Tool:
    name: str
    domain: Domain
    description: str
    parameters: type[Wire]
    run: Callable[[ToolContext, Wire], Awaitable[ToolResult]]

    @property
    def policy(self):
        return policy_for(self.name)

    def schema(self) -> dict:
        return {
            "name": self.name,
            "domain": self.domain.value,
            "description": self.description,
            "parameters": self.parameters.model_json_schema(),
        }


class Registry:
    def __init__(self, catalog: str):
        if catalog not in {"base3", "all10"}:
            raise ValueError("Unknown tool catalog.")
        self.domains = BASE_DOMAINS if catalog == "base3" else frozenset(Domain)
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Duplicate tool registration: {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        tool = self._tools.get(name)
        return tool if tool and tool.domain in self.domains else None

    def names(self, domains: set[Domain] | None = None) -> tuple[str, ...]:
        allowed = self.domains if domains is None else self.domains & domains
        return tuple(tool.name for tool in self._tools.values() if tool.domain in allowed)

    def schemas(self, domains: set[Domain] | None = None) -> list[dict]:
        return [self._tools[name].schema() for name in self.names(domains)]


class ToolFailure(Exception):
    """Safe machine-readable failure code, with no service data or credentials."""
