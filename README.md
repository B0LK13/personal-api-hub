# personal-api-hub

Local HTTP API for Pixel workstation state.

## Stack

api

## Run

```bash
python3 -m personal_api_hub --host 0.0.0.0 --port 8000
```

The default task database is `~/vibe_coding.db`. Override it when needed:

```bash
VIBE_DB_PATH=/path/to/vibe_coding.db python3 -m personal_api_hub --host 0.0.0.0 --port 8000
```

Open the local dashboard for workstation data:

```text
http://127.0.0.1:8000/dashboard
```

## Endpoints

- `GET /dashboard`
- `GET /health`
- `GET /status`
- `GET /tasks/summary`
- `GET /tasks/current`
- `GET /ports`
- `GET /adb`
- `GET /models`
- `GET /audit/failures`

## Build Loop

```bash
pixel-lab next
just test
just smoke
just build
```

## Smoke Test

```bash
just smoke
```

## Deploy

This project includes Fly.io deployment files. Authenticate once, then deploy:

```bash
/root/.fly/bin/flyctl auth login
/root/.fly/bin/flyctl apps create personal-api-hub
deploy fly --prod
```

If `personal-api-hub` is already taken, change the `app` value in `fly.toml` and create that app name instead.

The deployed service starts without your workstation task database. Fly runs in a remote container, so it cannot read `/root/vibe_coding.db` from this machine. Endpoints still respond, and task/audit responses report unavailable or empty data until a database is provided inside the Fly app, for example with a mounted volume and `VIBE_DB_PATH` pointing at that file.
