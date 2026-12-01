import argparse
import os
import subprocess
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    npm = "npm.cmd" if os.name == "nt" else "npm"
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    command = [npm, "run", "contracts"]
    if args.check:
        command.extend(["--", "--check"])
    subprocess.run(command, cwd=frontend, check=True)


if __name__ == "__main__":
    main()
