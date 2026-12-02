"""Synthetic connectivity probe. Invoked explicitly by an operator with a project API key."""

import asyncio
import json
from uuid import uuid4

import httpx

from backend.bootstrap_v2 import RuntimeConfigV2
from backend.providers.v2 import CompletionGateway, OpenAICompatibleCompletion, ProviderFailure, TurnEvidence
from contracts.v2.core import RunMode
from contracts.v2.usage import ModelMessage


async def check() -> int:
    try:
        config = RuntimeConfigV2.from_environment()
    except ValueError:
        print("未执行商业探测。请检查 DRIVEMIND_V2_MODE、V2_MODEL_PROVIDER、MODEL_NAME 和 MODEL_API_KEY。")
        return 2
    if config.profile.mode == RunMode.DEV:
        print("未执行商业探测。请显式选择 contest 或 live。")
        return 2
    evidence = TurnEvidence(uuid4())
    async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as client:
        gateway = CompletionGateway(config.model, OpenAICompatibleCompletion(config.model, client))
        error = None
        try:
            await gateway.complete(
                (ModelMessage(role="user", content="这是合成连通性探测。请回复 DriveMind。"),), (), evidence, 15.0,
            )
        except ProviderFailure as exc:
            error = exc.code.value
    usage = evidence.usage()
    print(json.dumps({
        "provider": config.model.provider, "model": config.model.model, "error": error, "llm_calls": usage.llm_calls,
        "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens, "usage_complete": usage.usage_complete,
    }, ensure_ascii=False))
    return int(error is not None)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(check()))
