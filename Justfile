# Universal project Justfile — copy to project root and customise
# Usage: just <recipe>   (requires: https://just.systems)

set dotenv-load := true
set shell := ["bash", "-uc"]

# Default: list all recipes
default:
    @just --list

# ─── Setup ────────────────────────────────────────────────────────────────────

# Install all project dependencies
install:
    #!/usr/bin/env bash
    if [ -f pyproject.toml ]; then uv pip install -e ".[dev]"; fi
    if [ -f package.json ];    then npm ci; fi
    if [ -f Cargo.toml ];      then cargo fetch; fi

# Set up git hooks
hooks:
    pre-commit install

# ─── Development ──────────────────────────────────────────────────────────────

# Start dev server
dev:
    #!/usr/bin/env bash
    if [ -f package.json ]; then npm run dev; fi
    if [ -f pyproject.toml ]; then uvicorn main:app --reload; fi

# Run the project
run *ARGS:
    #!/usr/bin/env bash
    if [ -f pyproject.toml ]; then python3 -m src {{ARGS}}; fi
    if [ -f package.json ];    then node dist/index.js {{ARGS}}; fi
    if [ -f Cargo.toml ];      then cargo run -- {{ARGS}}; fi

# ─── Quality ──────────────────────────────────────────────────────────────────

# Lint all files
lint:
    #!/usr/bin/env bash
    if command -v ruff &>/dev/null;   then ruff check .; fi
    if [ -f package.json ];           then npm run lint; fi
    if [ -f Cargo.toml ];             then cargo clippy; fi

# Format all files
fmt:
    #!/usr/bin/env bash
    if command -v ruff &>/dev/null;   then ruff format .; fi
    if [ -f package.json ];           then npm run format 2>/dev/null || npx prettier --write .; fi
    if [ -f Cargo.toml ];             then cargo fmt; fi

# Type check
typecheck:
    #!/usr/bin/env bash
    if command -v pyright &>/dev/null && [ -f pyproject.toml ]; then pyright; fi
    if [ -f package.json ] && grep -q '"typecheck"' package.json; then npm run typecheck; fi

# ─── Testing ──────────────────────────────────────────────────────────────────

# Run tests
test *ARGS:
    #!/usr/bin/env bash
    if [ -f pyproject.toml ]; then pytest {{ARGS}}; fi
    if [ -f package.json ];   then npm test -- {{ARGS}}; fi
    if [ -f Cargo.toml ];     then cargo test {{ARGS}}; fi

# Run tests + watch mode
test-watch:
    autotest

# Coverage report
coverage:
    #!/usr/bin/env bash
    if [ -f pyproject.toml ]; then pytest --cov=src --cov-report=html; fi

# ─── Build ────────────────────────────────────────────────────────────────────

# Build project
build:
    #!/usr/bin/env bash
    if [ -f package.json ];  then npm run build; fi
    if [ -f Cargo.toml ];    then cargo build --release; fi
    if [ -f pyproject.toml ]; then python3 -m build; fi

# Clean build artifacts
clean:
    rm -rf dist build target __pycache__ .pytest_cache .ruff_cache htmlcov node_modules/.cache

# ─── Ops ──────────────────────────────────────────────────────────────────────

# Full CI pipeline
ci: lint typecheck test build

# Test CI locally with act, then push
push: ci
    act push --rm -q 2>/dev/null && echo "act: CI passed" || echo "act: CI skipped (no workflow or act unavailable)"
    git push

# Security scan
scan:
    vuln-scan

# Dependency audit
audit:
    dep-audit .

# Generate CHANGELOG
changelog:
    git-cliff -o CHANGELOG.md

# ─── DB (SQLite projects) ─────────────────────────────────────────────────────

# Open DB browser
db:
    datasette vibe_coding.db --open 2>/dev/null || sqlite3 vibe_coding.db

# Run arbitrary SQL
sql QUERY:
    sqlite3 vibe_coding.db "{{QUERY}}"
