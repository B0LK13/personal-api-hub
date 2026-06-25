"""Local HTTP API for Pixel workstation state."""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


HOME = Path.home()
DEFAULT_DB_PATH = HOME / "vibe_coding.db"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
DEFAULT_DEV_PORTS = ("3000", "5173", "8000", "8080", "8384", "11434")


@dataclass(frozen=True)
class Settings:
    db_path: Path = DEFAULT_DB_PATH
    dev_ports: tuple[str, ...] = DEFAULT_DEV_PORTS


def run_command(args: list[str], timeout: float = 2.0) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def command_exists(command: str) -> bool:
    return shutil.which(command) is not None


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_meminfo() -> dict[str, int | None]:
    values: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, raw = line.split(":", 1)
            values[key] = int(raw.strip().split()[0])
    except (OSError, ValueError):
        return {"used_mb": None, "total_mb": None, "available_mb": None}

    total = values.get("MemTotal")
    available = values.get("MemAvailable")
    if total is None or available is None:
        return {"used_mb": None, "total_mb": None, "available_mb": None}
    return {
        "used_mb": (total - available) // 1024,
        "total_mb": total // 1024,
        "available_mb": available // 1024,
    }


def disk_status(path: Path = HOME) -> dict[str, float | int]:
    usage = shutil.disk_usage(path)
    return {
        "total_gb": round(usage.total / (1024**3), 2),
        "used_gb": round(usage.used / (1024**3), 2),
        "free_gb": round(usage.free / (1024**3), 2),
        "used_percent": round((usage.used / usage.total) * 100),
    }


def process_running(pattern: str) -> bool:
    result = run_command(["pgrep", "-f", pattern])
    return bool(result and result.returncode == 0 and result.stdout.strip())


def tmux_sessions() -> list[str]:
    result = run_command(["tmux", "ls"])
    if not result or result.returncode != 0:
        return []
    return [line.split(":", 1)[0] for line in result.stdout.splitlines() if line.strip()]


def active_ports(dev_ports: tuple[str, ...] = DEFAULT_DEV_PORTS) -> list[str]:
    return [entry["port"] for entry in ports_payload(dev_ports)["ports"] if entry["listening"]]


def ports_payload(dev_ports: tuple[str, ...] = DEFAULT_DEV_PORTS) -> dict[str, Any]:
    result = run_command(["ss", "-tln"])
    raw_lines = result.stdout.splitlines() if result and result.returncode == 0 else []
    ports: list[dict[str, Any]] = []
    for port in dev_ports:
        lines = [line for line in raw_lines if f":{port} " in line or line.rstrip().endswith(f":{port}")]
        ports.append({"port": port, "listening": bool(lines), "listeners": lines})
    return {"available": bool(result and result.returncode == 0), "ports": ports}


def adb_status() -> dict[str, Any]:
    if not command_exists("adb"):
        return {"available": False, "devices": [], "tunnels": []}

    devices: list[str] = []
    result = run_command(["adb", "devices"], timeout=3.0)
    if result and result.returncode == 0:
        devices = [
            line.split()[0]
            for line in result.stdout.splitlines()[1:]
            if line.strip().endswith("\tdevice")
        ]

    tunnels: list[str] = []
    tunnel_result = run_command(["adb", "reverse", "--list"], timeout=3.0)
    if tunnel_result and tunnel_result.returncode == 0:
        tunnels = [line.strip() for line in tunnel_result.stdout.splitlines() if line.strip()]

    return {"available": True, "devices": devices, "tunnels": tunnels}


def ollama_status() -> dict[str, Any]:
    if not command_exists("ollama"):
        return {"available": False, "running": False, "models": []}
    models: list[str] = []
    result = run_command(["ollama", "list"], timeout=5.0)
    if result and result.returncode == 0:
        for line in result.stdout.splitlines()[1:]:
            parts = line.split()
            if parts:
                models.append(parts[0])
    return {"available": True, "running": process_running("ollama"), "models": models}


def models_payload() -> dict[str, Any]:
    return ollama_status()


