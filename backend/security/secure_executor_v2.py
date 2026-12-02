"""Guard for the v2 contract. v1 and v2 share one authoritative simulator."""
import asyncio
from collections.abc import Iterator
from math import isfinite
from uuid import UUID

from pydantic import BaseModel, TypeAdapter, ValidationError

from backend.services.errors import ServiceError
from backend.services.maps import AMAP_PROVIDER, FIXTURE_PROVIDER
from backend.simulator.state_store import Simulator
from backend.tools.registry_v2 import Step2Registry
from backend.tools.vehicle_v2 import propose_vehicle_state, vehicle_result, verify_vehicle_state
from contracts.v2.core import DomainId, ErrorCode, ErrorDetail, EvaluationSandbox, ExecutionProfile, Provenance, RunMode
from contracts.v2.music import MusicControlRequest, MusicDispatch, MusicStateResult
from contracts.v2.places import LocationContext
from contracts.v2.results import BusinessResult
from contracts.v2.schemas import ToolFailureFault
from contracts.v2.tools import (
    AuthorizedCall, ExecutionPlan, ExecutionReport, PlanStep, RelativeTemperatureArguments, SideEffect,
    ToolDenied, ToolFailed, ToolOutcome, ToolSpec, ToolSucceeded,
)
from contracts.v2.vehicle import VehicleSnapshot

_RESULT = TypeAdapter(BusinessResult)
_POLICY_ERRORS = {ErrorCode.PERMISSION_DENIED, ErrorCode.CONFIRMATION_REQUIRED, ErrorCode.STATE_VERSION_CONFLICT}


def _denied(call_id: UUID, code: ErrorCode, message: str | None = None) -> ToolDenied:
    return ToolDenied(
        status="denied", attempted=False, call_id=call_id,
        error=ErrorDetail(code=code, message=message or ServiceError(code).message),
    )


def _failed(call_id: UUID, code: ErrorCode) -> ToolFailed:
    effect = "unknown" if code == ErrorCode.WRITE_OUTCOME_UNKNOWN else "none"
    return ToolFailed(
        status="failed", attempted=True, call_id=call_id, write_effect=effect,
        error=ErrorDetail(code=code, message=ServiceError(code).message),
    )


def _provenances(value: object) -> Iterator[Provenance]:
    if isinstance(value, Provenance):
        yield value
    elif isinstance(value, BaseModel):
        for key in type(value).model_fields:
            yield from _provenances(getattr(value, key))
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _provenances(item)


def _success(call: AuthorizedCall, result: BusinessResult, source: str, provider: str | None = None) -> ToolSucceeded:
    result = _RESULT.validate_python(_RESULT.dump_python(result, warnings="error"))
    sources = tuple(_provenances(result))
    if (not sources and not isinstance(result, MusicStateResult)) or any(
        entry.source != source or (provider is not None and entry.provider != provider) for entry in sources
    ):
        raise ServiceError(ErrorCode.TOOL_FAILURE)
    outcome = ToolSucceeded(status="succeeded", attempted=True, call_id=call.proposal.call_id, result=result)
    # Check the same catalog-specific result invariants as the Runtime, inside the vehicle lock before commit.
    ExecutionReport(plan=ExecutionPlan(steps=(PlanStep(call=call.proposal),)), outcomes=(outcome,))
    return outcome


