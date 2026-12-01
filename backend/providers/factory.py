import httpx

from backend.providers.adapters.mock import MockProvider
from backend.providers.adapters.openai_compatible import OpenAICompatibleProvider
from backend.providers.config import ModelConfig
from backend.providers.gateway import ModelGateway
from contracts.enums import ModelMode
from contracts.interfaces import ModelProvider


def create_gateway(config: ModelConfig, client: httpx.AsyncClient) -> ModelGateway:
    provider: ModelProvider
    if config.mode == ModelMode.MOCK:
        provider = MockProvider(config.name)
    else:
        provider = OpenAICompatibleProvider(config, client)
    return ModelGateway(config, provider)
