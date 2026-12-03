"""Compose the Step 2 Runtime, Guard, simulator and business ports."""
from contextlib import asynccontextmanager

import httpx

from backend.agent.runtime_v2 import RuntimePorts
from backend.agent.scheduling_v2 import ExecutionBindings
from backend.api.v2_ports import SandboxInstance, V2Ports
from backend.bootstrap_v2 import RuntimeConfigV2, initialize_v2
from backend.security.secure_executor_v2 import DriveGuardV2
from backend.services.errors import ServiceError
from backend.services.maps import TravelServices
from backend.services.music import MusicService
from backend.services.music_catalog import SyntheticMusicProvider
from backend.simulator.state_store import Simulator
from backend.tools.registry_v2 import Step2Registry
from contracts.v2.core import ErrorCode, RunMode, ServiceGrant


def assembly_ports(
    config: RuntimeConfigV2, *, speech=None, authorize=None, travel: TravelServices | None = None,
    amap_grant: ServiceGrant | None = None, isolated_evaluation: bool = False,
):
    @asynccontextmanager
    async def ports(legacy, profile):
        def services(vehicle, sandbox=None):
            music = MusicService(SyntheticMusicProvider()) if profile.mode != RunMode.LIVE else None
            registry = Step2Registry(
                travel=travel if sandbox is None and travel is not None else TravelServices(),
                amap_grant=amap_grant,
                fixture_music=music if profile.mode == RunMode.DEV else None,
                contest_music=music if profile.mode == RunMode.CONTEST else None,
            )

            def bind(session, location):
                executor = DriveGuardV2(
                    vehicle, registry, profile=profile, session_id=session, location=location, sandbox=sandbox,
                )
                return ExecutionBindings(executor, vehicle)

            return RuntimePorts(registry, bind), music

        vehicle = legacy.simulator
        runtime, music = services(vehicle)

        async def asset(session, asset_id):
            try:
                clip = await music.asset(session, asset_id)
            except ServiceError as exc:
                if exc.code in {ErrorCode.PERMISSION_DENIED, ErrorCode.NOT_FOUND}:
                    return None
                raise
            return clip.asset.mime_type, clip.content

        async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as model_http:
            async def allocate(sandbox, initial):
                isolated = Simulator(testing=True)
                if initial is not None:
                    await isolated.reset_v2_for_test(initial)
                scoped_runtime, _ = services(isolated, sandbox)
                instance = initialize_v2(config, model_http, ports=V2Ports(runtime=scoped_runtime))
                return SandboxInstance(runtime=instance.runtime, vehicle=isolated)

            yield V2Ports(runtime=runtime, vehicle=vehicle, vehicle_updates=vehicle.subscribe_v2,
                          music=music, music_asset=asset if music else None,
                          sandbox_factory=allocate if profile.mode != RunMode.LIVE else None,
                          speech=speech, authorize=authorize, isolated_evaluation=isolated_evaluation)

    return ports
