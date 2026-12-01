import asyncio
from uuid import uuid4

from backend.providers.config import ModelConfig
from backend.providers.errors import ModelError
from contracts.interfaces import ModelProvider
from contracts.schemas import ModelRequest, ModelResponse


class ModelGateway:
    def __init__(self, config: ModelConfig, provider: ModelProvider) -> None:
        self.name = provider.name
        self.mode = provider.mode
        self._config = config
        self._provider = provider

    async def generate(self, request: ModelRequest) -> ModelResponse:
        for attempt in range(self._config.retries + 1):
            try:
                async with asyncio.timeout(self._config.timeout):
                    return await self._provider.generate(request)
            except TimeoutError:
                failure = ModelError("model_timeout", retryable=True)
            except ModelError as exc:
                failure = exc
            if not failure.retryable or attempt == self._config.retries:
                raise failure from None
            await asyncio.sleep(0.1 * (attempt + 1))
        raise AssertionError("retry loop exhausted")

    async def check_connectivity(self) -> ModelResponse:
        return await self.generate(ModelRequest(
            request_id=uuid4(), session_id=uuid4(), message="Connectivity check", tools=[],
        ))
