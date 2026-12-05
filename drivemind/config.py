"""Application settings. Secrets are read only by server adapters."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from pydantic import SecretStr

from .contracts import Mode

ROOT = Path(__file__).resolve().parent.parent
PRODUCT_MODE = Mode.LIVE
PRODUCT_CATALOG = "all10"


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
    timeout_s: float = 8.0

    @classmethod
    def from_env(cls, mode: Mode | None = None) -> "Settings":
        """Load product defaults, honoring explicit process or .env overrides."""
        load_dotenv(ROOT / ".env")
        catalog = os.getenv("DRIVEMIND_CATALOG", PRODUCT_CATALOG)
        if catalog not in {"base3", "all10"}:
            raise ValueError("DRIVEMIND_CATALOG must be base3 or all10.")
        return cls(
            mode=mode if mode is not None else Mode(os.getenv("DRIVEMIND_MODE", PRODUCT_MODE.value)),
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
        )

    def redactions(self) -> tuple[str, ...]:
        values = (
            self.deepseek_key, self.amap_web_key, self.amap_js_key, self.amap_js_security_code, self.dashscope_key,
        )
        return tuple(value.get_secret_value() for value in values if value.get_secret_value())
