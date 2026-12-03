"""Explicit loopback-only launcher for the isolated development cockpit."""
from contextlib import asynccontextmanager

import httpx

from backend.bootstrap_v2 import RuntimeConfigV2
from backend.speech.asr import SpeechAdapter
from backend.speech.config import speech_providers
from evaluation_adapter.adapter import workbench


def create_workbench():
    config = RuntimeConfigV2.from_environment()
    speech = SpeechAdapter(None)
    app = workbench(config, speech=speech.ingress())
    lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def with_speech(host):
        async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as client:
            speech.provider, speech.synthesizer = speech_providers(client)
            try:
                async with lifespan(host):
                    yield
            finally:
                await speech.close()

    app.router.lifespan_context = with_speech
    return app