class DriveGuardV2:
    """Execute one authorized proposal against trusted per-session and server configuration."""

    def __init__(
        self, simulator: Simulator, registry: Step2Registry, *,
        profile: ExecutionProfile, session_id: UUID, location: LocationContext | None = None,
        sandbox: EvaluationSandbox | None = None, fault: ToolFailureFault | None = None,
        timeout_seconds: float = 8.0,
    ) -> None:
        if sandbox is not None and (not simulator.testing or sandbox.session_id != session_id):
            raise ValueError("Sandbox must be a server-provisioned testing simulator for this session")
        if fault is not None and (
            not isinstance(fault, ToolFailureFault) or sandbox is None or profile.mode == RunMode.LIVE
            or registry.get(fault.tool_id, profile) is None
        ):
            raise ValueError("Tool fault injection requires an enabled tool in a non-live sandbox")
        if not isfinite(timeout_seconds) or not 0 < timeout_seconds <= 60:
            raise ValueError("Invalid tool deadline")
        self._profile = ExecutionProfile.model_validate(profile.model_dump())
        simulator.bind_v2_scope(self._profile.mode, sandbox)
        self._simulator = simulator
        self._registry = registry
        self._session_id = session_id
        self._location = location
        self._fault = fault
        self._timeout = timeout_seconds

    async def execute(self, call: AuthorizedCall, profile: ExecutionProfile) -> ToolOutcome:
        proposal = call.proposal
        call_id = proposal.call_id
        if profile != self._profile:
            return _denied(call_id, ErrorCode.PERMISSION_DENIED)
        spec = self._registry.get(proposal.name, self._profile)
        if spec is None or spec.required_permission not in call.permissions:
            return _denied(call_id, ErrorCode.PERMISSION_DENIED)

        if isinstance(proposal.arguments, RelativeTemperatureArguments) and call.expected_vehicle is None:
            return _denied(call_id, ErrorCode.STATE_VERSION_CONFLICT)

        try:
            call = AuthorizedCall.model_validate(call.model_dump(warnings="error"))
        except (ValidationError, ValueError, TypeError):
            return _denied(call_id, ErrorCode.PERMISSION_DENIED)

        try:
            async with asyncio.timeout(self._timeout):
                if spec.domain_id == DomainId.VEHICLE:
                    return await self._vehicle(call, spec)
                if self._is_fault(call):
                    return _failed(call_id, ErrorCode.TOOL_FAILURE)
                if spec.domain_id == DomainId.ENTERTAINMENT:
                    return await self._music(call)
                return await self._travel(call)
        except ServiceError as exc:
            if exc.code in _POLICY_ERRORS:
                return _denied(call_id, exc.code)
            if exc.code == ErrorCode.WRITE_OUTCOME_UNKNOWN and spec.side_effect not in {
                SideEffect.VEHICLE_WRITE, SideEffect.MEDIA_CONTROL,
            }:
                return _failed(call_id, ErrorCode.TOOL_FAILURE)
            return _failed(call_id, exc.code)
        except TimeoutError:
            # A timed-out media dispatch may have reached the player. Never repeat it.
            code = ErrorCode.WRITE_OUTCOME_UNKNOWN if spec.side_effect == SideEffect.MEDIA_CONTROL else ErrorCode.PROVIDER_TIMEOUT
            return _failed(call_id, code)
        except Exception:
            code = ErrorCode.WRITE_OUTCOME_UNKNOWN if spec.side_effect == SideEffect.MEDIA_CONTROL else ErrorCode.TOOL_FAILURE
            return _failed(call_id, code)

    def _is_fault(self, call: AuthorizedCall) -> bool:
        return self._fault is not None and self._fault.tool_id == call.proposal.name

    async def _vehicle(self, call: AuthorizedCall, spec: ToolSpec) -> ToolOutcome:
        proposal = call.proposal
        outcome: ToolOutcome | None = None

        def transition(before: VehicleSnapshot) -> VehicleSnapshot | None:
            nonlocal outcome
            if spec.required_permission not in call.permissions:
                outcome = _denied(proposal.call_id, ErrorCode.PERMISSION_DENIED)
                return None
            if spec.side_effect == SideEffect.VEHICLE_WRITE and before.speed_kph > 0:
                outcome = _denied(proposal.call_id, ErrorCode.PERMISSION_DENIED, "仅可在模拟车辆静止时修改状态。")
                return None
            if call.expected_vehicle is not None and before.cursor != call.expected_vehicle:
                outcome = _denied(proposal.call_id, ErrorCode.STATE_VERSION_CONFLICT)
                return None
            if self._is_fault(call):
                outcome = _failed(proposal.call_id, ErrorCode.TOOL_FAILURE)
                return None
            try:
                candidate = propose_vehicle_state(proposal, before.model_copy(deep=True))
            except ValidationError:
                outcome = _failed(proposal.call_id, ErrorCode.INVALID_ARGUMENTS)
                return None
            if not verify_vehicle_state(proposal, before, candidate):
                outcome = _failed(proposal.call_id, ErrorCode.TOOL_FAILURE)
                return None
            outcome = _success(call, vehicle_result(candidate), "simulator")
            return candidate if spec.side_effect == SideEffect.VEHICLE_WRITE else None

        await self._simulator._transaction_v2(transition, call_id=proposal.call_id, tool_id=proposal.name)
        assert outcome is not None
        return outcome

    async def _travel(self, call: AuthorizedCall) -> ToolSucceeded:
        travel = self._registry.travel
        live = self._profile.mode == RunMode.LIVE
        grant = self._registry.amap_grant if live else None
        if travel is None or not travel.available(self._profile, grant):
            raise ServiceError(ErrorCode.PERMISSION_DENIED)
        result = await travel.execute(
            call, self._profile, grant, session_id=self._session_id, location=self._location,
        )
        return _success(call, result, "live" if live else "fixture", AMAP_PROVIDER if live else FIXTURE_PROVIDER)

    async def _music(self, call: AuthorizedCall) -> ToolSucceeded:
        music = self._registry.music(self._profile)
        if music is None:
            raise ServiceError(ErrorCode.PERMISSION_DENIED)
        proposal = call.proposal
        match proposal.name:
            case "find_songs":
                result = await music.search_songs(proposal.arguments)
            case "find_playlists":
                result = await music.search_playlists(proposal.arguments)
            case "preview_song":
                result = await music.preview_song(proposal.arguments)
            case "get_music_state":
                result = MusicStateResult(kind="music_state", state=await music.state(self._session_id))
            case "control_music":
                result = await music.dispatch(MusicControlRequest(
                    request_id=proposal.call_id, session_id=self._session_id, command=proposal.arguments,
                ))
            case _:
                raise ServiceError(ErrorCode.PERMISSION_DENIED)
        try:
            if isinstance(result, (MusicDispatch, MusicStateResult)):
                session_id = result.session_id if isinstance(result, MusicDispatch) else result.state.session_id
                if session_id != self._session_id:
                    raise ValueError("Music result belongs to another session")
            source = "local" if self._profile.mode == RunMode.LIVE else "fixture"
            return _success(call, result, source)
        except Exception:
            code = ErrorCode.WRITE_OUTCOME_UNKNOWN if proposal.name == "control_music" else ErrorCode.TOOL_FAILURE
            raise ServiceError(code) from None
