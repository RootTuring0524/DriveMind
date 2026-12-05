"""Generate or check the TypeScript contract from the V3 FastAPI schema."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from drivemind.api import create_app
from drivemind.config import Settings
from drivemind.assembly import create_runtime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as sandbox:
        schema = Path(sandbox) / "openapi.json"
        schema.write_text(json.dumps(create_app(create_runtime(Settings())).openapi()), encoding="utf-8")
        binary = ROOT / "frontend/node_modules/.bin" / ("openapi-typescript.cmd" if os.name == "nt" else "openapi-typescript")
        output = ROOT / "frontend/src/v3/contracts.ts"
        argv = [str(binary), str(schema), "-o", str(output)]
        if args.check:
            argv.append("--check")
        subprocess.run(argv, check=True, cwd=ROOT)


if __name__ == "__main__":
    main()
