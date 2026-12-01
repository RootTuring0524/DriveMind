#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
case "${1:-backend}" in
  backend)
    exec .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
    ;;
  frontend)
    exec npm --prefix frontend run dev
    ;;
  *)
    printf '%s\n' "Usage: sh scripts/start.sh [backend|frontend]" >&2
    exit 2
    ;;
esac
