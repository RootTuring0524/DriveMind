from contracts.schemas import AgentRequest, UIContext


class RequestContext:
    def resolve(self, request: AgentRequest) -> UIContext | None:
        return request.ui_context
