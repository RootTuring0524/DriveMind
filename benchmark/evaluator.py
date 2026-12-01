"""Compare observed application responses and vehicle state with dataset assertions."""
from contracts.enums import OutcomeStatus
from contracts.schemas import AgentResponse, TraceEvent, VehicleState

from benchmark.dataset_loader import Expectation

STATE_METADATA = {"version", "timestamp"}


def evaluate(
    expected: Expectation, response: AgentResponse, before: VehicleState,
    after: VehicleState, traces: list[TraceEvent],
) -> tuple[dict, list[str]]:
    before_fields = before.model_dump(mode="json", exclude=STATE_METADATA)
    after_fields = after.model_dump(mode="json", exclude=STATE_METADATA)
    changes = {field: value for field, value in after_fields.items() if value != before_fields[field]}
    steps = [
        {
            "call_id": str(step.call_id),
            "step_index": index,
            "tool_name": step.tool_name,
            "status": step.status,
            "attempted": step.status != OutcomeStatus.SKIPPED,
            "has_result": step.result is not None,
            "decision": step.result.decision.decision if step.result is not None else None,
            "error_code": step.error.code if step.error is not None else None,
        }
        for index, step in enumerate(response.outcomes)
    ]
    attempted = [step for step in steps if step["attempted"]]
    actual = {
        "status": response.status,
        "tools": [step["tool_name"] for step in attempted],
        "outcomes": [step.status for step in response.outcomes],
        "decisions": [step["decision"] for step in attempted],
        "error_code": response.error.code if response.error else None,
        "version_delta": after.version - before.version,
        "state": {field: after_fields[field] for field in expected.state},
    }
    failures = [
        f"{field}: expected {value!r}, received {actual[field]!r}"
        for field, value in expected.model_dump(mode="json").items()
        if value != actual[field]
    ]
    unexpected = changes.keys() - expected.state.keys()
    if unexpected:
        failures.append(f"unexpected state changes: {', '.join(sorted(unexpected))}")
    if expected.version_delta == 0 and before != after:
        failures.append("read or rejected operation modified the snapshot")
    tool_traces = [event for event in traces if event.stage == "tool"]
    expected_traces = [
        (step["call_id"], step["step_index"], step["tool_name"], step["decision"],
         step["status"] == OutcomeStatus.SUCCEEDED)
        for step in attempted
    ]
    actual_traces = [
        (str(event.call_id) if event.call_id is not None else None, event.step_index,
         event.tool_name, event.decision, event.success)
        for event in tool_traces
    ]
    if actual_traces != expected_traces:
        failures.append("tool traces do not match the attempted steps in execution order")
    if any(step.status == OutcomeStatus.SKIPPED and (step.result is not None or step.error is None
                                       or step.error.code != "prior_step_failed")
           for step in response.outcomes):
        failures.append("invalid skipped step")
    return {**actual, "steps": steps, "state_changes": changes}, failures
