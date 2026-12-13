"""Environment self-check for the Windows one-click launcher (DEP-03/DEP-10).

Runs fully offline: it reports interpreter/runtime versions and whether model
credentials are present (never their values). Real provider connectivity probes
are billable and stay behind the leader's separate acceptance authorization, so
this script never sends one.
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    # Allow direct execution (`.venv\Scripts\python scripts\doctor.py`) without
    # requiring PYTHONPATH to be preconfigured on Windows.
    sys.path.insert(0, str(ROOT))

from drivemind.config import Settings  # noqa: E402  (path bootstrap first)

REQUIRED_PYTHON = (3, 12)
REQUIRED_NODE = "v24."


def main() -> int:
    node = shutil.which("node")
    if not node:
        print("FAIL Node.js was not found on PATH.")
        return 1
    node_version = subprocess.check_output([node, "--version"], text=True).strip()
    fastapi_version = _installed_version("fastapi")
    print(f"Python {sys.version.split()[0]}, Node.js {node_version}, FastAPI {fastapi_version}")
    if sys.version_info[:2] != REQUIRED_PYTHON or not node_version.startswith(REQUIRED_NODE):
        print(f"FAIL DriveMind requires Python {REQUIRED_PYTHON[0]}.{REQUIRED_PYTHON[1]} and Node.js {REQUIRED_NODE}x.")
        return 1

    settings = Settings.from_env()
    print(f"运行模式 mode={settings.mode.value}")
    # Presence only — never read or print key material.
    import os
    has_key = bool(os.getenv("DEEPSEEK_API_KEY"))
    print(f"模型凭证 DEEPSEEK_API_KEY {'已配置' if has_key else '未配置'}（存在不代表服务可用）")
    print("真实模型连通性探测需要单独授权，本检查不发起任何外部请求。")
    return 0


def _installed_version(name: str) -> str:
    from importlib.metadata import PackageNotFoundError, version
    try:
        return version(name)
    except PackageNotFoundError:
        return "未安装"


if __name__ == "__main__":
    raise SystemExit(main())
