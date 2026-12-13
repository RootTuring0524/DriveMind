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

from pydantic.json_schema import models_json_schema

from drivemind.api import create_app
from drivemind.contracts_v4 import JourneyFailure, JourneyPlan, ProviderConfig, TaskCheckpoint
from drivemind.config import Settings
from drivemind.assembly import create_runtime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as sandbox:
        schema = Path(sandbox) / "openapi.json"
        document = create_app(create_runtime(Settings())).openapi()
        # Internal integration types have no public mutation endpoint.
        _, definitions = models_json_schema(
            [(JourneyFailure, "validation"), (JourneyPlan, "validation"), (ProviderConfig, "validation"), (TaskCheckpoint, "validation")],
            ref_template="#/components/schemas/{model}",
        )
        for name, definition in definitions["$defs"].items():
            document["components"]["schemas"].setdefault(name, definition)
        schema.write_text(json.dumps(document), encoding="utf-8")
        binary = ROOT / "frontend/node_modules/.bin" / ("openapi-typescript.cmd" if os.name == "nt" else "openapi-typescript")
        output = ROOT / "frontend/src/v3/contracts.ts"
        generated = Path(sandbox) / output.name if args.check else output
        subprocess.run([str(binary), str(schema), "-o", str(generated)], check=True, cwd=ROOT)
        if args.check and generated.read_text(encoding="utf-8") != output.read_text(encoding="utf-8"):
            parser.exit(1, "V3 TypeScript contract differs. Run scripts/generate-v3-contract.py to update it.\n")


if __name__ == "__main__":
    main()
