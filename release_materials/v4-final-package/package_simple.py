#!/usr/bin/env python3
"""Fast, fail-closed V4 ZIP assembler."""
from __future__ import annotations
import argparse, hashlib, json, os, re, subprocess, tempfile, zipfile
from pathlib import Path

PREFIX = "DriveMind-V4/"
MAX = 200 * 1024 * 1024
FORBIDDEN = {"node_modules", ".venv", "venv", "__pycache__", ".git", ".pytest_cache",
             ".drivemind", "test-results", "playwright-report"}
REQUIRED = [
    "README.md", "requirements.txt", "requirements.lock.txt", "pyproject.toml",
    "drivemind/api.py", "drivemind/evaluate.py", "evaluation_adapter/__init__.py",
    "evaluation_adapter/live_probe.py", "frontend/package.json",
    "frontend/package-lock.json", "frontend/dist/index.html",
    "scripts/setup.ps1", "scripts/start-v3.ps1", "scripts/start-v3.py",
    "start.bat", "一键启动.bat", "停止.bat", "离线演示.bat",
    "delivery/start.ps1", "delivery/stop.ps1", "delivery/JUDGE-GUIDE.md",
    "RELEASE_NOTES.md", "judge-turns.jsonl", ".env.example",
]
PATTERNS = [re.compile(p) for p in (
    r"sk-[A-Za-z0-9_\-]{20,}",
    r"(?:DEEPSEEK_API_KEY|DASHSCOPE_API_KEY|AMAP_WEB_KEY|AMAP_JS_SECURITY_CODE)[ \t]*=[ \t]*[A-Za-z0-9+/_\-]{12,}",
)]


def add(z, name, data):
    i = zipfile.ZipInfo(name, date_time=(2026, 12, 13, 0, 0, 0))
    i.compress_type = zipfile.ZIP_DEFLATED
    i.external_attr = 0o644 << 16
    z.writestr(i, data)


def build(repo, sha, out, overlay, dist, env):
    out = Path(out).resolve()
    if out.exists():
        raise SystemExit(f"refusing overwrite {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    paths = [
        "drivemind", "frontend/src", "frontend/tests", "frontend/index.html",
        "frontend/package.json", "frontend/package-lock.json", "frontend/tsconfig.json",
        "frontend/vite.config.ts", "frontend/playwright.config.ts",
        "evaluation_adapter", "tests", "contracts", "configs", "mock_data",
        "third_party", "scripts", "docs", "benchmark", ".env.example", ".gitignore",
        ".editorconfig", ".node-version", ".python-version", "README.md",
        "REQUIREMENTS.md", "ARCHITECTURE.md", "HANDOVER.md", "versions.md",
        "pyproject.toml", "requirements.txt", "requirements.lock.txt",
    ]
    with tempfile.TemporaryDirectory(prefix="v4pkg-", dir=str(out.parent)) as td:
        raw = Path(td) / "raw.zip"
        subprocess.run(["git", "archive", "--format=zip", f"--prefix={PREFIX}",
                        "-o", str(raw), sha, "--", *paths], cwd=str(repo), check=True)
        tmp = Path(td) / "out.zip"
        names = set()
        with zipfile.ZipFile(raw) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
            for info in src.infolist():
                if info.is_dir():
                    continue
                name = info.filename
                rel = name[len(PREFIX):]
                if not name.startswith(PREFIX) or rel.startswith(("/", "\\")) or ".." in rel.split("/") or "\\" in rel:
                    raise SystemExit(f"unsafe path {name}")
                if any(seg in FORBIDDEN for seg in rel.split("/")):
                    raise SystemExit(f"forbidden source {rel}")
                add(dst, name, src.read(name))
                names.add(name)
            # Prebuilt frontend (untracked by design).
            for p in sorted(dist.rglob("*")):
                if p.is_file():
                    rel = p.relative_to(dist).as_posix()
                    zip_rel = "frontend/dist/" + rel
                    add(dst, PREFIX + zip_rel, p.read_bytes())
                    names.add(PREFIX + zip_rel)
            # Delivery overlay: scripts, guide, evidence, version notes.
            for p in sorted(overlay.rglob("*")):
                if p.is_file():
                    rel = p.relative_to(overlay).as_posix()
                    if rel == ".env":
                        continue
                    add(dst, PREFIX + rel, p.read_bytes())
                    names.add(PREFIX + rel)
            if env:
                add(dst, PREFIX + ".env", Path(env).read_bytes())
                names.add(PREFIX + ".env")
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None:
                raise SystemExit("CRC failure")
            for req in REQUIRED:
                if PREFIX + req not in names:
                    raise SystemExit(f"missing {req}")
            lower = set()
            hits = []
            for n in names:
                rel = n[len(PREFIX):]
                if rel == ".env":
                    continue
                if rel.lower() in lower:
                    raise SystemExit(f"case collision {rel}")
                lower.add(rel.lower())
                if rel.startswith("frontend/dist/") or rel.endswith((".png", ".jpg", ".zip", ".whl")):
                    continue
                data = z.read(n)
                if len(data) > 1024 * 1024:
                    data = data[:1024 * 1024]
                text = data.decode("utf-8", errors="ignore")
                if any(p.search(text) for p in PATTERNS):
                    # Test fixtures use explicitly fake sk-... strings.  They
                    # are not provider credentials; keep the source tests but
                    # require the self-describing fake marker.
                    if rel.startswith("tests/") and any(
                            marker in text for marker in
                            ("fake-key", "not-real", "testing-key", "fake_api", "example")):
                        continue
                    hits.append(rel)
            if hits:
                raise SystemExit("secret-like: " + ", ".join(hits[:5]))
        if tmp.stat().st_size > MAX:
            raise SystemExit("over 200MB")
        os.replace(tmp, out)
    return {"path": str(out), "bytes": out.stat().st_size,
            "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
            "entries": len(names), "env_injected": bool(env)}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True); p.add_argument("--sha", required=True)
    p.add_argument("--out", required=True); p.add_argument("--overlay", required=True)
    p.add_argument("--dist", required=True); p.add_argument("--env-file")
    p.add_argument("--manifest-json")
    a = p.parse_args()
    r = build(a.repo, a.sha, a.out, Path(a.overlay), Path(a.dist),
              a.env_file)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    if a.manifest_json:
        Path(a.manifest_json).write_text(json.dumps(r, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
