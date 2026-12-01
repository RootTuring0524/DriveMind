import os
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from dotenv import load_dotenv
from pydantic import TypeAdapter, ValidationError

from contracts.enums import ModelMode
from contracts.schemas import ModelName


@dataclass(frozen=True)
class ModelConfig:
    mode: ModelMode = ModelMode.MOCK
    name: str = "drivemind-mock"
    base_url: str = ""
    api_key: str = field(default="", repr=False)
    timeout: float = 5.0
    retries: int = 1

    @classmethod
    def from_environment(cls) -> "ModelConfig":
        load_dotenv(Path(__file__).resolve().parents[2] / ".env")
        try:
            mode = ModelMode(os.getenv("MODEL_ADAPTER", "mock"))
            timeout = float(os.getenv("MODEL_TIMEOUT_SECONDS", "5"))
            retries = int(os.getenv("MODEL_RETRIES", "1"))
            name = os.getenv("MODEL_NAME") or ("drivemind-mock" if mode == ModelMode.MOCK else "")
            TypeAdapter(ModelName).validate_python(name)
            if not 0 < timeout <= 60 or not 0 <= retries <= 2:
                raise ValueError
            if mode == ModelMode.MOCK:
                return cls(mode, name, timeout=timeout, retries=retries)
            base_url = httpx.URL(os.getenv("MODEL_BASE_URL", ""))
            api_key = os.getenv("MODEL_API_KEY", "")
            secure = base_url.scheme == "https" or (
                base_url.scheme == "http" and base_url.host in {"localhost", "127.0.0.1", "::1"}
            )
            if not secure or not base_url.host or base_url.userinfo or base_url.query or base_url.fragment:
                raise ValueError
            if not api_key:
                raise ValueError
            return cls(mode, name, str(base_url).rstrip("/"), api_key, timeout, retries)
        except (ValueError, ValidationError, httpx.InvalidURL):
            raise ValueError("Invalid model configuration; check MODEL_ADAPTER, MODEL_NAME, URL, key and limits.") from None
