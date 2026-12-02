"""Explicit loopback-only launcher for the isolated development cockpit."""
from contextlib import asynccontextmanager
import os

import httpx

from backend.bootstrap_v2 import RuntimeConfigV2
from backend.speech.asr import SpeechAdapter
from backend.speech.provider import OpenAITranscriber
from evaluation_adapter.adapter import workbench


def create_workbench():
    config = RuntimeConfigV2.from_environment()
    speech = SpeechAdapter(None)
    app = workbench(config, speech=speech.ingress())
    lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def with_speech(host):
        async with httpx.AsyncClient(follow_redirects=False) as client:
            if os.getenv("SPEECH_OPENAI_API_KEY"):
                speech.provider = OpenAITranscriber.from_environment(client)
            async with lifespan(host):
                yield

    app.router.lifespan_context = with_speech
    return app
