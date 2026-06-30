# personal-api-hub Feature Backlog

Idea: Local HTTP API for Pixel workstation state
Stack: api
Focus: HTTP endpoints, SQLite persistence, tests, OpenAPI docs

## First Usable Version

- [x] Define one user workflow that can be completed in under two minutes: open the dashboard, review open tasks, edit or create one task, and refresh the task list.
- [x] Build the first end-to-end path with real input and visible output.
- [x] Add one fast check: unit test, smoke test, or CLI dry run.
- [x] Run locally with `python3 -m personal_api_hub --host 0.0.0.0 --port 8000`.
- [x] Validate on browser through port 8000 (`http://127.0.0.1:8000/dashboard` returned `200 text/html`).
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

## Remaining Backlog

- [ ] Verify `app-debug.apk` installs and launches on a real Android device or emulator via `adb install -r android-app/app/build/outputs/apk/debug/app-debug.apk`.
- [ ] Verify the Android app connects to the backend from the installed app and loads dashboard, task list, create/edit/delete, enrichment, offline cache, widget data, and overdue notification paths.
- [ ] Validate ADB-dependent backend behavior with at least one attached authorized device so `/adb` reports device and reverse-tunnel state.
- [x] Ensure backend reports Ollama models consistently on `/models` with dual CLI and HTTP API fallback discovery.
- [x] Add an operator note or launcher script (`scripts/start_server.sh`) for starting the backend with the expected `PATH`, including `/usr/local/bin`, so tools such as `ollama` are visible to the server process.

## Pixel Loop

```bash
pixel-lab brief
python3 -m personal_api_hub --host 0.0.0.0 --port 8000
pixel-lab tunnel
just test
```
