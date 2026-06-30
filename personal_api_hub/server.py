"""Local HTTP API for Pixel workstation state."""

from __future__ import annotations

import argparse
import base64
import errno
import hashlib
import hmac
import json
import os
import re
import signal
import shutil
import sqlite3
import struct
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
import urllib.parse
import urllib.request
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast

from personal_api_hub.enrichment import (
    enrichment_apply,
    enrichment_preview,
)


# Ensure standard binary locations are in PATH so subprocess commands find tools like ollama and adb
for _path_dir in ("/usr/local/bin", "/usr/bin", "/bin", f"{Path.home()}/.local/bin", f"{Path.home()}/bin"):
    if _path_dir not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = f"{_path_dir}{os.pathsep}{os.environ.get('PATH', '')}"


HOME = Path.home()
DEFAULT_DB_PATH = Path(os.environ.get("VIBE_DB_PATH", HOME / "vibe_coding.db"))
DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8001
DEFAULT_DEV_PORTS = ("3000", "5173", "8000", "8080", "8384", "11434")


# Endpoints reachable without an API key even when one is configured, so health
# checks and service discovery keep working.
PUBLIC_PATHS = frozenset({"/", "/health"})


@dataclass(frozen=True)
class Settings:
    db_path: Path = DEFAULT_DB_PATH
    dev_ports: tuple[str, ...] = DEFAULT_DEV_PORTS
    api_key: str = field(default_factory=lambda: os.environ.get("API_KEY", ""))


def run_command(
    args: list[str], timeout: float = 2.0
) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def command_exists(command: str) -> bool:
    return shutil.which(command) is not None


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_meminfo() -> dict[str, int | None]:
    values: dict[str, int | None] = {}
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
    return [
        line.split(":", 1)[0] for line in result.stdout.splitlines() if line.strip()
    ]


def active_ports(dev_ports: tuple[str, ...] = DEFAULT_DEV_PORTS) -> list[str]:
    return [
        entry["port"]
        for entry in ports_payload(dev_ports)["ports"]
        if entry["listening"]
    ]


def ports_payload(dev_ports: tuple[str, ...] = DEFAULT_DEV_PORTS) -> dict[str, Any]:
    result = run_command(["ss", "-tln"])
    raw_lines = result.stdout.splitlines() if result and result.returncode == 0 else []
    ports: list[dict[str, Any]] = []
    for port in dev_ports:
        lines = [
            line
            for line in raw_lines
            if f":{port} " in line or line.rstrip().endswith(f":{port}")
        ]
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
        tunnels = [
            line.strip() for line in tunnel_result.stdout.splitlines() if line.strip()
        ]

    return {"available": True, "devices": devices, "tunnels": tunnels}


def ollama_status() -> dict[str, Any]:
    if not command_exists("ollama"):
        return {"available": False, "running": False, "models": []}
    models: list[str] = []
    running = process_running("ollama")
    result = run_command(["ollama", "list"], timeout=5.0)
    if result and result.returncode == 0:
        for line in result.stdout.splitlines()[1:]:
            parts = line.split()
            if parts:
                models.append(parts[0])
        running = True
    else:
        try:
            req = urllib.request.Request("http://127.0.0.1:11434/api/tags")
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                for m in data.get("models", []):
                    if isinstance(m, dict) and "name" in m:
                        models.append(m["name"])
                running = True
        except Exception:
            pass
    return {"available": True, "running": running, "models": models}


def models_payload() -> dict[str, Any]:
    payload = ollama_status()
    payload["routing_tiers"] = [
        {"tier": "on_device_nano", "target": "Pixel 10 Pro Gemini Nano", "recommended_for": "offline, low battery, quick proofreading"},
        {"tier": "workstation_ollama", "target": "Linux Workstation Ollama", "recommended_for": "Wi-Fi, charging, complex generation"}
    ]
    return payload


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


def motd_payload(
    db_path: Path = DEFAULT_DB_PATH,
    dev_ports: tuple[str, ...] = DEFAULT_DEV_PORTS,
) -> dict[str, Any]:
    failures_data = audit_failures(db_path, limit=5)
    recent_failures = failures_data.get("failures", [])
    fail_count = len(recent_failures)

    ports = active_ports(dev_ports)
    adb_data = android_payload()
    adb_count = len(adb_data.get("devices", []))
    ollama_data = ollama_status()
    ollama_running = bool(ollama_data.get("running", False))

    if fail_count >= 3:
        status = "critical"
        msg = f"CRITICAL: {fail_count} security command failure(s) detected in audit log"
    elif fail_count > 0:
        status = "warning"
        msg = f"WARNING: {fail_count} security command failure(s) detected in audit log"
    else:
        status = "ok"
        msg = "System operating normally. Workstation secure."

    return {
        "ok": True,
        "timestamp": utc_now(),
        "status": status,
        "motd_message": msg,
        "summary": {
            "audit_failures_count": fail_count,
            "active_ports_count": len(ports),
            "adb_devices_connected": adb_count,
            "ollama_running": ollama_running,
        },
        "recent_failures": recent_failures,
    }


def android_payload() -> dict[str, Any]:
    return adb_status()


def security_audit_payload(
    db_path: Path = DEFAULT_DB_PATH,
    dev_ports: tuple[str, ...] = DEFAULT_DEV_PORTS,
) -> dict[str, Any]:
    """Structured security audit for push delivery and home-screen widget."""
    failures_data = audit_failures(db_path, limit=20)
    recent_failures = failures_data.get("failures", [])

    disk = disk_status()
    disk_pct = disk.get("used_pct", 0.0)
    disk_alert = disk_pct >= 90.0

    mem = read_meminfo()
    mem_total = mem.get("MemTotal") or 1
    mem_avail = mem.get("MemAvailable") or mem_total
    mem_used_pct = round(100 * (1 - mem_avail / mem_total), 1) if mem_total else 0.0
    mem_alert = mem_used_pct >= 95.0

    adb_data = adb_status()
    suspicious_tunnels = [t for t in adb_data.get("tunnels", []) if "4444" in t or "31337" in t]

    alerts: list[dict[str, str]] = []
    if recent_failures:
        alerts.append({"level": "critical" if len(recent_failures) >= 3 else "warning",
                        "code": "audit_failures",
                        "message": f"{len(recent_failures)} command failure(s) in audit log"})
    if disk_alert:
        alerts.append({"level": "warning", "code": "disk_full",
                        "message": f"Disk {disk_pct:.0f}% used"})
    if mem_alert:
        alerts.append({"level": "warning", "code": "mem_pressure",
                        "message": f"Memory {mem_used_pct:.0f}% used"})
    if suspicious_tunnels:
        alerts.append({"level": "critical", "code": "suspicious_tunnel",
                        "message": f"Unusual ADB tunnel(s): {', '.join(suspicious_tunnels)}"})

    severity = "ok"
    if any(a["level"] == "critical" for a in alerts):
        severity = "critical"
    elif alerts:
        severity = "warning"

    return {
        "ok": True,
        "timestamp": utc_now(),
        "severity": severity,
        "alerts": alerts,
        "summary": {
            "audit_failures_count": len(recent_failures),
            "disk_used_pct": disk_pct,
            "mem_used_pct": mem_used_pct,
            "adb_devices": len(adb_data.get("devices", [])),
            "active_ports": len(active_ports(dev_ports)),
        },
        "recent_failures": recent_failures[:5],
    }


# --- Minimal RFC 6455 WebSocket helpers (stdlib only) ---

_WS_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_WS_TELEMETRY_INTERVAL = 5.0  # seconds between telemetry pushes


def _ws_accept_key(client_key: str) -> str:
    digest = hashlib.sha1((client_key + _WS_MAGIC).encode()).digest()
    return base64.b64encode(digest).decode()


def _ws_encode_text(data: str) -> bytes:
    payload = data.encode("utf-8")
    n = len(payload)
    header = bytearray([0x81])
    if n <= 125:
        header.append(n)
    elif n <= 65535:
        header.append(126)
        header += struct.pack(">H", n)
    else:
        header.append(127)
        header += struct.pack(">Q", n)
    return bytes(header) + payload


def _ws_encode_close() -> bytes:
    return b"\x88\x00"


def db_query(
    db_path: Path, query: str, params: tuple[Any, ...] = ()
) -> list[sqlite3.Row]:
    if not db_path.exists():
        return []
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        with con:
            return con.execute(query, params).fetchall()
    except sqlite3.OperationalError as exc:
        # A database may not have the expected tables or columns yet;
        # degrade gracefully instead of crashing the request.
        if "no such table" in str(exc) or "no such column" in str(exc):
            return []
        raise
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

    rows = db_query(
        db_path, "SELECT status, COUNT(*) AS count FROM tasks GROUP BY status"
    )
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


