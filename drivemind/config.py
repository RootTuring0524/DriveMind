"""Application settings. Secrets are read only by server adapters."""

import os
import ssl
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from dotenv import load_dotenv
from pydantic import SecretStr

from .contracts import Mode

ROOT = Path(__file__).resolve().parent.parent
PRODUCT_MODE = Mode.LIVE
PRODUCT_CATALOG = "all10"
MODE_TIMEOUTS = {Mode.LIVE: 60.0, Mode.DEV: 8.0, Mode.CONTEST: 8.0}


def secret(name: str) -> SecretStr:
    return SecretStr(os.getenv(name, ""))


@dataclass(frozen=True)
class Settings:
    mode: Mode = Mode.DEV
    catalog: str = "base3"
    ledger_path: Path = ROOT / ".drivemind" / "ledger.jsonl"
    deepseek_model: str = ""
    deepseek_key: SecretStr = SecretStr("")
    amap_web_key: SecretStr = SecretStr("")
    amap_js_key: SecretStr = SecretStr("")
    amap_js_security_code: SecretStr = SecretStr("")
    dashscope_key: SecretStr = SecretStr("")
    asr_model: str = ""
    tts_model: str = ""
    tts_voice: str = ""
    timeout_s: float | None = None
    deepseek_thinking: bool = False
    turn_timeout_s: float | None = None

    def __post_init__(self) -> None:
        timeout = MODE_TIMEOUTS[self.mode] if self.timeout_s is None else self.timeout_s
        if not isfinite(timeout) or timeout <= 0:
            raise ValueError("The mode timeout must be a finite positive number of seconds.")
        object.__setattr__(self, "timeout_s", timeout)
        total = timeout * 2 if self.turn_timeout_s is None else self.turn_timeout_s
        if not isfinite(total) or total <= 0:
            raise ValueError("The turn timeout must be a finite positive number of seconds.")
        object.__setattr__(self, "turn_timeout_s", total)

    @classmethod
    def from_env(cls, mode: Mode | None = None) -> "Settings":
        """Load product defaults, honoring explicit process or .env overrides."""
        load_dotenv(ROOT / ".env")
        catalog = os.getenv("DRIVEMIND_CATALOG", PRODUCT_CATALOG)
        if catalog not in {"base3", "all10"}:
            raise ValueError("DRIVEMIND_CATALOG must be base3 or all10.")
        mode = mode if mode is not None else Mode(os.getenv("DRIVEMIND_MODE", PRODUCT_MODE.value))
        timeout_var = f"DRIVEMIND_{mode.value.upper()}_TIMEOUT_S"
        try:
            timeout = float(os.getenv(timeout_var, str(MODE_TIMEOUTS[mode])))
            total = float(os.getenv(f"DRIVEMIND_{mode.value.upper()}_TURN_TIMEOUT_S", str(timeout * 2)))
        except ValueError:
            raise ValueError("Mode and turn timeouts must be numbers of seconds.") from None
        thinking = os.getenv("DEEPSEEK_THINKING", "disabled").strip().lower()
        if thinking not in {"enabled", "disabled"}:
            raise ValueError("DEEPSEEK_THINKING must be enabled or disabled.")
        if ca_file := os.getenv("SSL_CERT_FILE"):
            # HTTPX and OpenSSL-backed WebSockets read the same environment
            # setting. Validate the bundle before starting any provider calls.
            try:
                ssl.create_default_context(cafile=ca_file)
            except (OSError, ValueError):
                raise ValueError("SSL_CERT_FILE must point to a readable PEM CA bundle.") from None
        return cls(
            mode=mode,
            catalog=catalog,
            ledger_path=Path(os.getenv("DRIVEMIND_LEDGER", str(cls.ledger_path))),
            deepseek_model=os.getenv("DEEPSEEK_MODEL", "").strip(),
            deepseek_key=secret("DEEPSEEK_API_KEY"),
            amap_web_key=secret("AMAP_WEB_KEY"),
            amap_js_key=secret("AMAP_JS_KEY"),
            amap_js_security_code=secret("AMAP_JS_SECURITY_CODE"),
            dashscope_key=secret("DASHSCOPE_API_KEY"),
            asr_model=os.getenv("DASHSCOPE_ASR_MODEL", "").strip(),
            tts_model=os.getenv("DASHSCOPE_TTS_MODEL", "").strip(),
            tts_voice=os.getenv("DASHSCOPE_TTS_VOICE", "").strip(),
            timeout_s=timeout,
            turn_timeout_s=total,
            deepseek_thinking=thinking == "enabled",
        )

    def redactions(self) -> tuple[str, ...]:
        values = (
            self.deepseek_key, self.amap_web_key, self.amap_js_key, self.amap_js_security_code, self.dashscope_key,
        )
        return tuple(value.get_secret_value() for value in values if value.get_secret_value())
