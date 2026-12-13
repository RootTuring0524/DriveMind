"""Tool registration shared by the planner and executor."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from drivemind.contracts_v4 import ActionPolicy

from drivemind.contracts import BASE_DOMAINS, Domain, ToolResult, Wire
from .state import ToolContext
from .policy import WRITES, policy_for


@dataclass(frozen=True)
class WriteAccess:
    policy: ActionPolicy
    speakers: frozenset[Literal["driver", "passenger"]]
    parked_only: bool = True


@dataclass(frozen=True)
class Tool:
    name: str
    domain: Domain
    description: str
    parameters: type[Wire]
    run: Callable[[ToolContext, Wire], Awaitable[ToolResult]]

    write_access: WriteAccess | None = None
    scenario_read: bool = False
    fast_match: Callable[[str], Wire | None] | None = None

    @property
    def policy(self):
        return self.write_access.policy if self.write_access else policy_for(self.name)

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
        if access := tool.write_access:
            policy = access.policy
            if (tool.name in WRITES or policy.tool != tool.name or policy.permission != "explicit_request"
                    or policy.risk != "simulated_write" or not policy.fields
                    or (policy.scenario == "confirm_parked" and not access.parked_only) or not access.speakers
                    or not access.speakers <= {"driver", "passenger"}):
                raise ValueError("Invalid extension write policy")
        if tool.fast_match is not None and tool.write_access is None:
            raise ValueError("Fast extension requires an explicit write policy")
        if tool.scenario_read and tool.policy.risk != "read":
            raise ValueError("Scenario read tool must be read-only")
        self._tools[tool.name] = tool

    def fast_matches(self, text: str):
        for tool in self._tools.values():
            if tool.domain in self.domains and tool.fast_match and (match := tool.fast_match(text)) is not None:
                params = tool.parameters.model_validate(match.model_dump())
                yield tool.name, params.model_dump(mode="json", exclude_none=True)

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
