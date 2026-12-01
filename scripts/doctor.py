import argparse
import asyncio
import shutil
import subprocess
import sys
from importlib.metadata import version

import httpx

from backend.providers.config import ModelConfig
from backend.providers.errors import ModelError
from backend.providers.factory import create_gateway


async def probe(config: ModelConfig) -> None:
    async with httpx.AsyncClient(follow_redirects=False) as client:
        model = await create_gateway(config, client).check_connectivity()
    print(f"Model probe passed ({model.mode}).")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-model", action="store_true", help="Send a synthetic connectivity request to the configured model.")
    args = parser.parse_args()
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js 24 was not found.")
    node_version = subprocess.check_output([node, "--version"], text=True).strip()
    print(f"Python {sys.version.split()[0]}, Node.js {node_version}, FastAPI {version('fastapi')}")
    if sys.version_info[:2] != (3, 12) or not node_version.startswith("v24."):
        raise SystemExit("DriveMind requires Python 3.12 and Node.js 24.")
    try:
        config = ModelConfig.from_environment()
        print(f"Configured model mode: {config.mode}")
        if args.check_model:
            asyncio.run(probe(config))
    except (ValueError, ModelError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
