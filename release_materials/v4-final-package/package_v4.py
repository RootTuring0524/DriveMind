#!/usr/bin/env python3
"""Build the V4 official source ZIP and local judge ZIP from a frozen SHA.

The official tracked tree is archived with `git archive` (so .env/node_modules/
.git/venv never leak).  The prebuilt frontend dist and the delivery overlay are
then added.  A judge ZIP may additionally inject one explicitly authorised root
.env; the safe ZIP never contains it.

All checks fail closed: CRC, path traversal, forbidden segments, required files,
200 MB cap, and secret-pattern scan outside the authorised .env.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

PREFIX = "DriveMind-V4/"
MAX_BYTES = 200 * 1024 * 1024
FORBIDDEN = {"node_modules", ".venv", "venv", "__pycache__", ".git", ".pytest_cache",
             ".drivemind", "test-results", "playwright-report", "dist"}

REQUIRED = [
    "README.md", "requirements.txt", "requirements.lock.txt", "pyproject.toml",
    "drivemind/api.py", "drivemind/evaluate.py",
    "evaluation_adapter/__init__.py", "evaluation_adapter/live_probe.py",
    "frontend/package.json", "frontend/package-lock.json",
    "frontend/dist/index.html",
    "scripts/setup.ps1", "scripts/start-v3.ps1", "scripts/start-v3.py",
    "start.bat", "一键启动.bat", "停止.bat", "离线演示.bat",
    "delivery/start.ps1", "delivery/stop.ps1", "delivery/JUDGE-GUIDE.md",
    "RELEASE_NOTES.md", "judge-turns.jsonl", ".env.example",
]
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"(?:DEEPSEEK_API_KEY|DASHSCOPE_API_KEY|AMAP_WEB_KEY|AMAP_JS_SECURITY_CODE)\s*[=:]\s*[\"']?[A-Za-z0-9+/_\-]{16,}"),
]
SOURCE_PATHS = [
    "drivemind", "frontend/src", "frontend/tests", "frontend/index.html",
    "frontend/package.json", "frontend/package-lock.json", "frontend/tsconfig.json",
    "frontend/vite.config.ts", "frontend/playwright.config.ts",
    "evaluation_adapter", "tests", "contracts", "configs", "mock_data",
    "third_party", "scripts", "docs", "benchmark",
    ".env.example", ".gitignore", ".editorconfig", ".node-version", ".python-version",
    "README.md", "REQUIREMENTS.md", "ARCHITECTURE.md", "HANDOVER.md", "versions.md",
    "pyproject.toml", "requirements.txt", "requirements.lock.txt",
]


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=str(repo), check=True,
                          capture_output=True).stdout


def safe_name(name: str) -> bool:
    if not name.startswith(PREFIX):
        return False
    rel = name[len(PREFIX):]
    if rel.startswith("/") or "\\" in rel or ".." in rel.split("/"):
        return False
    if re.match(r"^[A-Za-z]:", rel):
        return False
    return True


def add_file(z: zipfile.ZipFile, name: str, data: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=(2026, 12, 13, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    z.writestr(info, data)


def build(repo: Path, sha: str, out: Path, overlay: Path, dist: Path,
          env_file: Path | None) -> dict:
    out = out.resolve()
    if out.exists():
        raise SystemExit(f"refusing to overwrite existing output: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="v4-package-", dir=str(out.parent)) as td:
        raw = Path(td) / "raw.zip"
        subprocess.run(["git", "archive", "--format=zip", f"--prefix={PREFIX}",
                        "-o", str(raw), sha, "--", *SOURCE_PATHS],
                       cwd=str(repo), check=True)
        tmp = Path(td) / "candidate.zip"
        files: list[str] = []
        secret_hits: list[str] = []
        with zipfile.ZipFile(raw) as source, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as target:
            for info in source.infolist():
                if info.is_dir():
                    continue
                if not safe_name(info.filename):
                    raise SystemExit(f"unsafe archive path: {info.filename}")
                rel = info.filename[len(PREFIX):]
                if any(seg in FORBIDDEN for seg in rel.split("/")):
                    # Tracked dist is normally absent; never copy a stray one.
                    continue
                data = source.read(info.filename)
                add_file(target, info.filename, data)
                files.append(rel)
            for root in (dist, overlay):
                if not root.exists():
                    raise SystemExit(f"missing required tree: {root}")
                for path in sorted(root.rglob("*")):
                    if not path.is_file():
                        continue
                    rel = path.relative_to(root).as_posix()
                    if path == dist:
                        zip_rel = "frontend/dist/" + rel
                    else:
                        zip_rel = rel
                    if any(seg in FORBIDDEN for seg in zip_rel.split("/")) and not zip_rel.startswith("frontend/dist/"):
                        raise SystemExit(f"forbidden overlay path: {zip_rel}")
                    add_file(target, PREFIX + zip_rel, path.read_bytes())
                    if zip_rel not in files:
                        files.append(zip_rel)
            if env_file is not None:
                add_file(target, PREFIX + ".env", env_file.read_bytes())
                files.append(".env")
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None:
                raise SystemExit("CRC failure")
            names = z.namelist()
            for req in REQUIRED:
                if PREFIX + req not in names:
                    raise SystemExit(f"required file missing: {req}")
            seen = set()
            for name in names:
                if not safe_name(name):
                    raise SystemExit(f"unsafe path: {name}")
                rel = name[len(PREFIX):]
                if rel == ".env":
                    continue
                if rel.lower() in seen:
                    raise SystemExit(f"case collision: {rel}")
                seen.add(rel.lower())
                raw = z.read(name)
                if len(raw) > 2_000_000:
                    # Large historical evidence blobs are not executable source;
                    # avoid catastrophic regex scans on 15MB JSON while still
                    # checking a bounded prefix for accidental key material.
                    text = raw[:2_000_000].decode("utf-8", errors="ignore")
                else:
                    text = raw.decode("utf-8", errors="ignore")
                if any(p.search(text) for p in SECRET_PATTERNS):
                    secret_hits.append(rel)
            if secret_hits:
                raise SystemExit("secret-like content in: " + ", ".join(secret_hits[:5]))
        size = tmp.stat().st_size
        if size > MAX_BYTES:
            raise SystemExit(f"ZIP exceeds 200MB: {size}")
        os.replace(tmp, out)
        digest = hashlib.sha256(out.read_bytes()).hexdigest()
        return {"path": str(out), "bytes": size, "sha256": digest,
                "files": len(files), "env_injected": env_file is not None}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True)
    p.add_argument("--sha", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--overlay", required=True)
    p.add_argument("--dist", required=True)
    p.add_argument("--env-file", default=None)
    p.add_argument("--manifest-json", default=None)
    a = p.parse_args()
    result = build(Path(a.repo), a.sha, Path(a.out), Path(a.overlay), Path(a.dist),
                   Path(a.env_file) if a.env_file else None)
    import json
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    print(text)
    if a.manifest_json:
        Path(a.manifest_json).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