def audit_failures(db_path: Path = DEFAULT_DB_PATH, limit: int = 5) -> dict[str, Any]:
    if not db_path.exists():
        return {"db_path": str(db_path), "available": False, "failures": []}

    try:
        rows = db_query(
            db_path,
            """
            SELECT ts, command, exit_code
            FROM audit_log
            WHERE exit_code IS NOT NULL AND exit_code != 0
            ORDER BY ts DESC
            LIMIT ?
            """,
            (limit,),
        )
    except sqlite3.Error:
        return {"db_path": str(db_path), "available": False, "failures": []}
    failures = [
        {
            "ts": row["ts"],
            "command": " ".join(str(row["command"]).split()),
            "exit_code": row["exit_code"],
        }
        for row in rows
    ]
    return {"db_path": str(db_path), "available": True, "failures": failures}


def android_payload() -> dict[str, Any]:
    return adb_status()



def db_query(db_path: Path, query: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
    if not db_path.exists():
        return []
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        with con:
            return con.execute(query, params).fetchall()
    finally:
        con.close()


def task_summary(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    if not db_path.exists():
        return {
            "db_path": str(db_path),
            "available": False,
            "counts": {},
            "due_today": 0,
            "overdue": 0,
        }

    rows = db_query(db_path, "SELECT status, COUNT(*) AS count FROM tasks GROUP BY status")
    counts = {str(row["status"]): int(row["count"]) for row in rows}
    today = datetime.now(timezone.utc).date().isoformat()
    due = db_query(
        db_path,
        "SELECT COUNT(*) AS count FROM tasks WHERE due_date = ? AND status != 'Completed'",
        (today,),
    )
    overdue = db_query(
        db_path,
        """
        SELECT COUNT(*) AS count
        FROM tasks
        WHERE due_date < ?
          AND due_date IS NOT NULL
          AND due_date != ''
          AND status != 'Completed'
        """,
        (today,),
    )
    return {
        "db_path": str(db_path),
        "available": True,
        "counts": counts,
        "open_total": counts.get("Todo", 0) + counts.get("In Progress", 0),
        "due_today": int(due[0]["count"]) if due else 0,
        "overdue": int(overdue[0]["count"]) if overdue else 0,
    }


def health_payload() -> dict[str, Any]:
    return {"ok": True, "service": "personal-api-hub", "time": utc_now()}


def root_payload() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "personal-api-hub",
        "endpoints": [
            "/health",
            "/status",
            "/tasks/summary",
            "/ports",
            "/adb",
            "/models",
            "/audit/failures",
        ],
    }


def status_payload(settings: Settings = Settings()) -> dict[str, Any]:
    return {
        "ok": True,
        "time": utc_now(),
        "device": {
            "memory": read_meminfo(),
            "disk": disk_status(),
        },
        "runtime": {
            "tmux_sessions": tmux_sessions(),
            "ollama_running": process_running("ollama"),
            "syncthing_running": process_running("syncthing"),
            "agent_monitor_running": process_running("agent-monitor"),
            "active_ports": active_ports(settings.dev_ports),
        },
        "android": adb_status(),
        "ai": ollama_status(),
        "tasks": task_summary(settings.db_path),
    }


class ApiHandler(BaseHTTPRequestHandler):
    settings = Settings()

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        routes = {
            "/": root_payload,
            "/health": health_payload,
            "/status": lambda: status_payload(self.settings),
            "/tasks/summary": lambda: task_summary(self.settings.db_path),
            "/ports": lambda: ports_payload(self.settings.dev_ports),
            "/adb": android_payload,
            "/models": models_payload,
            "/audit/failures": lambda: audit_failures(self.settings.db_path),
        }
        handler = routes.get(self.path.rstrip("/") or "/")
        if handler is None:
            self._send_json({"ok": False, "error": "not found", "path": self.path}, HTTPStatus.NOT_FOUND)
            return
        self._send_json(handler())

    def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def make_server(host: str, port: int, settings: Settings = Settings()) -> ThreadingHTTPServer:
    ApiHandler.settings = settings
    return ThreadingHTTPServer((host, port), ApiHandler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Personal API Hub")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args(argv)

    server = make_server(args.host, args.port, Settings(db_path=args.db))
    print(f"personal-api-hub listening on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down")
    finally:
        server.server_close()
    return 0
