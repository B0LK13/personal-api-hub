# personal-api-hub Feature Backlog

Idea: Local HTTP API for Pixel workstation state
Stack: api
Focus: HTTP endpoints, SQLite persistence, tests, OpenAPI docs

## First Usable Version

- [ ] Define one user workflow that can be completed in under two minutes.
- [x] Build the first end-to-end path with real input and visible output.
- [x] Add one fast check: unit test, smoke test, or CLI dry run.
- [x] Run locally with `python3 -m personal_api_hub --host 0.0.0.0 --port 8000`.
- [ ] Validate on phone/browser through port 8000.
- [x] Commit the first working slice.

## Feature Tracks

- Core workflow: the main task a user came to complete.
- Persistence: SQLite, local file, browser storage, or remote storage.
- Import/export: JSON, CSV, markdown, clipboard, or share target.
- Automation: one command for repetitive work.
- Observability: status, logs, health check, debug panel, or audit trail.
- AI assist: summarize, classify, generate, route, or explain using local/cloud models.
- Mobile polish: small screens, keyboard/touch use, offline behavior, notifications.
- Distribution: install command, deploy config, release notes, or package metadata.

## Pixel Loop

```bash
pixel-lab brief
python3 -m personal_api_hub --host 0.0.0.0 --port 8000
pixel-lab tunnel
just test
```
