# personal-api-hub

Local HTTP API for Pixel workstation state

## Stack

api

## Run

```bash
uvicorn main:app --reload --host 0.0.0.0
```

## Build Loop

```bash
pixel-lab next
just test
just build
```