def task_items(
    db_path: Path = DEFAULT_DB_PATH,
    limit: int = 12,
    status_filter: str | None = None,
    category_filter: str | None = None,
    search_query: str | None = None,
) -> dict[str, Any]:
    if not db_path.exists():
        return {"db_path": str(db_path), "available": False, "items": []}

    conditions: list[str] = []
    params: list[Any] = []

    if status_filter:
        conditions.append("status = ?")
        params.append(status_filter)
    else:
        conditions.append("status != 'Completed'")

    if category_filter:
        conditions.append("category = ?")
        params.append(category_filter)

    if search_query:
        conditions.append("(name LIKE ? OR notes LIKE ?)")
        pattern = f"%{search_query}%"
        params.extend([pattern, pattern])

    where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""

    query = f"""
    SELECT id, name, status, category, priority, notes, created_at, updated_at, phase, due_date, project_id, recurrence, github_issue, completion_time
    FROM tasks
    {where_clause}
    ORDER BY
        CASE status WHEN 'In Progress' THEN 0 WHEN 'Todo' THEN 1 ELSE 2 END,
        CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 WHEN 'low' THEN 2 ELSE 3 END,
        CASE WHEN due_date IS NULL OR due_date = '' THEN 1 ELSE 0 END,
        due_date ASC,
        updated_at DESC,
        id DESC
    LIMIT ?
    """
    params.append(limit)
    try:
        rows = db_query(db_path, query, tuple(params))
    except sqlite3.Error:
        return {"db_path": str(db_path), "available": False, "items": []}

    project_map: dict[int, str] = {}
    try:
        for project_row in db_query(db_path, "SELECT id, name FROM projects"):
            project_map[int(project_row["id"])] = str(project_row["name"])
    except sqlite3.Error:
        pass

    tags_map: dict[int, list[dict[str, str]]] = {}
    try:
        for tag_row in db_query(
            db_path,
            """
            SELECT tt.task_id, t.name, t.color
            FROM task_tags tt
            JOIN tags t ON tt.tag_id = t.id
            ORDER BY t.name
            """,
        ):
            task_id = int(tag_row["task_id"])
            tags_map.setdefault(task_id, []).append(
                {
                    "name": str(tag_row["name"]),
                    "color": str(tag_row["color"] or "#888888"),
                }
            )
    except sqlite3.Error:
        pass

    today = datetime.now(timezone.utc).date().isoformat()
    items = []
    for row in rows:
        project_id = row["project_id"]
        project_name = ""
        if project_id is not None:
            project_name = project_map.get(int(project_id), "")
        tags = tags_map.get(int(row["id"]), [])
        items.append(_build_task_item(row, today, project_name, tags))

    return {"db_path": str(db_path), "available": True, "items": items}


