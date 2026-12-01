import asyncio
from uuid import uuid4

from backend.agent.runtime import AgentRuntime
from backend.context.manager import RequestContext
from backend.context.session_memory import SessionMemory
from backend.observability.trace import TraceBuffer
from backend.providers.adapters.mock import MockProvider
from backend.tools.registry import Registry
from contracts.enums import Decision, Permission, RequestStatus
from contracts.errors import ErrorDetail
from contracts.schemas import AgentRequest, SecurityDecision, ToolResult, UIContext, VehicleState


class VersionAwareTestExecutor:
    """Test double for B3, used only to exercise A's argument and version binding."""

    def __init__(self):
        self.state = VehicleState()
        self.calls = []
        self.lock = asyncio.Lock()
        self.reads_before_writes = None
        self.both_reads = asyncio.Event()

    async def read(self):
        snapshot = self.state
        if self.reads_before_writes is not None:
            self.reads_before_writes += 1
            if self.reads_before_writes == 2:
                self.both_reads.set()
            await self.both_reads.wait()
        return snapshot

    async def execute(self, call, permissions):
        self.calls.append(call)
        target = "passenger" if call.name == "set_passenger_temperature" else "driver"
        async with self.lock:
            version = self.state.version
            temperature = call.arguments["temperature_c"]
            error = None
            if call.expected_state_version is not None and call.expected_state_version != version:
                error = ErrorDetail(code="stale_state_version", message="状态版本已变化")
            elif temperature < 16 or temperature > 30:
                error = ErrorDetail(code="invalid_arguments", message="温度超出范围")
            else:
                self.state = self.state.model_copy(update={f"{target}_temperature_c": temperature, "version": version + 1})
            return ToolResult(
                call_id=call.call_id, name=call.name, success=error is None, error=error,
                state=self.state if error is None else None,
                decision=SecurityDecision(decision=Decision.DENY if error else Decision.ALLOW,
                                          code=error.code if error else "allowed", state_version=version),
            )


class StubToolRegistry:
    def list(self):
        specs = Registry().list()
        driver = next(spec for spec in specs if spec.name == "set_driver_temperature")
        return specs + [driver.model_copy(update={"name": "set_passenger_temperature"})]


def context_runtime(executor, clock=lambda: 0.0):
    traces = TraceBuffer()
    runtime = AgentRuntime(RequestContext(), MockProvider("test-mock"), StubToolRegistry(), executor, traces,
                           sessions=SessionMemory(clock=clock), vehicle=executor, relative_execution_enabled=True)
    return runtime, traces


async def chat(runtime, session, message, ui=None):
    return await runtime.handle(AgentRequest(session_id=session, message=message, ui_context=ui),
                                frozenset({Permission.CONTROL}))


def test_relative_uses_authoritative_current_temperature_and_does_not_trace_a_model_call():
    async def exercise():
        executor = VersionAwareTestExecutor()
        runtime, traces = context_runtime(executor)
        session = uuid4()
        assert (await chat(runtime, session, "将主驾驶空调调到25度")).success
        # A different session changes the shared authoritative simulator before the reference is used.
        assert (await chat(runtime, uuid4(), "将主驾驶空调调到27度")).success
        response = await chat(runtime, session, "再低两度")
        assert response.success and executor.state.driver_temperature_c == 25
        assert executor.calls[-1].arguments == {"temperature_c": 25}
        assert executor.calls[-1].expected_state_version == 2
        events = [event for event in traces.for_session(session) if event.request_id == response.request_id]
        assert [event.stage for event in events] == ["tool", "request"]
        assert all(event.model_name == "drivemind-relative" and event.prompt_tokens is None for event in events)
        assert (await chat(runtime, session, "再高2度")).success
        assert executor.state.driver_temperature_c == 27

    asyncio.run(exercise())


def test_missing_conflicting_stale_and_ambiguous_memory_clarify_without_writes():
    async def exercise():
        now = 0
        executor = VersionAwareTestExecutor()
        runtime, _ = context_runtime(executor, clock=lambda: now)
        session = uuid4()
        assert (await chat(runtime, session, "再低两度")).status == RequestStatus.CLARIFY
        assert (await chat(runtime, session, "将主驾驶空调调到25度")).success
        assert (await chat(runtime, uuid4(), "再低两度")).status == RequestStatus.CLARIFY
        passenger = UIContext(screen="cockpit", selected_entity="passenger_temperature")
        assert (await chat(runtime, session, "再低两度", passenger)).status == RequestStatus.CLARIFY
        now = 1800
        assert (await chat(runtime, session, "再低两度")).status == RequestStatus.CLARIFY
        assert (await chat(runtime, session, "将主驾驶空调调到25度，并将副驾驶空调调到24度")).success
        assert (await chat(runtime, session, "再低两度")).status == RequestStatus.CLARIFY
        assert len(executor.calls) == 3

    asyncio.run(exercise())


def test_failed_temperature_command_does_not_overwrite_last_success_and_mixed_input_does_not_execute():
    async def exercise():
        executor = VersionAwareTestExecutor()
        runtime, _ = context_runtime(executor)
        session = uuid4()
        assert (await chat(runtime, session, "将主驾驶空调调到25度")).success
        assert (await chat(runtime, session, "将副驾驶空调调到100度")).status == RequestStatus.FAILED
        mixed = await chat(runtime, session, "再低两度，并将主驾驶空调调到24度")
        assert mixed.error.code == "unsupported_relative_command" and len(executor.calls) == 2
        assert (await chat(runtime, session, "再低两度")).success
        assert executor.state.driver_temperature_c == 23 and executor.state.passenger_temperature_c == 22
        version = executor.state.version
        assert (await chat(runtime, session, "再低10度")).error.code == "invalid_arguments"
        assert executor.calls[-1].arguments == {"temperature_c": 13}
        assert executor.calls[-1].expected_state_version == version == executor.state.version
        assert (await chat(runtime, session, "再高一百度")).status == RequestStatus.CLARIFY

    asyncio.run(exercise())


def test_different_sessions_reading_same_version_do_not_retry_stale_writes():
    async def exercise():
        executor = VersionAwareTestExecutor()
        runtime, _ = context_runtime(executor)
        executor.reads_before_writes = 0
        ui = UIContext(screen="cockpit", selected_entity="driver_temperature")
        first, second = await asyncio.wait_for(asyncio.gather(
            chat(runtime, uuid4(), "再低两度", ui),
            chat(runtime, uuid4(), "再低两度", ui),
        ), timeout=2)
        assert sum(response.success for response in (first, second)) == 1
        assert next(response.error.code for response in (first, second) if not response.success) == "stale_state_version"
        assert [call.expected_state_version for call in executor.calls] == [0, 0]
        assert executor.state.version == 1 and executor.state.driver_temperature_c == 20

    asyncio.run(exercise())


def test_single_session_serializes_relative_reads_and_commits():
    async def exercise():
        executor = VersionAwareTestExecutor()
        runtime, _ = context_runtime(executor)
        session = uuid4()
        ui = UIContext(screen="cockpit", selected_entity="driver_temperature")
        results = await asyncio.gather(chat(runtime, session, "再高一度", ui), chat(runtime, session, "再高一度", ui))
        assert all(response.success for response in results)
        assert [call.expected_state_version for call in executor.calls] == [0, 1]
        assert executor.state.version == 2 and executor.state.driver_temperature_c == 24

    asyncio.run(exercise())
