#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ] || [ ! -d frontend/node_modules ] || [ "${1:-}" = "--install" ]; then
  sh scripts/setup.sh
fi
npm --prefix frontend run build
exec .venv/bin/python -m uvicorn drivemind.api:create_app --factory --host 127.0.0.1 --port "${DRIVEMIND_PORT:-8773}" --no-access-log
