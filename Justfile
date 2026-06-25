# Personal API Hub recipes
# Usage: just <recipe>

set dotenv-load := true
set shell := ["bash", "-uc"]

default:
    @just --list

# Start the local API on port 8000
dev:
    python3 -m personal_api_hub --host 0.0.0.0 --port 8000

# Run the API or pass server flags
run *ARGS:
    python3 -m personal_api_hub {{ARGS}}

# Run unit tests
test *ARGS:
    python3 -m unittest discover -s tests {{ARGS}}

# Run syntax checks
build:
    python3 -m py_compile personal_api_hub/*.py tests/*.py

# Run the first endpoint smoke checks
smoke:
    #!/usr/bin/env bash
    set -euo pipefail
    python3 -m personal_api_hub --host 127.0.0.1 --port 8000 &
    pid=$!
    trap 'kill $pid 2>/dev/null || true' EXIT
    sleep 1
    if ! kill -0 "$pid" 2>/dev/null; then wait "$pid"; fi
    python3 -c 'import urllib.request; response = urllib.request.urlopen("http://127.0.0.1:8000/dashboard", timeout=3); print("/dashboard", response.headers.get_content_type())'
    python3 -c 'import json, urllib.request; [print(path, json.loads(urllib.request.urlopen("http://127.0.0.1:8000" + path, timeout=3).read().decode("utf-8")).get("ok", "ok")) for path in ("/health", "/status", "/tasks/summary", "/tasks/current", "/ports", "/adb", "/models", "/audit/failures")]'

# Full local validation
ci: build test smoke

# Remove local caches
clean:
    rm -rf __pycache__ personal_api_hub/__pycache__ tests/__pycache__ .pytest_cache .ruff_cache
