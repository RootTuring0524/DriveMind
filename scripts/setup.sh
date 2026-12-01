#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
python_command=${DRIVEMIND_PYTHON:-python3}
"$python_command" -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else "DriveMind requires Python 3.12")'
node -e 'if (process.versions.node.split(".")[0] !== "24") { console.error("DriveMind requires Node.js 24"); process.exit(1) }'
if [ ! -x .venv/bin/python ]; then
  "$python_command" -m venv .venv
fi
if ! .venv/bin/python -m pip --version >/dev/null 2>&1; then
  .venv/bin/python -m ensurepip
fi
.venv/bin/python -m pip install --disable-pip-version-check --no-cache-dir --require-hashes -r requirements.lock.txt
npm --prefix frontend ci --cache "${npm_config_cache:-${TMPDIR:-/tmp}/drivemind-npm-cache-$(id -u)}" --no-fund --no-audit
