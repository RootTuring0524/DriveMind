"""Install/build once and supervise two isolated loopback cockpit instances."""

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
from uuid import uuid4

ROOT = Path(__file__).resolve().parent.parent
HOST = "127.0.0.1"
WINDOWS = os.name == "nt"
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def verify_ports(ports: dict[str, int]) -> None:
    if len(set(ports.values())) != 2 or any(not 1024 <= port <= 65535 for port in ports.values()):
        raise ValueError("Choose two distinct ports between 1024 and 65535.")
    for port in ports.values():
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                if WINDOWS:
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                else:
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind((HOST, port))
        except OSError:
            raise ValueError(f"Loopback port {port} is already in use or unavailable.") from None


def prepare(install: bool) -> None:
    if install or not PYTHON.is_file() or not (ROOT / "frontend" / "node_modules").is_dir():
        command = ["powershell.exe", "-NoProfile", "-File", "scripts/setup.ps1"] if WINDOWS else ["sh", "scripts/setup.sh"]
        subprocess.run(command, cwd=ROOT, check=True)
    npm = ["cmd.exe", "/d", "/c", "npm.cmd"] if WINDOWS else ["npm"]
    subprocess.run([*npm, "--prefix", "frontend", "run", "build"], cwd=ROOT, check=True)


def verify_health(workers: dict[str, subprocess.Popen], ports: dict[str, int], launch_id: str) -> None:
    opener = build_opener(ProxyHandler({}), NoRedirect())
    deadline = monotonic() + 30
    pending = set(workers)
    while pending and monotonic() < deadline:
        for mode, worker in workers.items():
            if worker.poll() is not None:
                raise RuntimeError(f"{mode} exited before startup (code {worker.returncode}).")
        for mode in tuple(pending):
            try:
                with opener.open(f"http://{HOST}:{ports[mode]}/api/v3/health", timeout=0.5) as response:
                    body = json.load(response)
                pair = body["dual_mode"]
                peer_port = next(port for name, port in ports.items() if name != mode)
                if (body["status"] == "ok" and body["mode"] == mode and pair["launch_id"] == launch_id
                        and pair["port"] == ports[mode] and pair["peer_port"] == peer_port):
                    pending.remove(mode)
            except (URLError, TimeoutError, ValueError, KeyError, TypeError):
                continue
        if pending:
            sleep(0.2)
    if pending:
        raise RuntimeError(f"Health check did not confirm: {', '.join(sorted(pending))}.")


def stop_workers(workers: dict[str, subprocess.Popen]) -> None:
    for worker in workers.values():
        if worker.poll() is None:
            try:
                worker.terminate()
            except ProcessLookupError:
                pass
    for worker in workers.values():
        try:
            worker.wait(timeout=5)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait()


def interrupt(*_):
    raise KeyboardInterrupt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-port", type=int, default=8773)
    parser.add_argument("--contest-port", type=int, default=8774)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    ports = {"live": args.live_port, "contest": args.contest_port}
    if sys.version_info[:2] != (3, 12):
        parser.error("DriveMind requires Python 3.12.")

    workers: dict[str, subprocess.Popen] = {}
    signal.signal(signal.SIGTERM, interrupt)
    try:
        verify_ports(ports)
        prepare(args.install)
        launch_id = uuid4().hex
        ledger_dir = ROOT / ".drivemind" / f"dual-{launch_id}"
        for mode, peer in (("live", "contest"), ("contest", "live")):
            env = os.environ | {
                "DRIVEMIND_MODE": mode,
                "DRIVEMIND_DUAL_ID": launch_id,
                "DRIVEMIND_DUAL_PORT": str(ports[mode]),
                "DRIVEMIND_DUAL_PEER_PORT": str(ports[peer]),
                "DRIVEMIND_LEDGER": str(ledger_dir / f"{mode}.jsonl"),
            }
            isolation = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
            workers[mode] = subprocess.Popen(
                [str(PYTHON), "-m", "uvicorn", "drivemind.api:create_app", "--factory",
                 "--host", HOST, "--port", str(ports[mode]), "--no-access-log"],
                cwd=ROOT, env=env, **isolation,
            )
        verify_health(workers, ports, launch_id)
        print(f"Mock (contest): http://{HOST}:{ports['contest']}/", flush=True)
        print(f"Live: http://{HOST}:{ports['live']}/", flush=True)
        print(f"Isolated ledgers: {ledger_dir}", flush=True)
        if not args.no_browser:
            try:
                opened = webbrowser.open(f"http://{HOST}:{ports['contest']}/")
            except webbrowser.Error:
                opened = False
            if not opened:
                print("Open one of the loopback URLs above in your browser.", flush=True)
        while all(worker.poll() is None for worker in workers.values()):
            sleep(0.3)
        raise RuntimeError("A cockpit instance stopped. Closing this launch's other instance.")
    except KeyboardInterrupt:
        return 0
    except (ValueError, OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"Dual-mode startup: {exc}", file=sys.stderr)
        return 1
    finally:
        stop_workers(workers)


if __name__ == "__main__":
    raise SystemExit(main())
