"""Capability-bound recovery of passive state. No live controls or grants are loaded."""
import hashlib
import hmac
import json
import os
import re
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from secrets import token_bytes, token_urlsafe
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, SecretStr, field_validator

from drivemind.contracts import Mode, Wire
from drivemind.contracts_v4 import Actor, BusinessFact, ExecutionTrace, JourneyPlan, Notification, ScenarioEvent, ScenarioRule, TaskState

from .preferences import Preferences

MAX_BYTES = 2 * 1024 * 1024
RecoveryKey = Field(min_length=43, max_length=43, pattern=r"^[A-Za-z0-9_-]+$")


class RecoveryError(Exception):
    pass


class ConversationSummary(Wire):
    observed_at: AwareDatetime
    speaker: Actor
    query: str = Field(max_length=220)
    reply: str = Field(max_length=140)


class ArchivedTask(Wire):
    task_id: UUID
    rule: ScenarioRule
    state: TaskState
    version: int
    updated_at: AwareDatetime


class Archive(Wire):
    source_session: UUID
    mode: Mode
    speaker: Actor
    saved_at: AwareDatetime
    preferences: Preferences | None = None
    preference_saved_at: AwareDatetime | None = None
    summaries: tuple[ConversationSummary, ...] = Field(default=(), max_length=24)
    journeys: tuple[JourneyPlan, ...] = Field(default=(), max_length=4)
    tasks: tuple[ArchivedTask, ...] = Field(default=(), max_length=32)
    observations: tuple[ScenarioEvent, ...] = Field(default=(), max_length=8)
    business_facts: tuple[BusinessFact, ...] = Field(default=(), max_length=16)
    traces: tuple[ExecutionTrace, ...] = Field(default=(), max_length=32)
    notifications: tuple[Notification, ...] = Field(default=(), max_length=64)


class ProfileCreate(Wire):
    session_id: UUID
    speaker: Actor


class ProfileCapability(Wire):
    recovery_key: str = RecoveryKey
    speaker: Actor
    identity: Literal["local_simulated"] = "local_simulated"


class ProfileRestore(Wire):
    recovery_key: SecretStr

    @field_validator("recovery_key")
    @classmethod
    def valid_key(cls, value):
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", value.get_secret_value()):
            raise ValueError("Invalid recovery capability")
        return value


class ProfileHistory(Wire):
    archive: Archive
    recovery: Literal["local_archive"] = "local_archive"
    current_observations: Literal[False] = False


@dataclass(frozen=True)
class Binding:
    key: str = field(repr=False)
    revision: int
    archive: Archive
    revoked: bool = False


def encode(data) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


class RecoveryStore:
    def __init__(self, directory: Path):
        self.directory = directory

    def _path(self, key: str) -> Path:
        return self.directory / (hashlib.sha256(key.encode()).hexdigest() + ".jsonl")

    @contextmanager
    def _locked(self, path: Path):
        self.directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        if self.directory.is_symlink() or (os.name != "nt" and self.directory.stat().st_mode & 0o077):
            raise RecoveryError("unsafe_archive_directory")
        lock = path.with_suffix(".lock")
        with os.fdopen(os.open(lock, os.O_CREAT | os.O_RDWR, 0o600), "r+b") as handle:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX)
            yield

    def _signing_key(self, create: bool) -> bytes:
        path = self.directory / "signing.key"
        with self._locked(path):
            if path.is_symlink():
                raise RecoveryError("unsafe_signing_key")
            if not path.exists():
                if not create or next(self.directory.glob("*.jsonl"), None):
                    raise RecoveryError("signing_key_missing")
                staging = path.with_suffix(".pending")
                try:
                    fd = os.open(staging, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(token_bytes(32))
                        handle.flush()
                        os.fsync(handle.fileno())
                    os.replace(staging, path)
                    self._sync_directory()
                finally:
                    staging.unlink(missing_ok=True)
            with path.open("rb") as handle:
                if os.name != "nt" and os.fstat(handle.fileno()).st_mode & 0o077:
                    raise RecoveryError("unsafe_signing_key")
                key = handle.read(33)
            if len(key) != 32:
                raise RecoveryError("invalid_signing_key")
            return key

    def _sync_directory(self):
        if os.name != "nt":
            fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)

    @staticmethod
    def _stamp(path: Path, secret: bytes, prepared: bytes) -> str:
        return hmac.digest(secret, path.stem.encode("ascii") + b"\x00" + prepared, "sha256").hex()

    def _read(self, path: Path, key: str, secret: bytes) -> Binding:
        try:
            with path.open("rb") as handle:
                raw = handle.read(MAX_BYTES + 1)
        except FileNotFoundError:
            raise RecoveryError("profile_denied") from None
        try:
            if len(raw) > MAX_BYTES or not raw.endswith(b"\n"):
                raise ValueError
            prepared, committed = raw.splitlines()
            stamp = self._stamp(path, secret, prepared)
            marker = json.loads(committed)
            if (not isinstance(marker, dict) or marker.get("kind") != "committed"
                    or not isinstance(marker.get("mac"), str) or not hmac.compare_digest(marker["mac"], stamp)):
                raise ValueError
            row = json.loads(prepared)
            if row["schema"] != 2:
                raise RecoveryError("archive_incompatible")
            if row["kind"] != "prepared" or type(row["revision"]) is not int or row["revision"] < 1:
                raise ValueError
            return Binding(key, row["revision"], Archive.model_validate(row["archive"]),
                           row.get("revoked") is True)
        except (ValueError, KeyError, TypeError, UnicodeError):
            raise RecoveryError("archive_invalid") from None

    def load(self, key: str) -> Binding:
        path = self._path(key)
        if not path.is_file():
            raise RecoveryError("profile_denied")
        with self._locked(path):
            binding = self._read(path, key, self._signing_key(create=False))
            if binding.revoked:
                raise RecoveryError("profile_denied")
            return binding

    def create(self, archive: Archive) -> Binding:
        return self.save(token_urlsafe(32), 0, archive)

    def save(self, key: str, expected: int, archive: Archive, *, revoked: bool = False) -> Binding:
        path = self._path(key)
        with self._locked(path):
            secret = self._signing_key(create=(expected == 0))
            previous = self._read(path, key, secret) if path.exists() else None
            current = previous.revision if previous else 0
            if (previous and previous.revoked) or expected != current:
                raise RecoveryError("archive_conflict")
            revision = expected + 1
            prepared = encode({"schema": 2, "kind": "prepared", "revision": revision,
                               "archive": archive.model_dump(mode="json"), "revoked": revoked})
            marker = encode({"kind": "committed", "mac": self._stamp(path, secret, prepared)})
            if len(prepared) + len(marker) + 2 > MAX_BYTES:
                raise RecoveryError("archive_limit")
            staging = path.with_suffix(".pending")
            try:
                fd = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "wb") as handle:
                    handle.write(prepared + b"\n" + marker + b"\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(staging, path)
            finally:
                staging.unlink(missing_ok=True)
            try:
                self._sync_directory()
            except OSError as exc:
                raise RecoveryError("archive_commit_unknown") from exc
            return Binding(key, revision, archive, revoked)
