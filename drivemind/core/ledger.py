"""Append complete redacted turn evidence as one JSONL record."""

import json
import os
import re
import threading
from datetime import UTC, datetime
from pathlib import Path

PRIVATE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b|(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)")
TOKEN = re.compile(r"(?i)\b(?:bearer\s+[\w.-]+|sk-[A-Za-z0-9_-]{8,})\b")


class Redactor:
    def __init__(self, secrets: tuple[str, ...]):
        self.secrets = tuple(sorted(secrets, key=len, reverse=True))

    def text(self, value: str) -> str:
        for secret in self.secrets:
            value = value.replace(secret, "[已脱敏]")
        value = PRIVATE.sub("[已脱敏]", value)
        return TOKEN.sub("[已脱敏]", value)

    def data(self, value):
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.data(item) for item in value]
        if isinstance(value, dict):
            return {self.text(key): self.data(item) for key, item in value.items()}
        return value


class Ledger:
    def __init__(self, path: Path, redactor: Redactor):
        self.path = path
        self.redactor = redactor
        self._lock = threading.Lock()

    def append(self, record: dict, *, durable: bool = False) -> None:
        entry = {"timestamp": datetime.now(UTC).isoformat(), **record}
        line = json.dumps(self.redactor.data(entry), ensure_ascii=False, allow_nan=False) + "\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            access = os.O_RDWR if durable else os.O_WRONLY
            fd = os.open(self.path, os.O_APPEND | os.O_CREAT | access, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8", newline="\n") as out:
                if durable and os.lseek(fd, 0, os.SEEK_END):
                    os.lseek(fd, -1, os.SEEK_END)
                    if os.read(fd, 1) != b"\n":
                        # Preserve a torn record as its own line before the next complete entry.
                        out.write("\n")
                out.write(line)
                if durable:
                    out.flush()
                    os.fsync(out.fileno())