def projects_payload(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    if not db_path.exists():
        return {"db_path": str(db_path), "available": False, "projects": []}
    rows = db_query(db_path, "SELECT id, name, description FROM projects ORDER BY name")
    projects = [
        {"id": row["id"], "name": str(row["name"]), "description": str(row["description"] or "")}
        for row in rows
    ]
    return {"db_path": str(db_path), "available": True, "projects": projects}


def tags_payload(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    if not db_path.exists():
        return {"db_path": str(db_path), "available": False, "tags": []}
    rows = db_query(db_path, "SELECT id, name, color FROM tags ORDER BY name")
    tags = [
        {"id": row["id"], "name": str(row["name"]), "color": str(row["color"] or "#888888")}
        for row in rows
    ]
    return {"db_path": str(db_path), "available": True, "tags": tags}


def tasks_export(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    if not db_path.exists():
        return {"db_path": str(db_path), "available": False, "items": []}
    return task_items(db_path, limit=1000, status_filter=None)


VALID_TASK_STATUSES = {"Todo", "In Progress", "Completed"}
VALID_TASK_PRIORITIES = {"low", "medium", "high"}


def db_execute(
    db_path: Path, query: str, params: tuple[Any, ...] = ()
) -> dict[str, Any]:
    if not db_path.exists():
        raise sqlite3.Error("database not found")
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        with con:
            cur = con.execute(query, params)
            return {"rowcount": cur.rowcount, "lastrowid": cur.lastrowid}
    finally:
        con.close()


def _build_task_item(
    row: sqlite3.Row,
    today: str,
    project_name: str = "",
    tags: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    due_date = row["due_date"]
    note = str(row["notes"] or "").strip()
    return {
        "id": int(row["id"]),
        "name": str(row["name"] or "").strip() or f"Task {row['id']}",
        "status": str(row["status"] or "Unknown"),
        "category": str(row["category"] or "general"),
        "priority": str(row["priority"] or "medium"),
        "phase": int(row["phase"] or 0),
        "due_date": due_date,
        "overdue": bool(
            due_date
            and due_date != ""
            and due_date < today
            and str(row["status"] or "") != "Completed"
        ),
        "updated_at": row["updated_at"],
        "note": note[:140],
        "notes_full": note,
        "github_issue": str(row["github_issue"] or ""),
        "recurrence": str(row["recurrence"] or ""),
        "project_id": row["project_id"],
        "project_name": project_name,
        "tags": tags or [],
    }


def _validate_task_fields(
    fields: dict[str, Any], partial: bool = False
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    allowed = {
        "name",
        "status",
        "category",
        "priority",
        "notes",
        "phase",
        "due_date",
        "github_issue",
        "project_id",
    }
    unknown = set(fields.keys()) - allowed
    if unknown:
        errors.append(f"Unknown fields: {', '.join(sorted(unknown))}")

    validated: dict[str, Any] = {}

    name = fields.get("name")
    if name is not None:
        name = str(name).strip()
        if not name:
            errors.append("name cannot be empty")
        else:
            validated["name"] = name
    elif not partial:
        errors.append("name is required")

    status = fields.get("status")
    if status is not None:
        status = str(status).strip()
        if status not in VALID_TASK_STATUSES:
            errors.append(f"invalid status: {status}")
        else:
            validated["status"] = status
    elif not partial:
        validated["status"] = "Todo"

    priority = fields.get("priority")
    if priority is not None:
        priority = str(priority).strip().lower()
        if priority not in VALID_TASK_PRIORITIES:
            errors.append(f"invalid priority: {priority}")
        else:
            validated["priority"] = priority
    elif not partial:
        validated["priority"] = "medium"

    if "category" in fields:
        category = fields["category"]
        if category is None or str(category).strip() == "":
            validated["category"] = None
        else:
            validated["category"] = str(category).strip()

    if "notes" in fields:
        notes = fields["notes"]
        validated["notes"] = None if notes is None else str(notes).strip()

    phase = fields.get("phase")
    if phase is not None:
        phase_str = str(phase).strip()
        if not re.fullmatch(r"-?\d+", phase_str):
            errors.append("phase must be an integer")
        else:
            phase_int = int(phase_str)
            if phase_int < 0:
                errors.append("phase must be >= 0")
            else:
                validated["phase"] = phase_int

    if "due_date" in fields:
        due_date = fields["due_date"]
        if due_date is None or str(due_date).strip() == "":
            validated["due_date"] = None
        else:
            due_str = str(due_date).strip()
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due_str):
                errors.append("due_date must be YYYY-MM-DD")
            else:
                try:
                    datetime.strptime(due_str, "%Y-%m-%d").date()
                    validated["due_date"] = due_str
                except ValueError:
                    errors.append("due_date must be a valid date")

    if "github_issue" in fields:
        github_issue = fields["github_issue"]
        if github_issue is None or str(github_issue).strip() == "":
            validated["github_issue"] = None
        else:
            issue_str = str(github_issue).strip()
            if not issue_str.isdigit():
                errors.append("github_issue must be a number")
            else:
                validated["github_issue"] = issue_str

    if "project_id" in fields:
        project_id = fields["project_id"]
        if project_id is None:
            validated["project_id"] = None
        else:
            project_id_str = str(project_id).strip()
            if not re.fullmatch(r"-?\d+", project_id_str):
                errors.append("project_id must be an integer")
            else:
                validated["project_id"] = int(project_id_str)

    if partial and not validated:
        errors.append("no fields to update")

    return validated, errors


def task_get(db_path: Path, task_id: int) -> dict[str, Any]:
    if not db_path.exists():
        return {"db_path": str(db_path), "available": False, "item": None}
    try:
        rows = db_query(
            db_path,
            """
            SELECT id, name, status, category, priority, notes, created_at, updated_at,
                   phase, due_date, project_id, recurrence, github_issue, completion_time
            FROM tasks WHERE id = ?
            """,
            (task_id,),
        )
    except sqlite3.Error:
        return {"db_path": str(db_path), "available": False, "item": None}
    if not rows:
        return {"db_path": str(db_path), "available": True, "item": None}
    today = datetime.now(timezone.utc).date().isoformat()
    row = rows[0]

    project_name = ""
    project_id = row["project_id"]
    if project_id is not None:
        try:
            project_rows = db_query(
                db_path, "SELECT name FROM projects WHERE id = ?", (project_id,)
            )
            if project_rows:
                project_name = str(project_rows[0]["name"] or "")
        except sqlite3.Error:
            pass

    tags: list[dict[str, str]] = []
    try:
        tags = [
            {
                "name": str(tag_row["name"]),
                "color": str(tag_row["color"] or "#888888"),
            }
            for tag_row in db_query(
                db_path,
                """
                SELECT t.name, t.color
                FROM task_tags tt
                JOIN tags t ON tt.tag_id = t.id
                WHERE tt.task_id = ?
                ORDER BY t.name
                """,
                (task_id,),
            )
        ]
    except sqlite3.Error:
        pass

    return {
        "db_path": str(db_path),
        "available": True,
        "item": _build_task_item(row, today, project_name, tags),
    }


def task_create(db_path: Path, fields: dict[str, Any]) -> dict[str, Any]:
    if not db_path.exists():
        return {"ok": False, "error": "database unavailable"}
    validated, errors = _validate_task_fields(fields, partial=False)
    if errors:
        return {"ok": False, "error": "; ".join(errors)}
    now = utc_now()
    validated["created_at"] = now
    validated["updated_at"] = now
    columns = ", ".join(validated.keys())
    placeholders = ", ".join("?" * len(validated))
    try:
        result = db_execute(
            db_path,
            f"INSERT INTO tasks ({columns}) VALUES ({placeholders})",
            tuple(validated.values()),
        )
        new_id = result.get("lastrowid")
        if not new_id:
            return {"ok": False, "error": "failed to create task"}
        item = task_get(db_path, new_id)
        return {"ok": True, "item": item.get("item")}
    except sqlite3.Error as e:
        return {"ok": False, "error": str(e)}


def task_update(db_path: Path, task_id: int, fields: dict[str, Any]) -> dict[str, Any]:
    if not db_path.exists():
        return {"ok": False, "error": "database unavailable"}
    validated, errors = _validate_task_fields(fields, partial=True)
    if errors:
        return {"ok": False, "error": "; ".join(errors)}
    validated["updated_at"] = utc_now()
    set_clause = ", ".join(f"{key} = ?" for key in validated.keys())
    params = tuple(validated.values()) + (task_id,)
    try:
        result = db_execute(
            db_path, f"UPDATE tasks SET {set_clause} WHERE id = ?", params
        )
        if result["rowcount"] == 0:
            return {"ok": False, "error": "task not found"}
        item = task_get(db_path, task_id)
        return {"ok": True, "item": item.get("item")}
    except sqlite3.Error as e:
        return {"ok": False, "error": str(e)}


def task_delete(db_path: Path, task_id: int) -> dict[str, Any]:
    if not db_path.exists():
        return {"ok": False, "error": "database unavailable"}
    try:
        result = db_execute(db_path, "DELETE FROM tasks WHERE id = ?", (task_id,))
        if result["rowcount"] == 0:
            return {"ok": False, "error": "task not found"}
        return {"ok": True}
    except sqlite3.Error as e:
        return {"ok": False, "error": str(e)}


def health_payload() -> dict[str, Any]:
    return {"ok": True, "service": "personal-api-hub", "time": utc_now()}


def root_payload() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "personal-api-hub",
        "endpoints": [
            "/dashboard",
            "/health",
            "/status",
            "/tasks/summary",
            "/tasks/current",
            "GET /tasks/{id}",
            "POST /tasks",
            "PATCH /tasks/{id}",
            "DELETE /tasks/{id}",
            "GET /tasks/enrich/preview",
            "POST /tasks/enrich/apply",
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
        "config": {"github_repo": os.environ.get("GITHUB_REPO", "")},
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
        "current_tasks": task_items(settings.db_path),
    }


DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Personal API Hub</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #0b0f19;
      --bg-elev: #111827;
      --panel: rgba(17, 24, 39, 0.72);
      --panel-border: rgba(148, 163, 184, 0.12);
      --text: #e2e8f0;
      --muted: #94a3b8;
      --line: rgba(148, 163, 184, 0.14);
      --ok: #22c55e;
      --warn: #f59e0b;
      --bad: #ef4444;
      --info: #38bdf8;
      --violet: #a78bfa;
      --shadow: 0 10px 40px rgba(0, 0, 0, 0.45);
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      min-width: 320px;
      background: radial-gradient(ellipse at top, #141b2d 0%, var(--bg) 55%);
      color: var(--text);
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.5;
    }

    .app {
      max-width: 1200px;
      margin: 0 auto;
      padding: 28px 20px 40px;
    }

    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 24px;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 14px;
      min-width: 0;
    }

    .mark {
      width: 42px;
      height: 42px;
      display: grid;
      place-items: center;
      border-radius: 12px;
      background: linear-gradient(135deg, #4f46e5, #7c3aed);
      color: #fff;
      box-shadow: var(--shadow);
      flex: 0 0 auto;
    }

    h1 {
      margin: 0;
      font-size: 1.35rem;
      line-height: 1.2;
      font-weight: 800;
      letter-spacing: -0.02em;
    }

    .subtitle {
      margin: 3px 0 0;
      color: var(--muted);
      font-size: 0.9rem;
    }

    .actions {
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
      justify-content: flex-end;
    }

    .timestamp {
      color: var(--muted);
      font-size: 0.85rem;
      white-space: nowrap;
    }

    button {
      appearance: none;
      border: 1px solid var(--panel-border);
      background: var(--panel);
      color: var(--text);
      min-height: 40px;
      min-width: 40px;
      border-radius: 10px;
      display: inline-grid;
      place-items: center;
      cursor: pointer;
      box-shadow: var(--shadow);
      transition: transform 0.12s, border-color 0.12s;
    }

    button:hover { border-color: var(--violet); transform: translateY(-1px); }
    button:active { transform: translateY(0); }
    button:focus-visible { outline: 3px solid rgba(167, 139, 250, 0.3); outline-offset: 2px; }

    .glass {
      background: var(--panel);
      backdrop-filter: blur(14px);
      border: 1px solid var(--panel-border);
      border-radius: 18px;
      box-shadow: var(--shadow);
    }

    .status-hero {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 28px;
      padding: 26px;
      margin-bottom: 22px;
      align-items: center;
    }

    .status-left { display: flex; flex-direction: column; gap: 18px; min-width: 0; }

    .status-header {
      display: flex;
      align-items: center;
      gap: 14px;
    }

    .status-dot {
      width: 14px;
      height: 14px;
      border-radius: 50%;
      background: var(--ok);
      box-shadow: 0 0 14px var(--ok);
      flex: 0 0 auto;
    }

    .status-dot.issue {
      background: var(--bad);
      box-shadow: 0 0 14px var(--bad);
    }

    .status-title {
      margin: 0;
      font-size: 1.6rem;
      font-weight: 800;
      letter-spacing: -0.02em;
    }

    .status-sub {
      color: var(--muted);
      font-size: 0.9rem;
    }

    .stat-pills {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
    }

    .pill {
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid var(--panel-border);
      border-radius: 999px;
      padding: 8px 14px;
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 0.85rem;
      color: var(--muted);
    }

    .pill strong {
      color: var(--text);
      font-size: 1.15rem;
      font-weight: 800;
    }

    .status-right {
      display: flex;
      align-items: center;
      gap: 20px;
      flex-wrap: wrap;
      justify-content: center;
    }

    .donut-wrap {
      position: relative;
      width: 130px;
      height: 130px;
      flex: 0 0 auto;
    }

    .donut {
      width: 100%;
      height: 100%;
      border-radius: 50%;
      background: conic-gradient(rgba(148, 163, 184, 0.2) 0% 100%);
      mask: radial-gradient(transparent 56%, black 57%);
      -webkit-mask: radial-gradient(transparent 56%, black 57%);
    }

    .donut-center {
      position: absolute;
      inset: 0;
      display: grid;
      place-items: center;
      font-size: 1.4rem;
      font-weight: 800;
    }

    .legend {
      display: grid;
      gap: 8px;
      font-size: 0.82rem;
      color: var(--muted);
    }

    .legend-item {
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .legend-dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      flex: 0 0 auto;
    }

    .legend-item strong { color: var(--text); margin-left: 4px; }

    .open-tasks { margin-bottom: 22px; }

    .panel-head {
      min-height: 56px;
      padding: 16px 18px 12px;
      border-bottom: 1px solid var(--line);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }

    .panel-title {
      font-size: 0.92rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text);
    }

    .panel-body { padding: 16px 18px 18px; }

    .task-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
      gap: 14px;
    }

    .task-card {
      position: relative;
      background: linear-gradient(145deg, rgba(255, 255, 255, 0.07), rgba(255, 255, 255, 0.02));
      border: 1px solid var(--panel-border);
      border-radius: 16px;
      padding: 18px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      min-width: 0;
      overflow: hidden;
      transition: transform 0.15s ease, box-shadow 0.15s ease;
    }

    .task-card:hover {
      transform: translateY(-3px);
      box-shadow: 0 16px 50px rgba(0, 0, 0, 0.5);
    }

    .task-card::before {
      content: "";
      position: absolute;
      left: 0;
      top: 0;
      bottom: 0;
      width: 4px;
      background: var(--line);
    }

    .task-card.overdue::before { background: var(--bad); }
    .task-card.in-progress::before { background: var(--info); }
    .task-card.completed::before { background: var(--ok); }

    .task-head {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
    }

    .task-title {
      font-size: 1.05rem;
      font-weight: 750;
      line-height: 1.3;
      overflow-wrap: anywhere;
    }

    .task-badges {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
      justify-content: flex-end;
    }

    .badge {
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 0.75rem;
      font-weight: 750;
      border: 1px solid transparent;
      white-space: nowrap;
    }

    .badge.ok { color: #bbf7d0; background: rgba(34, 197, 94, 0.14); border-color: rgba(34, 197, 94, 0.3); }
    .badge.warn { color: #fde68a; background: rgba(245, 158, 11, 0.14); border-color: rgba(245, 158, 11, 0.3); }
    .badge.bad { color: #fecaca; background: rgba(239, 68, 68, 0.14); border-color: rgba(239, 68, 68, 0.3); }
    .badge.info { color: #bae6fd; background: rgba(56, 189, 248, 0.14); border-color: rgba(56, 189, 248, 0.3); }
    .badge.idle { color: #cbd5e1; background: rgba(148, 163, 184, 0.12); border-color: rgba(148, 163, 184, 0.22); }

    .task-meta {
      color: var(--muted);
      font-size: 0.82rem;
      display: flex;
      flex-wrap: wrap;
      gap: 8px 14px;
    }

    .task-meta span { display: inline-flex; align-items: center; gap: 5px; }

    .task-note {
      color: var(--text);
      font-size: 0.9rem;
      overflow-wrap: anywhere;
      opacity: 0.92;
    }

    .task-foot {
      margin-top: auto;
      padding-top: 10px;
      border-top: 1px solid var(--line);
      color: var(--muted);
      font-size: 0.78rem;
    }

    .grid {
      display: grid;
      grid-template-columns: 1.15fr 0.85fr;
      gap: 16px;
      align-items: start;
    }

    .panel { min-width: 0; overflow: hidden; }

    .stack { display: grid; gap: 16px; }

    .rows { display: grid; gap: 8px; }

    .row {
      min-height: 42px;
      display: grid;
      grid-template-columns: minmax(90px, 0.42fr) minmax(0, 1fr) auto;
      align-items: center;
      gap: 10px;
      border-bottom: 1px solid var(--line);
      padding: 8px 0;
    }

    .row:last-child { border-bottom: 0; }

    .row-label {
      color: var(--muted);
      font-size: 0.78rem;
      font-weight: 700;
      text-transform: uppercase;
    }

    .row-value {
      min-width: 0;
      overflow-wrap: anywhere;
      font-weight: 650;
    }

    .ports {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(92px, 1fr));
      gap: 10px;
    }

    .port {
      min-height: 68px;
      border: 1px solid var(--panel-border);
      border-radius: 12px;
      padding: 10px;
      display: grid;
      gap: 4px;
      background: rgba(255, 255, 255, 0.03);
      transition: border-color 0.12s;
    }

    .port strong { font-size: 1.05rem; }
    .port span { color: var(--muted); font-size: 0.82rem; }
    .port.live { border-color: rgba(34, 197, 94, 0.45); background: rgba(34, 197, 94, 0.08); }

    .list {
      display: grid;
      gap: 8px;
      margin: 0;
      padding: 0;
      list-style: none;
    }

    .item {
      border: 1px solid var(--panel-border);
      border-radius: 10px;
      padding: 10px 12px;
      background: rgba(255, 255, 255, 0.03);
      min-width: 0;
    }

    .item-main { font-weight: 650; overflow-wrap: anywhere; }
    .item-meta { color: var(--muted); font-size: 0.82rem; margin-top: 3px; overflow-wrap: anywhere; }

    .empty {
      color: var(--muted);
      border: 1px dashed rgba(148, 163, 184, 0.25);
      border-radius: 10px;
      padding: 14px;
      background: rgba(255, 255, 255, 0.03);
    }

    .bar {
      height: 8px;
      border-radius: 999px;
      overflow: hidden;
      background: rgba(148, 163, 184, 0.15);
      margin-top: 8px;
    }

    .bar > span {
      display: block;
      height: 100%;
      width: 0;
      background: linear-gradient(90deg, var(--violet), #c084fc);
    }

    .error {
      border-color: rgba(239, 68, 68, 0.4);
      background: rgba(239, 68, 68, 0.08);
      color: #fecaca;
    }

    .btn-sm {
      appearance: none;
      border: 1px solid var(--panel-border);
      background: rgba(255, 255, 255, 0.05);
      color: var(--text);
      height: 32px;
      padding: 0 12px;
      border-radius: 8px;
      font-size: 0.82rem;
      font-weight: 700;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: border-color 0.12s, background 0.12s;
    }

    .btn-sm:hover { border-color: var(--violet); background: rgba(167, 139, 250, 0.1); }

    .task-edit {
      appearance: none;
      background: transparent;
      border: 1px solid var(--panel-border);
      color: var(--muted);
      width: 28px;
      height: 28px;
      border-radius: 8px;
      display: inline-grid;
      place-items: center;
      cursor: pointer;
      flex: 0 0 auto;
      transition: color 0.12s, border-color 0.12s;
    }

    .task-edit:hover { color: var(--text); border-color: var(--violet); }

    .modal-overlay {
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.6);
      backdrop-filter: blur(6px);
      z-index: 100;
      display: none;
      align-items: center;
      justify-content: center;
      padding: 20px;
    }

    .modal-overlay.open { display: flex; }

    .modal {
      width: min(560px, 100%);
      max-height: calc(100vh - 40px);
      overflow: auto;
      padding: 22px;
    }

    .modal-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 18px;
    }

    .modal-title { margin: 0; font-size: 1.25rem; font-weight: 800; }

    .modal-close {
      appearance: none;
      background: transparent;
      border: none;
      color: var(--muted);
      width: 34px;
      height: 34px;
      border-radius: 8px;
      cursor: pointer;
      display: grid;
      place-items: center;
    }

    .modal-close:hover { color: var(--text); background: rgba(255, 255, 255, 0.05); }

    .form-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 14px;
    }

    .field {
      display: flex;
      flex-direction: column;
      gap: 6px;
      min-width: 0;
    }

    .field.full { grid-column: 1 / -1; }

    .field label {
      font-size: 0.72rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
    }

    .field input,
    .field select,
    .field textarea {
      appearance: none;
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid var(--panel-border);
      border-radius: 10px;
      padding: 10px 12px;
      color: var(--text);
      font: inherit;
      outline: none;
      transition: border-color 0.12s, background 0.12s;
    }

    .field input:focus,
    .field select:focus,
    .field textarea:focus {
      border-color: var(--violet);
      background: rgba(255, 255, 255, 0.08);
    }

    .field textarea { min-height: 110px; resize: vertical; }

    .modal-actions {
      display: flex;
      align-items: center;
      justify-content: flex-end;
      gap: 10px;
      margin-top: 20px;
      flex-wrap: wrap;
    }

    .modal-actions .left { margin-right: auto; }

    .btn {
      appearance: none;
      border: 1px solid var(--panel-border);
      background: rgba(255, 255, 255, 0.06);
      color: var(--text);
      min-height: 40px;
      padding: 0 18px;
      border-radius: 10px;
      font-weight: 700;
      cursor: pointer;
      transition: transform 0.12s, border-color 0.12s, background 0.12s;
    }

    .btn:hover { transform: translateY(-1px); }

    .btn-primary {
      background: linear-gradient(135deg, #4f46e5, #7c3aed);
      border-color: transparent;
      color: #fff;
    }

    .btn-primary:hover { filter: brightness(1.1); }

    .btn-danger {
      background: rgba(239, 68, 68, 0.12);
      border-color: rgba(239, 68, 68, 0.35);
      color: #fecaca;
    }

    .btn-danger:hover { background: rgba(239, 68, 68, 0.2); }

    .form-error {
      color: #fecaca;
      font-size: 0.85rem;
      background: rgba(239, 68, 68, 0.1);
      border: 1px solid rgba(239, 68, 68, 0.3);
      border-radius: 8px;
      padding: 10px 12px;
      display: none;
    }

    .form-error.visible { display: block; }

    .task-link {
      color: var(--info);
      text-decoration: none;
      font-weight: 650;
    }

    .task-link:hover { text-decoration: underline; }

    .task-tags {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
    }

    .task-tag {
      display: inline-flex;
      align-items: center;
      min-height: 22px;
      border-radius: 999px;
      padding: 2px 10px;
      font-size: 0.72rem;
      font-weight: 700;
      background: rgba(255, 255, 255, 0.08);
      border: 1px solid var(--panel-border);
      white-space: nowrap;
    }

    .enrich-list {
      display: grid;
      gap: 8px;
      max-height: 260px;
      overflow: auto;
      padding-right: 4px;
    }

    .enrich-item {
      display: flex;
      flex-direction: column;
      gap: 4px;
      padding: 10px;
      border: 1px solid var(--panel-border);
      border-radius: 10px;
      background: rgba(255, 255, 255, 0.03);
      font-size: 0.85rem;
    }

    .enrich-item strong { color: var(--text); font-weight: 650; }
    .enrich-item code {
      color: var(--info);
      background: rgba(56, 189, 248, 0.1);
      padding: 1px 5px;
      border-radius: 4px;
      font-size: 0.8rem;
    }

    .overview {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 16px;
      margin-bottom: 22px;
    }

    .metric {
      background: var(--panel);
      border: 1px solid var(--panel-border);
      border-radius: 16px;
      padding: 16px;
      min-height: 112px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 12px;
      box-shadow: var(--shadow);
    }

    .metric-label {
      color: var(--muted);
      font-size: 0.78rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }

    .metric-value {
      font-size: 1.6rem;
      font-weight: 800;
      line-height: 1;
      overflow-wrap: anywhere;
    }

    .metric-detail {
      color: var(--muted);
      font-size: 0.88rem;
      min-height: 1.25rem;
    }

    @media (max-width: 900px) {
      .status-hero { grid-template-columns: 1fr; justify-items: start; }
      .grid { grid-template-columns: 1fr; }
      .overview { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }

    @media (max-width: 560px) {
      .app { padding: 18px 14px 30px; }
      .topbar { align-items: flex-start; flex-direction: column; }
      .actions { width: 100%; justify-content: space-between; }
      .task-grid { grid-template-columns: 1fr; }
      .status-right { width: 100%; justify-content: flex-start; }
      .row { grid-template-columns: 1fr auto; }
      .row-label { grid-column: 1 / -1; }
      .timestamp { white-space: normal; }
      .overview { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <main class="app">
    <header class="topbar">
      <div class="brand">
        <div class="mark" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" role="img">
            <path d="M4 7.5h16M4 12h16M4 16.5h16" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
            <path d="M7 5v14M17 5v14" stroke="currentColor" stroke-width="2" stroke-linecap="round" opacity=".72"/>
          </svg>
        </div>
        <div>
          <h1>Personal API Hub</h1>
          <p class="subtitle">Pixel workstation state</p>
        </div>
      </div>
      <div class="actions">
        <span id="updated" class="timestamp">Loading</span>
        <button id="refresh" type="button" title="Refresh" aria-label="Refresh">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M20 12a8 8 0 1 1-2.34-5.66" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
            <path d="M20 4v6h-6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
        </button>
      </div>
    </header>

    <section class="glass status-hero" aria-label="Overall status">
      <div class="status-left">
        <div class="status-header">
          <div id="status-dot" class="status-dot"></div>
          <div>
            <h2 id="status-title" class="status-title">Loading</h2>
            <p id="status-sub" class="status-sub">Connecting to workstation API</p>
          </div>
        </div>
        <div class="stat-pills">
          <div class="pill">Open <strong id="status-open">--</strong></div>
          <div class="pill">Due today <strong id="status-due">--</strong></div>
          <div class="pill">Overdue <strong id="status-overdue">--</strong></div>
          <div class="pill">In progress <strong id="status-progress">--</strong></div>
        </div>
      </div>
      <div class="status-right">
        <div class="donut-wrap" aria-hidden="true">
          <div id="status-donut" class="donut"></div>
          <div id="status-donut-center" class="donut-center">--</div>
        </div>
        <div id="status-legend" class="legend"></div>
      </div>
    </section>

    <section class="overview" aria-label="Overview">
      <article class="metric"><div><div class="metric-label">Health</div><div id="health-value" class="metric-value">--</div></div><div id="health-detail" class="metric-detail">--</div></article>
      <article class="metric"><div><div class="metric-label">Open Tasks</div><div id="tasks-value" class="metric-value">--</div></div><div id="tasks-detail" class="metric-detail">--</div></article>
      <article class="metric"><div><div class="metric-label">Live Ports</div><div id="ports-value" class="metric-value">--</div></div><div id="ports-detail" class="metric-detail">--</div></article>
      <article class="metric"><div><div class="metric-label">Models</div><div id="models-value" class="metric-value">--</div></div><div id="models-detail" class="metric-detail">--</div></article>
    </section>

    <section class="glass open-tasks" aria-label="Open Tasks">
      <div class="panel-head">
        <div class="panel-title">Open Tasks</div>
        <div style="display:flex;align-items:center;gap:10px;">
          <span id="open-tasks-badge" class="badge idle">Pending</span>
          <button id="new-task" class="btn-sm" type="button" title="New task">+ Task</button>
        </div>
      </div>
      <div class="panel-body">
        <div class="task-grid" id="open-tasks-list"></div>
      </div>
    </section>

    <div id="task-modal" class="modal-overlay" aria-hidden="true">
      <div class="glass modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
        <div class="modal-head">
          <h2 id="modal-title" class="modal-title">Edit Task</h2>
          <button id="modal-close" class="modal-close" type="button" aria-label="Close">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M18 6 6 18M6 6l12 12" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
            </svg>
          </button>
        </div>
        <form id="task-form" class="form-grid">
          <input type="hidden" id="task-id">
          <div class="field full">
            <label for="task-name">Name</label>
            <input type="text" id="task-name" name="name" required>
          </div>
          <div class="field">
            <label for="task-status">Status</label>
            <select id="task-status" name="status">
              <option value="Todo">Todo</option>
              <option value="In Progress">In Progress</option>
              <option value="Completed">Completed</option>
            </select>
          </div>
          <div class="field">
            <label for="task-priority">Priority</label>
            <select id="task-priority" name="priority">
              <option value="low">low</option>
              <option value="medium">medium</option>
              <option value="high">high</option>
            </select>
          </div>
          <div class="field">
            <label for="task-category">Category</label>
            <input type="text" id="task-category" name="category">
          </div>
          <div class="field">
            <label for="task-phase">Phase</label>
            <input type="number" id="task-phase" name="phase" min="0" step="1">
          </div>
          <div class="field">
            <label for="task-due">Due date</label>
            <input type="date" id="task-due" name="due_date">
          </div>
          <div class="field">
            <label for="task-issue">GitHub issue</label>
            <input type="text" id="task-issue" name="github_issue" placeholder="42">
          </div>
          <div class="field full">
            <label for="task-notes">Notes</label>
            <textarea id="task-notes" name="notes" placeholder="Short description..."></textarea>
          </div>
          <div class="field full form-error" id="form-error"></div>
          <div class="modal-actions full">
            <button type="button" id="task-delete" class="btn btn-danger left" style="display:none;">Delete</button>
            <button type="button" id="modal-cancel" class="btn">Cancel</button>
            <button type="submit" class="btn btn-primary">Save</button>
          </div>
        </form>
      </div>
    </div>

    <section class="grid">
      <div class="stack">
        <section class="glass panel">
          <div class="panel-head"><div class="panel-title">System</div><span id="system-badge" class="badge idle">Pending</span></div>
          <div class="panel-body rows" id="system-rows"></div>
        </section>

        <section class="glass panel">
          <div class="panel-head"><div class="panel-title">Ports</div><span id="ports-badge" class="badge idle">Pending</span></div>
          <div class="panel-body"><div class="ports" id="ports-list"></div></div>
        </section>
      </div>

      <div class="stack">
        <section class="glass panel">
          <div class="panel-head"><div class="panel-title">Android</div><span id="android-badge" class="badge idle">Pending</span></div>
          <div class="panel-body rows" id="android-rows"></div>
        </section>

        <section class="glass panel">
          <div class="panel-head"><div class="panel-title">Task Summary</div><span id="tasks-badge" class="badge idle">Pending</span></div>
          <div class="panel-body rows" id="tasks-rows"></div>
        </section>

        <section class="glass panel">
          <div class="panel-head">
            <div class="panel-title">Enrichment</div>
            <span id="enrich-badge" class="badge idle">Pending</span>
          </div>
          <div class="panel-body">
            <div id="enrich-actions" style="display:flex;gap:8px;margin-bottom:12px;flex-wrap:wrap;">
              <button id="enrich-preview" class="btn-sm" type="button">Preview</button>
              <button id="enrich-apply" class="btn-sm" type="button">Apply all</button>
            </div>
            <div class="enrich-list" id="enrich-list">
              <div class="empty">Press Preview to see proposed changes.</div>
            </div>
          </div>
        </section>

        <section class="glass panel">
          <div class="panel-head"><div class="panel-title">Recent Failures</div><span id="audit-badge" class="badge idle">Pending</span></div>
          <div class="panel-body"><ul class="list" id="failures-list"></ul></div>
        </section>
      </div>
    </section>
  </main>

  <script>
    const paths = ["/health", "/status", "/ports", "/models", "/adb", "/tasks/summary", "/tasks/current", "/tasks/enrich/preview", "/audit/failures"];
    const $ = (id) => document.getElementById(id);
    let githubRepo = "";

    function badge(text, tone = "idle") {
      return `<span class="badge ${tone}">${escapeHtml(text)}</span>`;
    }

    function escapeHtml(value) {
      return String(value ?? "").replace(/[&<>"']/g, (char) => {
        switch (char.charCodeAt(0)) {
          case 34: return "&quot;";
          case 38: return "&amp;";
          case 39: return "&#39;";
          case 60: return "&lt;";
          case 62: return "&gt;";
          default: return char;
        }
      });
    }

    function row(label, value, status = "") {
      return `<div class="row"><div class="row-label">${escapeHtml(label)}</div><div class="row-value">${escapeHtml(value)}</div>${status}</div>`;
    }

    function formatMb(value) {
      return Number.isFinite(value) ? `${value.toLocaleString()} MB` : "Unavailable";
    }

    function percentBar(value) {
      const width = Math.max(0, Math.min(100, Number(value) || 0));
      return `<div class="bar" aria-hidden="true"><span style="width:${width}%"></span></div>`;
    }

    async function loadJson(path) {
      const response = await fetch(path, { cache: "no-store" });
      if (!response.ok) throw new Error(`${path} ${response.status}`);
      return response.json();
    }

    async function refresh() {
      $("updated").textContent = "Refreshing";
      try {
        const [health, status, ports, models, adb, tasks, currentTasks, enrich, audit] = await Promise.all(paths.map(loadJson));
        currentTaskItems = currentTasks.items || [];
        githubRepo = status.config?.github_repo || "";
        renderHero({health, tasks});
        renderOverview({health, status, ports, models, tasks});
        renderSystem(status);
        renderPorts(ports);
        renderAndroid(adb);
        renderTasks(tasks);
        renderOpenTasks(currentTasks);
        renderEnrichment(enrich);
        renderAudit(audit);
        $("updated").textContent = `Updated ${new Date().toLocaleTimeString([], {hour: "2-digit", minute: "2-digit", second: "2-digit"})}`;
      } catch (error) {
        renderError(error);
      }
    }

    function renderHero({health, tasks}) {
      const online = health.ok;
      $("status-dot").classList.toggle("issue", !online);
      $("status-title").textContent = online ? "Online" : "Issue";
      $("status-sub").textContent = health.time ? `Last health check ${health.time}` : "Live API";

      const counts = tasks.counts || {};
      const open = tasks.open_total ?? 0;
      const due = tasks.due_today ?? 0;
      const overdue = tasks.overdue ?? 0;
      const inProgress = counts["In Progress"] || 0;
      $("status-open").textContent = open;
      $("status-due").textContent = due;
      $("status-overdue").textContent = overdue;
      $("status-progress").textContent = inProgress;

      const total = Object.values(counts).reduce((sum, value) => sum + Number(value || 0), 0);
      const segments = [
        {value: counts.Todo || 0, color: "#64748b", label: "Todo"},
        {value: inProgress, color: "#38bdf8", label: "In Progress"},
        {value: counts.Completed || 0, color: "#22c55e", label: "Completed"},
      ];
      let current = 0;
      const gradient = [];
      const legend = [];
      segments.forEach((seg) => {
        if (seg.value && total) {
          const pct = (seg.value / total) * 100;
          gradient.push(`${seg.color} ${current}% ${current + pct}%`);
          current += pct;
          legend.push(`<div class="legend-item"><span class="legend-dot" style="background:${seg.color}"></span>${escapeHtml(seg.label)} <strong>${seg.value}</strong></div>`);
        }
      });
      $("status-donut").style.background = gradient.length ? `conic-gradient(${gradient.join(", ")})` : "conic-gradient(rgba(148, 163, 184, 0.2) 0% 100%)";
      $("status-donut-center").textContent = total;
      $("status-legend").innerHTML = legend.length ? legend.join("") : '<div class="legend-item">No tasks</div>';
    }

    function renderOverview(data) {
      $("health-value").textContent = data.health.ok ? "Online" : "Issue";
      $("health-detail").textContent = data.health.time || "Live API";

      const open = data.tasks.open_total ?? Object.values(data.tasks.counts || {}).reduce((sum, value) => sum + Number(value || 0), 0);
      $("tasks-value").textContent = data.tasks.available ? open : "No DB";
      $("tasks-detail").textContent = data.tasks.available ? `${data.tasks.due_today || 0} due today, ${data.tasks.overdue || 0} overdue` : "Task database unavailable";

      const livePorts = (data.ports.ports || []).filter((port) => port.listening).length;
      $("ports-value").textContent = data.ports.available ? livePorts : "No scan";
      $("ports-detail").textContent = data.ports.available ? `${(data.ports.ports || []).length} tracked ports` : "Port scanner unavailable";

      $("models-value").textContent = data.models.available ? (data.models.models || []).length : "No Ollama";
      $("models-detail").textContent = data.models.available ? (data.models.running ? "Ollama running" : "Ollama installed") : "Ollama unavailable";
    }

    function renderSystem(status) {
      const memory = status.device?.memory || {};
      const disk = status.device?.disk || {};
      const runtime = status.runtime || {};
      const diskTone = Number(disk.used_percent) >= 90 ? "bad" : Number(disk.used_percent) >= 75 ? "warn" : "ok";
      $("system-badge").outerHTML = badge("Live", "ok").replace("<span", '<span id="system-badge"');
      $("system-rows").innerHTML = [
        row("Memory", `${formatMb(memory.used_mb)} used of ${formatMb(memory.total_mb)}`),
        row("Disk", `${disk.used_percent ?? "--"}% used, ${disk.free_gb ?? "--"} GB free`, badge(diskTone === "ok" ? "OK" : diskTone === "warn" ? "Watch" : "Full", diskTone)) + percentBar(disk.used_percent),
        row("Tmux", `${(runtime.tmux_sessions || []).length} sessions`, (runtime.tmux_sessions || []).length ? badge("Active", "info") : badge("None", "idle")),
        row("Syncthing", runtime.syncthing_running ? "Running" : "Stopped", badge(runtime.syncthing_running ? "On" : "Off", runtime.syncthing_running ? "ok" : "idle")),
        row("Agent Monitor", runtime.agent_monitor_running ? "Running" : "Stopped", badge(runtime.agent_monitor_running ? "On" : "Off", runtime.agent_monitor_running ? "ok" : "idle"))
      ].join("");
    }

    function renderPorts(data) {
      const ports = data.ports || [];
      const live = ports.filter((port) => port.listening).length;
      $("ports-badge").outerHTML = badge(data.available ? `${live} live` : "Unavailable", data.available ? (live ? "ok" : "idle") : "warn").replace("<span", '<span id="ports-badge"');
      $("ports-list").innerHTML = ports.length ? ports.map((port) => `
        <div class="port ${port.listening ? "live" : ""}">
          <strong>${escapeHtml(port.port)}</strong>
          <span>${port.listening ? "Listening" : "Idle"}</span>
        </div>
      `).join("") : `<div class="empty">No tracked ports.</div>`;
    }

    function renderAndroid(data) {
      const devices = data.devices || [];
      const tunnels = data.tunnels || [];
      $("android-badge").outerHTML = badge(data.available ? (devices.length ? "Device" : "Ready") : "Missing", data.available ? (devices.length ? "ok" : "idle") : "warn").replace("<span", '<span id="android-badge"');
      $("android-rows").innerHTML = [
        row("ADB", data.available ? "Available" : "Not installed", badge(data.available ? "OK" : "Missing", data.available ? "ok" : "warn")),
        row("Devices", devices.length ? devices.join(", ") : "None connected"),
        row("Reverse Tunnels", tunnels.length ? tunnels.join(" | ") : "None")
      ].join("");
    }

    function renderTasks(data) {
      const counts = data.counts || {};
      const open = data.open_total ?? Object.values(counts).reduce((sum, value) => sum + Number(value || 0), 0);
      $("tasks-badge").outerHTML = badge(data.available ? `${open} open` : "No DB", data.available ? (data.overdue ? "bad" : "ok") : "warn").replace("<span", '<span id="tasks-badge"');
      $("tasks-rows").innerHTML = data.available ? [
        row("Todo", counts.Todo || 0),
        row("In Progress", counts["In Progress"] || 0),
        row("Completed", counts.Completed || 0),
        row("Due Today", data.due_today || 0, badge(data.due_today ? "Due" : "Clear", data.due_today ? "info" : "ok")),
        row("Overdue", data.overdue || 0, badge(data.overdue ? "Late" : "Clear", data.overdue ? "bad" : "ok"))
      ].join("") : `<div class="empty">${escapeHtml(data.db_path || "Task database")} unavailable.</div>`;
    }

    function relativeDue(dueDate, overdue) {
      if (!dueDate) return "";
      const today = new Date();
      today.setHours(0, 0, 0, 0);
      const d = new Date(dueDate);
      d.setHours(0, 0, 0, 0);
      const diff = Math.round((d - today) / (1000 * 60 * 60 * 24));
      if (overdue) return diff === -1 ? "1 day overdue" : `${Math.abs(diff)} days overdue`;
      if (diff === 0) return "Due today";
      if (diff === 1) return "Due tomorrow";
      if (diff === -1) return "Due yesterday";
      return `Due in ${diff} days`;
    }

    function issueLink(issue) {
      if (!issue) return "";
      const url = githubRepo ? `https://github.com/${escapeHtml(githubRepo)}/issues/${escapeHtml(issue)}` : "";
      return url
        ? `<a class="task-link" href="${url}" target="_blank" rel="noopener">Issue #${escapeHtml(issue)}</a>`
        : `Issue #${escapeHtml(issue)}`;
    }

    function renderTags(tags) {
      if (!tags || !tags.length) return "";
      return `<div class="task-tags">${tags.map((tag) => `
        <span class="task-tag" style="border-color:${escapeHtml(tag.color)};color:${escapeHtml(tag.color)}">${escapeHtml(tag.name)}</span>
      `).join("")}</div>`;
    }

    function renderOpenTasks(data) {
      const items = data.items || [];
      const available = data.available;
      const liveCount = items.length;
      $("open-tasks-badge").outerHTML = badge(available ? `${liveCount} open` : "No DB", available ? (liveCount ? "info" : "idle") : "warn").replace("<span", '<span id="open-tasks-badge"');
      $("open-tasks-list").innerHTML = available ? (items.length ? items.map((item) => {
        const statusTone = item.overdue ? "bad" : item.status === "In Progress" ? "info" : "idle";
        const priorityTone = item.priority === "high" ? "bad" : item.priority === "medium" ? "warn" : "idle";
        const cardClass = ["task-card", item.overdue ? "overdue" : "", item.status === "In Progress" ? "in-progress" : ""].filter(Boolean).join(" ");
        const dueText = relativeDue(item.due_date, item.overdue);
        const note = item.note ? item.note : "No notes";
        const updated = item.updated_at ? `Updated ${escapeHtml(item.updated_at)}` : "";
        const metaParts = [
          item.category ? `Category: ${escapeHtml(item.category)}` : "",
          item.project_name ? `Project: ${escapeHtml(item.project_name)}` : "",
          `Phase: ${escapeHtml(item.phase)}`,
          dueText,
          issueLink(item.github_issue),
        ].filter(Boolean);
        return `
          <article class="${cardClass}" data-task-id="${item.id}">
            <div class="task-head">
              <div class="task-title">${escapeHtml(item.name)}</div>
              <div style="display:flex;align-items:center;gap:8px;">
                <div class="task-badges">
                  ${badge(item.status, statusTone)}
                  ${badge(item.priority, priorityTone)}
                </div>
                <button type="button" class="task-edit" data-task-id="${item.id}" title="Edit task" aria-label="Edit task">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                    <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                    <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                  </svg>
                </button>
              </div>
            </div>
            <div class="task-meta">${metaParts.map((part) => `<span>${part}</span>`).join("")}</div>
            ${renderTags(item.tags)}
            <div class="task-note">${escapeHtml(note)}</div>
            <div class="task-foot">${escapeHtml(updated)}</div>
          </article>
        `;
      }).join("") : `<div class="empty">No open tasks.</div>`) : `<div class="empty">${escapeHtml(data.db_path || "Task database")} unavailable.</div>`;
    }

    function renderAudit(data) {
      const failures = data.failures || [];
      $("audit-badge").outerHTML = badge(data.available ? `${failures.length} recent` : "No DB", data.available ? (failures.length ? "warn" : "ok") : "idle").replace("<span", '<span id="audit-badge"');
      $("failures-list").innerHTML = failures.length ? failures.map((failure) => `
        <li class="item">
          <div class="item-main">${escapeHtml(failure.command)}</div>
          <div class="item-meta">exit ${escapeHtml(failure.exit_code)} - ${escapeHtml(failure.ts)}</div>
        </li>
      `).join("") : `<li class="empty">No recent failures.</li>`;
    }

    function renderError(error) {
      $("updated").textContent = "Refresh failed";
      $("status-title").textContent = "Offline";
      $("status-sub").textContent = escapeHtml(error.message);
      $("status-dot").classList.add("issue");
      $("system-rows").innerHTML = `<div class="empty error">${escapeHtml(error.message)}</div>`;
      $("open-tasks-list").innerHTML = `<div class="empty error">Could not load tasks: ${escapeHtml(error.message)}</div>`;
    }

    let modalTaskId = null;
    let currentTaskItems = [];

    function openTaskModal(task) {
      modalTaskId = task ? task.id : null;
      $("modal-title").textContent = task ? "Edit Task" : "New Task";
      $("task-id").value = task ? task.id : "";
      $("task-name").value = task ? task.name : "";
      $("task-status").value = task ? task.status : "Todo";
      $("task-priority").value = task ? task.priority : "medium";
      $("task-category").value = task ? task.category : "";
      $("task-phase").value = task ? task.phase : 0;
      $("task-due").value = task && task.due_date && /^\\d{4}-\\d{2}-\\d{2}$/.test(task.due_date) ? task.due_date : "";
      $("task-issue").value = task ? task.github_issue : "";
      $("task-notes").value = task ? (task.notes_full || task.note || "") : "";
      $("task-delete").style.display = task ? "inline-flex" : "none";
      $("form-error").textContent = "";
      $("form-error").classList.remove("visible");
      $("task-modal").classList.add("open");
      $("task-modal").setAttribute("aria-hidden", "false");
      $("task-name").focus();
    }

    function closeTaskModal() {
      modalTaskId = null;
      $("task-modal").classList.remove("open");
      $("task-modal").setAttribute("aria-hidden", "true");
      $("task-form").reset();
      $("form-error").textContent = "";
      $("form-error").classList.remove("visible");
    }

    function showFormError(message) {
      $("form-error").textContent = message;
      $("form-error").classList.add("visible");
    }

    async function saveTask(event) {
      event.preventDefault();
      const fields = {
        name: $("task-name").value.trim(),
        status: $("task-status").value,
        priority: $("task-priority").value,
        category: $("task-category").value.trim(),
        phase: $("task-phase").value === "" ? 0 : parseInt($("task-phase").value, 10),
        due_date: $("task-due").value || null,
        github_issue: $("task-issue").value.trim() || null,
        notes: $("task-notes").value.trim(),
      };
      if (!fields.name) {
        showFormError("Task name is required.");
        return;
      }
      const path = modalTaskId ? `/tasks/${modalTaskId}` : "/tasks";
      const method = modalTaskId ? "PATCH" : "POST";
      try {
        const response = await fetch(path, {
          method,
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify(fields),
        });
        const result = await response.json();
        if (!response.ok || !result.ok) {
          showFormError(result.error || `Save failed (${response.status})`);
          return;
        }
        closeTaskModal();
        await refresh();
      } catch (error) {
        showFormError(error.message);
      }
    }

    async function deleteTask() {
      if (!modalTaskId) return;
      if (!confirm("Delete this task?")) return;
      try {
        const response = await fetch(`/tasks/${modalTaskId}`, {method: "DELETE"});
        const result = await response.json();
        if (!response.ok || !result.ok) {
          showFormError(result.error || `Delete failed (${response.status})`);
          return;
        }
        closeTaskModal();
        await refresh();
      } catch (error) {
        showFormError(error.message);
      }
    }

    function renderEnrichment(data) {
      const available = data.available;
      const proposals = data.proposals || [];
      $("enrich-badge").outerHTML = badge(available ? `${proposals.length} pending` : "No DB", available ? (proposals.length ? "warn" : "ok") : "warn").replace("<span", '<span id="enrich-badge"');
      if (!available) {
        $("enrich-list").innerHTML = `<div class="empty">${escapeHtml(data.db_path || "Task database")} unavailable.</div>`;
        return;
      }
      if (!proposals.length) {
        $("enrich-list").innerHTML = `<div class="empty">No enrichment suggestions.</div>`;
        return;
      }
      $("enrich-list").innerHTML = proposals.map((proposal) => {
        const changes = Object.entries(proposal.changes).map(([key, value]) => `<code>${escapeHtml(key)}</code> → ${escapeHtml(String(value))}`).join(", ");
        return `<div class="enrich-item"><strong>${escapeHtml(proposal.name)}</strong><div>${changes}</div></div>`;
      }).join("");
    }

    async function loadEnrichmentPreview() {
      try {
        $("enrich-list").innerHTML = `<div class="empty">Loading suggestions...</div>`;
        const data = await loadJson("/tasks/enrich/preview");
        renderEnrichment(data);
      } catch (error) {
        $("enrich-list").innerHTML = `<div class="empty error">${escapeHtml(error.message)}</div>`;
      }
    }

    async function applyEnrichment() {
      if (!confirm("Apply all enrichment suggestions?")) return;
      try {
        $("enrich-list").innerHTML = `<div class="empty">Applying...</div>`;
        const response = await fetch("/tasks/enrich/apply", {method: "POST"});
        const result = await response.json();
        if (!response.ok || !result.ok) {
          $("enrich-list").innerHTML = `<div class="empty error">${escapeHtml(result.error || "Apply failed")}</div>`;
          return;
        }
        await refresh();
      } catch (error) {
        $("enrich-list").innerHTML = `<div class="empty error">${escapeHtml(error.message)}</div>`;
      }
    }

    function onTaskListClick(event) {
      const button = event.target.closest(".task-edit");
      if (!button) return;
      const id = Number(button.getAttribute("data-task-id"));
      const task = currentTaskItems.find((item) => item.id === id);
      if (task) openTaskModal(task);
    }

    $("open-tasks-list").addEventListener("click", onTaskListClick);
    $("new-task").addEventListener("click", () => openTaskModal(null));
    $("modal-close").addEventListener("click", closeTaskModal);
    $("modal-cancel").addEventListener("click", closeTaskModal);
    $("task-form").addEventListener("submit", saveTask);
    $("task-delete").addEventListener("click", deleteTask);
    $("task-modal").addEventListener("click", (event) => {
      if (event.target === $("task-modal")) closeTaskModal();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && $("task-modal").classList.contains("open")) closeTaskModal();
    });
    $("enrich-preview").addEventListener("click", loadEnrichmentPreview);
    $("enrich-apply").addEventListener("click", applyEnrichment);

    $("refresh").addEventListener("click", refresh);
    refresh();
    setInterval(refresh, 30000);
  </script>
</body>
</html>
"""


class _ApiServer(ThreadingHTTPServer):
    settings: Settings

    def __init__(
        self,
        server_address: tuple[str, int],
        RequestHandlerClass: type[BaseHTTPRequestHandler],
        settings: Settings,
    ) -> None:
        super().__init__(server_address, RequestHandlerClass)
        self.settings = settings


class ApiHandler(BaseHTTPRequestHandler):
    @property
    def settings(self) -> Settings:
        return cast(_ApiServer, self.server).settings

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _parse_task_id(self, path: str) -> int | None:
        match = re.fullmatch(r"/tasks/(\d+)", path)
        return int(match.group(1)) if match else None

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        body = self.rfile.read(length).decode("utf-8")
        return json.loads(body)

    def _authorized(self) -> bool:
        """Return True if the request may proceed.

        When ``Settings.api_key`` is empty (the default) every request is
        allowed. Otherwise callers must send a matching ``X-API-Key`` header,
        except for the public health/discovery endpoints. On failure a 401 is
        written and ``False`` is returned.
        """
        api_key = self.settings.api_key
        if not api_key:
            return True
        normalized_path = self.path.rstrip("/") or "/"
        if normalized_path in PUBLIC_PATHS:
            return True
        provided = self.headers.get("X-API-Key", "")
        if not provided:
            auth_header = self.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                provided = auth_header[7:].strip()
        if hmac.compare_digest(provided, api_key):
            return True
        self._send_json(
            {"ok": False, "error": "unauthorized"},
            HTTPStatus.UNAUTHORIZED,
        )
        return False

    def do_GET(self) -> None:
        if not self._authorized():
            return
        parsed_url = urllib.parse.urlparse(self.path)
        raw_path = parsed_url.path
        query_params = urllib.parse.parse_qs(parsed_url.query)
        normalized_path = raw_path.rstrip("/") or "/"

        if normalized_path == "/ws/telemetry":
            self._handle_ws_telemetry()
            return

        if normalized_path == "/dashboard":
            self._send_html(DASHBOARD_HTML)
            return

        task_id = self._parse_task_id(normalized_path)
        if task_id is not None:
            payload = task_get(self.settings.db_path, task_id)
            if not payload.get("available"):
                self._send_json(
                    {"ok": False, "error": "database unavailable"},
                    HTTPStatus.SERVICE_UNAVAILABLE,
                )
                return
            if payload.get("item") is None:
                self._send_json(
                    {"ok": False, "error": "task not found"},
                    HTTPStatus.NOT_FOUND,
                )
                return
            self._send_json({"ok": True, "item": payload["item"]})
            return

        limit_val = 12
        if query_params.get("limit") and query_params["limit"][0].isdigit():
            limit_val = int(query_params["limit"][0])
        status_val = query_params.get("status", [None])[0]
        category_val = query_params.get("category", [None])[0]
        search_val = query_params.get("search", [None])[0]

        routes = {
            "/": root_payload,
            "/health": health_payload,
            "/status": lambda: status_payload(self.settings),
            "/projects": lambda: projects_payload(self.settings.db_path),
            "/tags": lambda: tags_payload(self.settings.db_path),
            "/tasks/summary": lambda: task_summary(self.settings.db_path),
            "/tasks/current": lambda: task_items(
                self.settings.db_path,
                limit=limit_val,
                status_filter=status_val,
                category_filter=category_val,
                search_query=search_val,
            ),
            "/tasks/focus": lambda: task_items(
                self.settings.db_path,
                limit=limit_val,
                status_filter=status_val,
                category_filter=category_val,
                search_query=search_val,
            ),
            "/tasks/export": lambda: tasks_export(self.settings.db_path),
            "/tasks/enrich/preview": lambda: enrichment_preview(self.settings.db_path),
            "/ports": lambda: ports_payload(self.settings.dev_ports),
            "/adb": android_payload,
            "/models": models_payload,
            "/audit/failures": lambda: audit_failures(self.settings.db_path),
            "/audit/security": lambda: security_audit_payload(self.settings.db_path, self.settings.dev_ports),
            "/audit/motd": lambda: motd_payload(self.settings.db_path, self.settings.dev_ports),
        }
        handler = routes.get(normalized_path)
        if handler is None:
            self._send_json(
                {"ok": False, "error": "not found", "path": self.path},
                HTTPStatus.NOT_FOUND,
            )
            return
        self._send_json(handler())

    def do_POST(self) -> None:
        if not self._authorized():
            return
        normalized_path = self.path.rstrip("/") or "/"
        if normalized_path == "/tasks":
            try:
                fields = self._read_json_body()
            except json.JSONDecodeError as e:
                self._send_json(
                    {"ok": False, "error": f"invalid json: {e}"},
                    HTTPStatus.BAD_REQUEST,
                )
                return
            result = task_create(self.settings.db_path, fields)
            if not result.get("ok"):
                self._send_json(result, HTTPStatus.BAD_REQUEST)
                return
            self._send_json(result, HTTPStatus.CREATED)
            return

        if normalized_path == "/tasks/enrich/apply":
            result = enrichment_apply(self.settings.db_path)
            if not result.get("ok"):
                self._send_json(result, HTTPStatus.SERVICE_UNAVAILABLE)
                return
            self._send_json(result)
            return

        if normalized_path == "/actions/adb/restart":
            kill = run_command(["adb", "kill-server"], timeout=5.0)
            if kill is None:
                self._send_json({"ok": False, "error": "adb not available"}, HTTPStatus.SERVICE_UNAVAILABLE)
                return
            start = run_command(["adb", "start-server"], timeout=10.0)
            ok = start is not None and start.returncode == 0
            self._send_json({"ok": ok, "message": "ADB server restarted" if ok else start.stderr.strip() if start else "timeout"})
            return

        if normalized_path == "/actions/tunnel/refresh":
            if not command_exists("adb"):
                self._send_json({"ok": False, "error": "adb not available"}, HTTPStatus.SERVICE_UNAVAILABLE)
                return
            tunnels = adb_status().get("tunnels", [])
            refreshed: list[str] = []
            for tunnel in tunnels:
                parts = tunnel.split()
                if len(parts) >= 2:
                    result = run_command(["adb", "reverse", parts[0], parts[1]], timeout=5.0)
                    if result and result.returncode == 0:
                        refreshed.append(tunnel)
            self._send_json({"ok": True, "refreshed": refreshed, "count": len(refreshed)})
            return

        if normalized_path == "/actions/tasks/clear-completed":
            try:
                conn = sqlite3.connect(str(self.settings.db_path))
                cur = conn.execute("DELETE FROM tasks WHERE status = 'Completed'")
                conn.commit()
                deleted = cur.rowcount
                conn.close()
                self._send_json({"ok": True, "deleted": deleted})
            except sqlite3.Error as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        self._send_json(
            {"ok": False, "error": "not found", "path": self.path},
            HTTPStatus.NOT_FOUND,
        )

    def do_PATCH(self) -> None:
        if not self._authorized():
            return
        normalized_path = self.path.rstrip("/") or "/"
        task_id = self._parse_task_id(normalized_path)
        if task_id is None:
            self._send_json(
                {"ok": False, "error": "not found", "path": self.path},
                HTTPStatus.NOT_FOUND,
            )
            return
        try:
            fields = self._read_json_body()
        except json.JSONDecodeError as e:
            self._send_json(
                {"ok": False, "error": f"invalid json: {e}"},
                HTTPStatus.BAD_REQUEST,
            )
            return
        result = task_update(self.settings.db_path, task_id, fields)
        if not result.get("ok"):
            status = (
                HTTPStatus.NOT_FOUND
                if result.get("error") == "task not found"
                else HTTPStatus.BAD_REQUEST
            )
            self._send_json(result, status)
            return
        self._send_json(result)

    def do_DELETE(self) -> None:
        if not self._authorized():
            return
        normalized_path = self.path.rstrip("/") or "/"
        task_id = self._parse_task_id(normalized_path)
        if task_id is None:
            self._send_json(
                {"ok": False, "error": "not found", "path": self.path},
                HTTPStatus.NOT_FOUND,
            )
            return
        result = task_delete(self.settings.db_path, task_id)
        if not result.get("ok"):
            self._send_json(result, HTTPStatus.NOT_FOUND)
            return
        self._send_json(result)

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header(
            "Access-Control-Allow-Methods", "GET, POST, PATCH, DELETE, OPTIONS"
        )
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def _send_html(self, html: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(
        self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK
    ) -> None:
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _handle_ws_telemetry(self) -> None:
        """Upgrade to WebSocket and stream telemetry JSON every N seconds."""
        client_key = self.headers.get("Sec-WebSocket-Key", "")
        upgrade = self.headers.get("Upgrade", "").lower()
        if upgrade != "websocket" or not client_key:
            self._send_json({"ok": False, "error": "WebSocket upgrade required"}, HTTPStatus.BAD_REQUEST)
            return

        accept = _ws_accept_key(client_key)
        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.wfile.flush()
        self.close_connection = False

        sock = self.connection
        sock.settimeout(_WS_TELEMETRY_INTERVAL)

        def _telemetry() -> dict[str, Any]:
            return {
                "type": "telemetry",
                "timestamp": utc_now(),
                "status": status_payload(self.settings),
                "tasks": task_summary(self.settings.db_path),
                "security": security_audit_payload(self.settings.db_path, self.settings.dev_ports),
            }

        try:
            while True:
                msg = json.dumps(_telemetry(), sort_keys=True)
                sock.sendall(_ws_encode_text(msg))
                # Drain any incoming frames (pings/close) without blocking
                try:
                    header = sock.recv(2)
                    if not header:
                        break
                    opcode = header[0] & 0x0F
                    if opcode == 0x8:  # close frame
                        sock.sendall(_ws_encode_close())
                        break
                except OSError:
                    pass  # timeout — no data from client, keep streaming
        except OSError:
            pass  # client disconnected


def make_server(
    host: str, port: int, settings: Settings = Settings()
) -> ThreadingHTTPServer:
    return _ApiServer((host, port), ApiHandler, settings)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Personal API Hub")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", DEFAULT_PORT)),
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args(argv)

    try:
        server = make_server(args.host, args.port, Settings(db_path=args.db))
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        print(
            f"error: {args.host}:{args.port} is already in use; "
            "choose a free port with --port or stop the existing process",
            file=sys.stderr,
        )
        return 1
    host, port = server.server_address
    print(f"personal-api-hub listening on http://{host}:{port}")

    def _shutdown(signum: int, frame: Any) -> None:
        print("\nshutting down")
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
