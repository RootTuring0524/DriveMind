from contracts.schemas import ModelResponse


def validate_proposal(proposal: ModelResponse) -> ModelResponse:
    if not isinstance(proposal, ModelResponse):
        raise ValueError("Invalid model response")
    validated = ModelResponse.model_validate(proposal.model_dump(warnings="error"))
    if any(call.expected_state_version is not None for call in validated.plan.calls):
        raise ValueError("Only the runtime binds a state version")
    return validated
