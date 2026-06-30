#!/usr/bin/env bash
# Launcher script for Personal API Hub
# Ensures expected PATH (including /usr/local/bin) is set before running the server.

set -euo pipefail

export PATH="/usr/local/bin:/usr/bin:/bin:/root/.local/bin:/root/bin:${PATH:-}"

PORT="${PORT:-8000}"
HOST="${HOST:-0.0.0.0}"

/root/bin/task-db migrate --quiet

echo "Starting Personal API Hub on ${HOST}:${PORT}..."
exec python3 -m personal_api_hub --host "${HOST}" --port "${PORT}" "$@"
