# personal-api-hub

Local HTTP API for Pixel workstation state.

## Stack

api

## Run

```bash
python3 -m personal_api_hub --host 0.0.0.0 --port 8000
```

## Endpoints

- `GET /dashboard`
- `GET /health`
- `GET /status`
- `GET /tasks/summary`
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

The deployed service starts without a task database. Endpoints still respond, and task/audit responses report unavailable or empty data until a database is provided.
