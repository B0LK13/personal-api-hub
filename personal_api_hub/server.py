"""Local HTTP API for Pixel workstation state."""

from __future__ import annotations

import argparse
import json
import os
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
DEFAULT_DB_PATH = Path(os.environ.get("VIBE_DB_PATH", HOME / "vibe_coding.db"))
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


def task_items(db_path: Path = DEFAULT_DB_PATH, limit: int = 12) -> dict[str, Any]:
    if not db_path.exists():
        return {"db_path": str(db_path), "available": False, "items": []}

    try:
        rows = db_query(
            db_path,
            """
            SELECT id, name, status, category, priority, notes, created_at, updated_at, phase, due_date, project_id, recurrence, github_issue, completion_time
            FROM tasks
            WHERE status != 'Completed'
            ORDER BY
                CASE status WHEN 'In Progress' THEN 0 WHEN 'Todo' THEN 1 ELSE 2 END,
                CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 WHEN 'low' THEN 2 ELSE 3 END,
                CASE WHEN due_date IS NULL OR due_date = '' THEN 1 ELSE 0 END,
                due_date ASC,
                updated_at DESC,
                id DESC
            LIMIT ?
            """,
            (limit,),
        )
    except sqlite3.Error:
        return {"db_path": str(db_path), "available": False, "items": []}

    today = datetime.now(timezone.utc).date().isoformat()
    items = []
    for row in rows:
        due_date = row["due_date"]
        note = str(row["notes"] or "").strip()
        items.append(
            {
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
                "github_issue": str(row["github_issue"] or ""),
                "recurrence": str(row["recurrence"] or ""),
            }
        )

    return {"db_path": str(db_path), "available": True, "items": items}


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
      color-scheme: light;
      --bg: #f6f7f9;
      --panel: #ffffff;
      --panel-strong: #111827;
      --text: #172033;
      --muted: #647084;
      --line: #d9dee7;
      --ok: #13795b;
      --warn: #a45d00;
      --bad: #b42318;
      --blue: #1d4ed8;
      --violet: #6d28d9;
      --shadow: 0 1px 2px rgba(17, 24, 39, 0.08);
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      min-width: 320px;
      background: var(--bg);
      color: var(--text);
      font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.45;
    }

    .app {
      width: min(1180px, calc(100% - 32px));
      margin: 0 auto;
      padding: 22px 0 32px;
    }

    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 18px;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
      min-width: 0;
    }

    .mark {
      width: 36px;
      height: 36px;
      display: grid;
      place-items: center;
      border-radius: 8px;
      background: var(--panel-strong);
      color: #fff;
      box-shadow: var(--shadow);
      flex: 0 0 auto;
    }

    h1 {
      margin: 0;
      font-size: 1.2rem;
      line-height: 1.2;
      font-weight: 720;
    }

    .subtitle {
      margin: 2px 0 0;
      color: var(--muted);
      font-size: 0.9rem;
    }

    .actions {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
      justify-content: flex-end;
    }

    .timestamp {
      color: var(--muted);
      font-size: 0.86rem;
      white-space: nowrap;
    }

    button {
      appearance: none;
      border: 1px solid var(--line);
      background: var(--panel);
      color: var(--text);
      min-height: 36px;
      min-width: 36px;
      border-radius: 8px;
      display: inline-grid;
      place-items: center;
      cursor: pointer;
      box-shadow: var(--shadow);
    }

    button:hover { border-color: #aeb7c6; }
    button:focus-visible { outline: 3px solid rgba(29, 78, 216, 0.24); outline-offset: 2px; }

    .overview {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 12px;
    }

    .metric, .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      box-shadow: var(--shadow);
    }

    .metric {
      padding: 14px;
      min-height: 112px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 12px;
    }

    .metric-label, .panel-title, .row-label {
      color: var(--muted);
      font-size: 0.78rem;
      font-weight: 680;
      letter-spacing: 0;
      text-transform: uppercase;
    }

    .metric-value {
      font-size: 1.55rem;
      font-weight: 760;
      line-height: 1;
      overflow-wrap: anywhere;
    }

    .metric-detail {
      color: var(--muted);
      font-size: 0.88rem;
      min-height: 1.25rem;
    }

    .grid {
      display: grid;
      grid-template-columns: 1.15fr 0.85fr;
      gap: 12px;
      align-items: start;
    }

    .panel {
      min-width: 0;
      overflow: hidden;
    }

    .panel-head {
      min-height: 50px;
      padding: 14px 14px 10px;
      border-bottom: 1px solid var(--line);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }

    .panel-title { color: var(--text); }

    .panel-body { padding: 10px 14px 14px; }

    .stack { display: grid; gap: 12px; }

    .rows { display: grid; gap: 8px; }

    .row {
      min-height: 40px;
      display: grid;
      grid-template-columns: minmax(86px, 0.45fr) minmax(0, 1fr) auto;
      align-items: center;
      gap: 10px;
      border-bottom: 1px solid #edf0f5;
      padding: 7px 0;
    }

    .row:last-child { border-bottom: 0; }

    .row-value {
      min-width: 0;
      overflow-wrap: anywhere;
      font-weight: 620;
    }

    .badge {
      display: inline-flex;
      align-items: center;
      min-height: 24px;
      border-radius: 999px;
      padding: 3px 9px;
      font-size: 0.78rem;
      font-weight: 720;
      border: 1px solid transparent;
      white-space: nowrap;
    }

    .badge.ok { color: var(--ok); background: #e9f7f1; border-color: #bee8d8; }
    .badge.warn { color: var(--warn); background: #fff4de; border-color: #f6d391; }
    .badge.bad { color: var(--bad); background: #fff0ee; border-color: #ffc9c2; }
    .badge.info { color: var(--blue); background: #eef4ff; border-color: #c9dafc; }
    .badge.idle { color: #515b6b; background: #f0f2f5; border-color: #dce1e8; }

    .ports {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(92px, 1fr));
      gap: 8px;
    }

    .port {
      min-height: 62px;
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 9px;
      display: grid;
      gap: 4px;
      background: #fbfcfe;
    }

    .port strong { font-size: 1rem; }
    .port span { color: var(--muted); font-size: 0.82rem; }
    .port.live { border-color: #acdcca; background: #f1fbf6; }

    .list {
      display: grid;
      gap: 8px;
      margin: 0;
      padding: 0;
      list-style: none;
    }

    .item {
      border: 1px solid #edf0f5;
      border-radius: 8px;
      padding: 9px;
      background: #fbfcfe;
      min-width: 0;
    }

    .task-item {
      display: grid;
      gap: 8px;
    }

    .task-head {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 10px;
    }

    .task-badges {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
      justify-content: flex-end;
    }

    .task-note {
      color: var(--text);
      font-size: 0.9rem;
      overflow-wrap: anywhere;
    }

    .task-foot {
      color: var(--muted);
      font-size: 0.8rem;
    }

    .item-main { font-weight: 650; overflow-wrap: anywhere; }
    .item-meta { color: var(--muted); font-size: 0.84rem; margin-top: 2px; overflow-wrap: anywhere; }

    .empty {
      color: var(--muted);
      border: 1px dashed #cfd6e1;
      border-radius: 8px;
      padding: 12px;
      background: #fbfcfe;
    }

    .bar {
      height: 8px;
      border-radius: 999px;
      overflow: hidden;
      background: #e8ecf3;
      margin-top: 8px;
    }

    .bar > span {
      display: block;
      height: 100%;
      width: 0;
      background: var(--violet);
    }

    .error {
      border-color: #ffc9c2;
      background: #fff8f7;
      color: var(--bad);
    }

    @media (max-width: 880px) {
      .overview { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .grid { grid-template-columns: 1fr; }
    }

    @media (max-width: 560px) {
      .app { width: min(100% - 20px, 1180px); padding-top: 14px; }
      .topbar { align-items: flex-start; flex-direction: column; }
      .actions { width: 100%; justify-content: space-between; }
      .overview { grid-template-columns: 1fr; }
      .row { grid-template-columns: 1fr auto; }
      .row-label { grid-column: 1 / -1; }
      .timestamp { white-space: normal; }
    }
  </style>
</head>
<body>
  <main class="app">
    <header class="topbar">
      <div class="brand">
        <div class="mark" aria-hidden="true">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" role="img">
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

    <section class="overview" aria-label="Overview">
      <article class="metric"><div><div class="metric-label">Health</div><div id="health-value" class="metric-value">--</div></div><div id="health-detail" class="metric-detail">--</div></article>
      <article class="metric"><div><div class="metric-label">Open Tasks</div><div id="tasks-value" class="metric-value">--</div></div><div id="tasks-detail" class="metric-detail">--</div></article>
      <article class="metric"><div><div class="metric-label">Live Ports</div><div id="ports-value" class="metric-value">--</div></div><div id="ports-detail" class="metric-detail">--</div></article>
      <article class="metric"><div><div class="metric-label">Models</div><div id="models-value" class="metric-value">--</div></div><div id="models-detail" class="metric-detail">--</div></article>
    </section>

    <section class="grid">
      <div class="stack">
        <section class="panel">
          <div class="panel-head"><div class="panel-title">System</div><span id="system-badge" class="badge idle">Pending</span></div>
          <div class="panel-body rows" id="system-rows"></div>
        </section>

        <section class="panel">
          <div class="panel-head"><div class="panel-title">Ports</div><span id="ports-badge" class="badge idle">Pending</span></div>
          <div class="panel-body"><div class="ports" id="ports-list"></div></div>
        </section>
      </div>

      <div class="stack">
        <section class="panel">
          <div class="panel-head"><div class="panel-title">Android</div><span id="android-badge" class="badge idle">Pending</span></div>
          <div class="panel-body rows" id="android-rows"></div>
        </section>

        <section class="panel">
          <div class="panel-head"><div class="panel-title">Tasks</div><span id="tasks-badge" class="badge idle">Pending</span></div>
          <div class="panel-body rows" id="tasks-rows"></div>
        </section>

        <section class="panel">
          <div class="panel-head"><div class="panel-title">Current Tasks</div><span id="current-tasks-badge" class="badge idle">Pending</span></div>
          <div class="panel-body">
            <div class="list" id="current-tasks-list"></div>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head"><div class="panel-title">Recent Failures</div><span id="audit-badge" class="badge idle">Pending</span></div>
          <div class="panel-body"><ul class="list" id="failures-list"></ul></div>
        </section>
      </div>
    </section>
  </main>

  <script>
    const paths = ["/health", "/status", "/ports", "/models", "/adb", "/tasks/summary", "/tasks/current", "/audit/failures"];
    const $ = (id) => document.getElementById(id);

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
        const [health, status, ports, models, adb, tasks, currentTasks, audit] = await Promise.all(paths.map(loadJson));
        renderOverview({health, status, ports, models, tasks});
        renderSystem(status);
        renderPorts(ports);
        renderAndroid(adb);
        renderTasks(tasks);
        renderCurrentTasks(currentTasks);
        renderAudit(audit);
        $("updated").textContent = `Updated ${new Date().toLocaleTimeString([], {hour: "2-digit", minute: "2-digit", second: "2-digit"})}`;
      } catch (error) {
        renderError(error);
      }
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

    function renderCurrentTasks(data) {
      const items = data.items || [];
      const available = data.available;
      const liveCount = items.length;
      $("current-tasks-badge").outerHTML = badge(available ? `${liveCount} shown` : "No DB", available ? (liveCount ? "info" : "idle") : "warn").replace("<span", '<span id="current-tasks-badge"');
      $("current-tasks-list").innerHTML = available ? (items.length ? items.map((item) => {
        const statusTone = item.overdue ? "bad" : item.status === "In Progress" ? "info" : "idle";
        const priorityTone = item.priority === "high" ? "bad" : item.priority === "medium" ? "warn" : "idle";
        const due = item.due_date ? (item.overdue ? `Overdue ${item.due_date}` : `Due ${item.due_date}`) : "No due date";
        const note = item.note ? item.note : "No notes";
        const issue = item.github_issue ? `Issue ${item.github_issue}` : "";
        const metaBits = [item.category, `phase ${item.phase}`, due, issue].filter(Boolean);
        return `
          <article class="item task-item">
            <div class="task-head">
              <div class="item-main">${escapeHtml(item.name)}</div>
              <div class="task-badges">
                ${badge(item.status, statusTone)}
                ${badge(item.priority, priorityTone)}
              </div>
            </div>
            <div class="item-meta">${escapeHtml(metaBits.join(" | "))}</div>
            <div class="task-note">${escapeHtml(note)}</div>
            <div class="task-foot">Updated ${escapeHtml(item.updated_at || "unknown")}</div>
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
      $("system-rows").innerHTML = `<div class="empty error">${escapeHtml(error.message)}</div>`;
    }

    $("refresh").addEventListener("click", refresh);
    refresh();
    setInterval(refresh, 30000);
  </script>
</body>
</html>
"""

class ApiHandler(BaseHTTPRequestHandler):
    settings = Settings()

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        normalized_path = self.path.rstrip("/") or "/"
        if normalized_path == "/dashboard":
            self._send_html(DASHBOARD_HTML)
            return

        routes = {
            "/": root_payload,
            "/health": health_payload,
            "/status": lambda: status_payload(self.settings),
            "/tasks/summary": lambda: task_summary(self.settings.db_path),
            "/tasks/current": lambda: task_items(self.settings.db_path),
            "/ports": lambda: ports_payload(self.settings.dev_ports),
            "/adb": android_payload,
            "/models": models_payload,
            "/audit/failures": lambda: audit_failures(self.settings.db_path),
        }
        handler = routes.get(normalized_path)
        if handler is None:
            self._send_json({"ok": False, "error": "not found", "path": self.path}, HTTPStatus.NOT_FOUND)
            return
        self._send_json(handler())

    def _send_html(self, html: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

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
