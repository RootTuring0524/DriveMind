"""Install, build and start one local DriveMind cockpit."""

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import webbrowser
from pathlib import Path
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parent.parent
HOST = "127.0.0.1"
WINDOWS = os.name == "nt"
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def check_port(port: int) -> None:
    if not 1024 <= port <= 65535:
        raise ValueError("Choose a port between 1024 and 65535.")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            opt = socket.SO_EXCLUSIVEADDRUSE if WINDOWS else socket.SO_REUSEADDR
            probe.setsockopt(socket.SOL_SOCKET, opt, 1)
            probe.bind((HOST, port))
    except OSError:
        raise ValueError(f"Loopback port {port} is already in use or unavailable.") from None


def prepare(install: bool) -> None:
    if install or not PYTHON.is_file() or not (ROOT / "frontend" / "node_modules").is_dir():
        setup = ["powershell.exe", "-NoProfile", "-File", "scripts/setup.ps1"] if WINDOWS else ["sh", "scripts/setup.sh"]
        subprocess.run(setup, cwd=ROOT, check=True)
    npm = ["cmd.exe", "/d", "/c", "npm.cmd"] if WINDOWS else ["npm"]
    subprocess.run([*npm, "--prefix", "frontend", "run", "build"], cwd=ROOT, check=True)


def wait_for_health(worker: subprocess.Popen, url: str, mode: str) -> dict:
    opener = build_opener(ProxyHandler({}), NoRedirect())
    deadline = monotonic() + 30
    while monotonic() < deadline:
        if worker.poll() is not None:
            raise RuntimeError(f"DriveMind exited before startup (code {worker.returncode}).")
        try:
            with opener.open(f"{url}api/v3/health", timeout=0.5) as response:
                body = json.load(response)
            if (body["status"] == "ok" and body["mode"] == mode and body["catalog"] == "all10"
                    and isinstance(body["configured"], dict)):
                return body["configured"]
            raise RuntimeError("Health check returned an unexpected mode or catalog.")
        except (URLError, TimeoutError, ValueError, KeyError, TypeError):
            sleep(0.2)
    raise RuntimeError("DriveMind health check timed out.")


def stop(worker: subprocess.Popen) -> None:
    if worker.poll() is None:
        worker.terminate()
        try:
            worker.wait(timeout=5)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait()


def interrupt(*_):
    raise KeyboardInterrupt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int)
    parser.add_argument("--mode", choices=("live", "contest", "dev"), default="live")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 12):
        parser.error("DriveMind requires Python 3.12.")

    worker = None
    signal.signal(signal.SIGTERM, interrupt)
    try:
        port = args.port if args.port is not None else int(os.getenv("DRIVEMIND_PORT", "8773"))
        check_port(port)
        prepare(args.install)
        # Set only mode/catalog. Provider credentials and options retain normal .env precedence.
        env = os.environ | {"DRIVEMIND_MODE": args.mode, "DRIVEMIND_CATALOG": "all10"}
        subprocess.run(
            [str(PYTHON), "-c",
             "from drivemind.config import Settings; "
             "from drivemind.core.ledger import check_ledger_storage; "
             "check_ledger_storage(Settings.from_env().ledger_path)"],
            cwd=ROOT, env=env, check=True,
        )
        isolation = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        worker = subprocess.Popen(
            [str(PYTHON), "-m", "uvicorn", "drivemind.api:create_app", "--factory",
             "--host", HOST, "--port", str(port), "--no-access-log"],
            cwd=ROOT, env=env, **isolation,
        )
        url = f"http://{HOST}:{port}/"
        configured = wait_for_health(worker, url, args.mode)
        print(f"DriveMind ({args.mode}/all10): {url}", flush=True)
        if args.mode != "dev" and not configured.get("model"):
            print("DeepSeek is not configured. Check DEEPSEEK_MODEL and DEEPSEEK_API_KEY in the local .env.", flush=True)
        if not args.no_browser:
            try:
                opened = webbrowser.open(url)
            except webbrowser.Error:
                opened = False
            if not opened:
                print("Open the loopback URL above in your browser.", flush=True)
        return worker.wait()
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"DriveMind startup: {exc}", file=sys.stderr)
        return 1
    finally:
        if worker is not None:
            stop(worker)


if __name__ == "__main__":
    raise SystemExit(main())
