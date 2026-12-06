#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
exec "${DRIVEMIND_PYTHON:-python3}" scripts/start-v3-dual.py "$@"
