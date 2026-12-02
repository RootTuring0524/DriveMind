import os
from dataclasses import dataclass
from pathlib import Path

import httpx
from dotenv import load_dotenv

from backend.agent.runtime_v2 import RuntimeV2
from backend.api.v2_ports import EventHub, RuntimeEvaluation, V2Ports
from backend.providers.v2 import (
    CompletionGateway, CompletionProvider, GatewaySettings, MockCompletion, OpenAICompatibleCompletion,
)
from contracts.v2.core import DomainProfile, ExecutionProfile, RunMode


@dataclass(frozen=True, slots=True)
class RuntimeConfigV2:
    profile: ExecutionProfile
    model: GatewaySettings

    def __post_init__(self) -> None:
        if (self.profile.model_backend == "mock") != (self.model.provider == "mock"):
            raise ValueError("Model selection conflicts with the DriveMind v2 server mode.")
        if self.profile.domain_profile == DomainProfile.EXPANDED10:
            raise ValueError("Step 2 authorizes base3 and step2_extension only.")

    @classmethod
    def from_environment(cls) -> "RuntimeConfigV2":
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        mode = RunMode(os.getenv("DRIVEMIND_V2_MODE", "dev"))
        domain = DomainProfile(os.getenv("DRIVEMIND_V2_DOMAIN_PROFILE", "base3"))
        profile = ExecutionProfile(
            mode=mode, domain_profile=domain, model_backend="mock" if mode == RunMode.DEV else "real",
            business_backend="authorized" if mode == RunMode.LIVE else "fixture",
            map_tiles="authorized" if mode == RunMode.LIVE else "synthetic",
        )
        return cls(profile, GatewaySettings.from_environment(mode))


@dataclass(frozen=True, slots=True)
class ServicesV2:
    runtime: RuntimeV2
    ports: V2Ports
    events: EventHub
    evaluation: RuntimeEvaluation


def initialize_v2(
    config: RuntimeConfigV2, client: httpx.AsyncClient, *, ports: V2Ports | None = None,
    completion: CompletionProvider | None = None,
) -> ServicesV2:
    selected = ports if ports is not None else V2Ports()
    events = EventHub()
    provider = completion if completion is not None else (
        MockCompletion() if config.model.provider == "mock" else OpenAICompatibleCompletion(config.model, client)
    )
    runtime = RuntimeV2(config.profile, CompletionGateway(config.model, provider), ports=selected.runtime,
                        publish=events.publish_view)
    return ServicesV2(runtime, selected, events, RuntimeEvaluation(runtime, selected.sandbox_factory, selected.vehicle))
