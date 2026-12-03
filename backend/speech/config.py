"""Speech credentials stay in server-side configuration and never select a fallback on failure."""

import os

import httpx

from backend.speech.dashscope import CosyVoiceSynthesizer, ParaformerTranscriber
from backend.speech.provider import OpenAITranscriber


def speech_providers(client: httpx.AsyncClient):
    asr = os.getenv("SPEECH_ASR_PROVIDER") or ("openai" if os.getenv("SPEECH_OPENAI_API_KEY") else "disabled")
    tts = os.getenv("SPEECH_TTS_PROVIDER", "local")
    asr_key = os.getenv("SPEECH_ASR_API_KEY", "")
    tts_key = os.getenv("SPEECH_TTS_API_KEY", "")
    if asr == "disabled":
        transcriber = None
    elif asr == "openai":
        transcriber = OpenAITranscriber(
            client, asr_key or os.getenv("SPEECH_OPENAI_API_KEY", ""),
            os.getenv("SPEECH_ASR_MODEL") or os.getenv("SPEECH_OPENAI_MODEL", "gpt-4o-mini-transcribe"),
        )
    elif asr == "dashscope":
        transcriber = ParaformerTranscriber(asr_key, os.getenv("SPEECH_ASR_MODEL") or "paraformer-realtime-v2")
    else:
        raise ValueError("Unknown SPEECH_ASR_PROVIDER.")

    if tts in {"local", "disabled"}:
        synthesizer = None
    elif tts == "dashscope":
        synthesizer = CosyVoiceSynthesizer(
            tts_key, os.getenv("SPEECH_TTS_MODEL") or "cosyvoice-v2", os.getenv("SPEECH_TTS_VOICE") or "longxiaochun_v2",
        )
    else:
        raise ValueError("Unknown SPEECH_TTS_PROVIDER.")
    return transcriber, synthesizer
