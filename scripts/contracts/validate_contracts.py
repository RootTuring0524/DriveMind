import subprocess
import sys
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    for generator in ("generate_schemas", "generate_frontend_types"):
        subprocess.run(
            [sys.executable, "-m", f"scripts.contracts.{generator}", "--check"], cwd=root, check=True,
        )


if __name__ == "__main__":
    main()
