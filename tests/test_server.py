from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Any

from personal_api_hub.enrichment import (
    enrichment_apply,
    enrichment_preview,
    extract_github_issue,
    infer_phase,
    suggest_due_date,
)
from personal_api_hub.server import (
    DASHBOARD_HTML,
    DEFAULT_DB_PATH,
    Settings,
    audit_failures,
    db_query,
    health_payload,
    make_server,
    ports_payload,
    root_payload,
    status_payload,
    task_create,
    task_delete,
    task_get,
    task_items,
    task_summary,
    task_update,
)


class PayloadTests(unittest.TestCase):
    def test_root_payload(self) -> None:
        payload = root_payload()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["service"], "personal-api-hub")
        self.assertIn("/health", payload["endpoints"])

    def test_dashboard_script_syntax(self) -> None:
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not available")
        start = DASHBOARD_HTML.index("<script>") + len("<script>")
        end = DASHBOARD_HTML.index("</script>")
        script = DASHBOARD_HTML[start:end]
        with NamedTemporaryFile("w", suffix=".js", delete=True) as handle:
            handle.write(script)
            handle.flush()
            result = subprocess.run(
                [node, "--check", handle.name], capture_output=True, text=True
            )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_health_payload(self) -> None:
        payload = health_payload()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["service"], "personal-api-hub")
        self.assertIn("time", payload)

    def test_default_db_path_points_to_home_vibe_database(self) -> None:
        self.assertEqual(DEFAULT_DB_PATH, Path.home() / "vibe_coding.db")

    def test_task_summary_missing_db(self) -> None:
        payload = task_summary(Path("/tmp/does-not-exist-personal-api-hub.db"))
        self.assertFalse(payload["available"])
        self.assertEqual(payload["counts"], {})

    def test_task_summary_counts(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "tasks.db"
            con = sqlite3.connect(db)
            with con:
                con.execute("CREATE TABLE tasks (status TEXT, due_date TEXT)")
                con.executemany(
                    "INSERT INTO tasks (status, due_date) VALUES (?, ?)",
                    [
                        ("Todo", None),
                        ("Todo", "2099-01-01"),
                        ("In Progress", None),
                        ("Completed", None),
                    ],
                )
            con.close()

            payload = task_summary(db)
            self.assertTrue(payload["available"])
            self.assertEqual(payload["counts"]["Todo"], 2)
            self.assertEqual(payload["counts"]["In Progress"], 1)
            self.assertEqual(payload["counts"]["Completed"], 1)
            self.assertEqual(payload["open_total"], 3)

    def test_task_items(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "tasks.db"
            con = sqlite3.connect(db)
            with con:
                con.execute(
                    """
                    CREATE TABLE tasks (
                        id INTEGER PRIMARY KEY,
                        name TEXT,
                        status TEXT,
                        category TEXT,
                        priority TEXT,
                        notes TEXT,
                        created_at TEXT,
                        updated_at TEXT,
                        phase INTEGER,
                        due_date TEXT,
                        project_id INTEGER,
                        recurrence TEXT,
                        github_issue TEXT,
                        completion_time TEXT
                    )
                    """
                )
                con.executemany(
                    """
                    INSERT INTO tasks (id, name, status, category, priority, notes, created_at, updated_at, phase, due_date, project_id, recurrence, github_issue, completion_time)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            1,
                            "Alpha",
                            "Todo",
                            "general",
                            "high",
                            "First note",
                            "2026-01-01",
                            "2026-01-02",
                            1,
                            "2026-12-31",
                            None,
                            None,
                            "42",
                            None,
                        ),
                        (
                            2,
                            "Beta",
                            "Completed",
                            "general",
                            "low",
                            "Done note",
                            "2026-01-01",
                            "2026-01-03",
                            1,
                            None,
                            None,
                            None,
                            None,
                            "2026-01-04",
                        ),
                    ],
                )
            con.close()

            payload = task_items(db, limit=5)
            self.assertTrue(payload["available"])
            self.assertEqual(len(payload["items"]), 1)
            item = payload["items"][0]
            self.assertEqual(item["name"], "Alpha")
            self.assertEqual(item["priority"], "high")
            self.assertEqual(item["github_issue"], "42")
            self.assertFalse(item["overdue"])

    def test_task_items_includes_all_detail_fields(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "tasks.db"
            con = sqlite3.connect(db)
            with con:
                con.execute(
                    """
                    CREATE TABLE tasks (
                        id INTEGER PRIMARY KEY,
                        name TEXT,
                        status TEXT,
                        category TEXT,
                        priority TEXT,
                        notes TEXT,
                        created_at TEXT,
                        updated_at TEXT,
                        phase INTEGER,
                        due_date TEXT,
                        project_id INTEGER,
                        recurrence TEXT,
                        github_issue TEXT,
                        completion_time TEXT
                    )
                    """
                )
                con.execute(
                    """
                    INSERT INTO tasks (id, name, status, category, priority, notes, created_at, updated_at, phase, due_date, project_id, recurrence, github_issue, completion_time)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        3,
                        "Gamma",
                        "In Progress",
                        "feature",
                        "medium",
                        "Work in progress",
                        "2026-01-01",
                        "2026-01-04",
                        2,
                        "2026-06-01",
                        None,
                        None,
                        "7",
                        None,
                    ),
                )
            con.close()

            payload = task_items(db, limit=5)
            self.assertTrue(payload["available"])
            self.assertEqual(len(payload["items"]), 1)
            item = payload["items"][0]
            self.assertEqual(item["name"], "Gamma")
            self.assertEqual(item["status"], "In Progress")
            self.assertEqual(item["priority"], "medium")
            self.assertEqual(item["category"], "feature")
            self.assertEqual(item["phase"], 2)
            self.assertEqual(item["due_date"], "2026-06-01")
            self.assertTrue(item["overdue"])
            self.assertEqual(item["updated_at"], "2026-01-04")
            self.assertEqual(item["note"], "Work in progress")
            self.assertEqual(item["github_issue"], "7")

    def test_dashboard_renders_task_details(self) -> None:
        self.assertIn("Open Tasks", DASHBOARD_HTML)
        self.assertIn("task-card", DASHBOARD_HTML)
        self.assertIn("renderOpenTasks", DASHBOARD_HTML)
        self.assertIn("relativeDue", DASHBOARD_HTML)
        self.assertIn("issueLink", DASHBOARD_HTML)
        self.assertIn("renderTags", DASHBOARD_HTML)
        self.assertIn("item.name", DASHBOARD_HTML)
        self.assertIn("item.status", DASHBOARD_HTML)
        self.assertIn("item.priority", DASHBOARD_HTML)
        self.assertIn("item.category", DASHBOARD_HTML)
        self.assertIn("item.due_date", DASHBOARD_HTML)
        self.assertIn("item.phase", DASHBOARD_HTML)
        self.assertIn("item.updated_at", DASHBOARD_HTML)
        self.assertIn("item.note", DASHBOARD_HTML)
        self.assertIn("item.github_issue", DASHBOARD_HTML)
        self.assertIn("item.project_name", DASHBOARD_HTML)
        self.assertIn("item.tags", DASHBOARD_HTML)
        self.assertIn("Enrichment", DASHBOARD_HTML)
        self.assertIn("enrich-preview", DASHBOARD_HTML)
        self.assertIn("enrich-apply", DASHBOARD_HTML)

    def _make_tasks_db(self, tmp: str) -> Path:
        db = Path(tmp) / "tasks.db"
        con = sqlite3.connect(db)
        with con:
            con.execute(
                """
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY,
                    name TEXT,
                    status TEXT,
                    category TEXT,
                    priority TEXT,
                    notes TEXT,
                    created_at TEXT,
                    updated_at TEXT,
                    phase INTEGER,
                    due_date TEXT,
                    project_id INTEGER,
                    recurrence TEXT,
                    github_issue TEXT,
                    completion_time TEXT
                )
                """
            )
            con.execute(
                """
                INSERT INTO tasks (id, name, status, category, priority, notes, created_at, updated_at, phase, due_date, project_id, recurrence, github_issue, completion_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    1,
                    "Alpha",
                    "Todo",
                    "general",
                    "high",
                    "Note",
                    "2026-01-01",
                    "2026-01-02",
                    0,
                    None,
                    None,
                    None,
                    None,
                    None,
                ),
            )
        con.close()
        return db

    def test_task_get(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            payload = task_get(db, 1)
            self.assertTrue(payload["available"])
            self.assertIsNotNone(payload["item"])
            self.assertEqual(payload["item"]["name"], "Alpha")

    def test_task_get_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            payload = task_get(db, 999)
            self.assertTrue(payload["available"])
            self.assertIsNone(payload["item"])

    def test_task_get_includes_full_fields(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            payload = task_get(db, 1)
            self.assertTrue(payload["available"])
            item = payload["item"]
            self.assertIsNotNone(item)
            self.assertIn("notes_full", item)
            self.assertIn("project_id", item)
            self.assertIn("project_name", item)
            self.assertIn("tags", item)

    def test_task_create(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            result = task_create(
                db,
                {
                    "name": "Beta",
                    "status": "In Progress",
                    "priority": "medium",
                    "category": "feature",
                    "phase": 1,
                    "due_date": "2026-12-31",
                    "github_issue": "7",
                    "notes": "A new task",
                },
            )
            self.assertTrue(result["ok"])
            self.assertEqual(result["item"]["name"], "Beta")
            self.assertEqual(result["item"]["status"], "In Progress")
            self.assertEqual(result["item"]["github_issue"], "7")

    def test_task_create_sets_timestamps(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            result = task_create(db, {"name": "Timestamped"})
            self.assertTrue(result["ok"])
            self.assertIsNotNone(result["item"]["updated_at"])
            rows = db_query(db, "SELECT created_at, updated_at FROM tasks WHERE id = ?", (result["item"]["id"],))
            self.assertEqual(len(rows), 1)
            self.assertIsNotNone(rows[0]["created_at"])
            self.assertIsNotNone(rows[0]["updated_at"])

    def test_task_create_validation(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            result = task_create(db, {"name": "", "status": "BadStatus"})
            self.assertFalse(result["ok"])
            self.assertIn("name cannot be empty", result["error"])
            self.assertIn("invalid status", result["error"])

    def test_task_create_rejects_float_phase(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            result = task_create(db, {"name": "Bad phase", "phase": "1.5"})
            self.assertFalse(result["ok"])
            self.assertIn("phase must be an integer", result["error"])

    def test_task_create_rejects_non_date_due_date(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            result = task_create(db, {"name": "Bad due date", "due_date": "2026-01-01T12:00:00"})
            self.assertFalse(result["ok"])
            self.assertIn("due_date must be YYYY-MM-DD", result["error"])

    def test_task_create_rejects_invalid_due_date(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            result = task_create(db, {"name": "Bad due date", "due_date": "2026-02-30"})
            self.assertFalse(result["ok"])
            self.assertIn("due_date must be a valid date", result["error"])

    def test_task_create_rejects_float_project_id(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            result = task_create(db, {"name": "Bad project", "project_id": "1.5"})
            self.assertFalse(result["ok"])
            self.assertIn("project_id must be an integer", result["error"])

    def test_task_update(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            result = task_update(
                db, 1, {"due_date": "2026-06-15", "phase": 2, "github_issue": "99"}
            )
            self.assertTrue(result["ok"])
            self.assertEqual(result["item"]["due_date"], "2026-06-15")
            self.assertEqual(result["item"]["phase"], 2)
            self.assertEqual(result["item"]["github_issue"], "99")

    def test_task_update_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            result = task_update(db, 999, {"phase": 1})
            self.assertFalse(result["ok"])
            self.assertEqual(result["error"], "task not found")

    def test_task_update_clears_nullable_fields(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            task_update(
                db, 1, {"due_date": "2026-06-15", "github_issue": "99", "notes": "x"}
            )
            result = task_update(
                db, 1, {"due_date": None, "github_issue": None, "notes": None}
            )
            self.assertTrue(result["ok"])
            self.assertIsNone(result["item"]["due_date"])
            self.assertEqual(result["item"]["github_issue"], "")
            self.assertEqual(result["item"]["note"], "")

    def test_task_delete(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            result = task_delete(db, 1)
            self.assertTrue(result["ok"])
            self.assertIsNone(task_get(db, 1)["item"])

    def test_task_delete_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            db = self._make_tasks_db(tmp)
            result = task_delete(db, 999)
            self.assertFalse(result["ok"])
            self.assertEqual(result["error"], "task not found")

    def test_extract_github_issue(self) -> None:
        self.assertEqual(extract_github_issue("See #42 for context"), "42")
        self.assertEqual(
            extract_github_issue("Fixed in https://github.com/owner/repo/issues/7"), "7"
        )
        self.assertEqual(extract_github_issue("owner/repo#99 is related"), "99")
        self.assertIsNone(extract_github_issue("No issue here"))

    def test_suggest_due_date(self) -> None:
        from datetime import date

        ref = date(2026, 1, 1)
        self.assertEqual(suggest_due_date("high", ref), "2026-01-04")
        self.assertEqual(suggest_due_date("medium", ref), "2026-01-08")
        self.assertEqual(suggest_due_date("low", ref), "2026-01-15")
        self.assertIsNone(suggest_due_date("unknown", ref))

    def test_infer_phase(self) -> None:
        self.assertEqual(infer_phase("Todo"), 0)
        self.assertEqual(infer_phase("In Progress"), 1)
        self.assertEqual(infer_phase("Completed"), 5)
        self.assertIsNone(infer_phase("Backlog"))

    def test_enrichment_preview(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "tasks.db"
            con = sqlite3.connect(db)
            with con:
                con.execute(
                    """
                    CREATE TABLE tasks (
                        id INTEGER PRIMARY KEY,
                        name TEXT,
                        status TEXT,
                        priority TEXT,
                        notes TEXT,
                        due_date TEXT,
                        phase INTEGER,
                        github_issue TEXT,
                        created_at TEXT
                    )
                    """
                )
                con.executemany(
                    """
                    INSERT INTO tasks (id, name, status, priority, notes, due_date, phase, github_issue, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            1,
                            "Alpha",
                            "Todo",
                            "high",
                            "See #42",
                            None,
                            0,
                            None,
                            "2026-01-01",
                        ),
                        (
                            2,
                            "Beta",
                            "In Progress",
                            "medium",
                            "Work",
                            None,
                            0,
                            None,
                            "2026-01-01",
                        ),
                        (
                            3,
                            "Gamma",
                            "Completed",
                            "low",
                            "Done",
                            None,
                            0,
                            None,
                            "2026-01-01",
                        ),
                    ],
                )
            con.close()

            preview = enrichment_preview(db)
            self.assertTrue(preview["available"])
            proposals = {p["id"]: p["changes"] for p in preview["proposals"]}
            self.assertEqual(proposals[1]["github_issue"], "42")
            self.assertEqual(proposals[1]["phase"], "0")
            self.assertEqual(proposals[2]["phase"], "1")
            self.assertNotIn(3, proposals)

    def test_enrichment_apply(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "tasks.db"
            con = sqlite3.connect(db)
            with con:
                con.execute(
                    """
                    CREATE TABLE tasks (
                        id INTEGER PRIMARY KEY,
                        name TEXT,
                        status TEXT,
                        priority TEXT,
                        notes TEXT,
                        due_date TEXT,
                        phase INTEGER,
                        github_issue TEXT,
                        created_at TEXT,
                        category TEXT,
                        updated_at TEXT,
                        project_id INTEGER,
                        recurrence TEXT,
                        completion_time TEXT
                    )
                    """
                )
                con.execute(
                    """
                    INSERT INTO tasks (id, name, status, priority, notes, due_date, phase, github_issue, created_at, category, updated_at, project_id, recurrence, completion_time)
                    VALUES (1, 'Alpha', 'Todo', 'high', 'See #42', NULL, 0, NULL, '2026-01-01', 'general', '2026-01-01', NULL, NULL, NULL)
                    """
                )
            con.close()

            result = enrichment_apply(db)
            self.assertTrue(result["ok"])
            self.assertEqual(result["updated"], 1)
            item = task_get(db, 1)["item"]
            self.assertEqual(item["github_issue"], "42")
            self.assertEqual(item["phase"], 0)

    def test_status_payload_shape(self) -> None:
        payload = status_payload(Settings(db_path=Path("/tmp/no-db-for-status.db")))
        self.assertTrue(payload["ok"])
        self.assertIn("device", payload)
        self.assertIn("runtime", payload)
        self.assertIn("android", payload)
        self.assertIn("tasks", payload)

    def test_ports_payload_shape(self) -> None:
        payload = ports_payload(("8000", "5173"))
        self.assertIn("available", payload)
        self.assertEqual(
            [entry["port"] for entry in payload["ports"]], ["8000", "5173"]
        )
        self.assertTrue(all("listening" in entry for entry in payload["ports"]))

    def test_audit_failures(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "audit.db"
            con = sqlite3.connect(db)
            with con:
                con.execute(
                    "CREATE TABLE audit_log (ts TEXT, command TEXT, exit_code INTEGER)"
                )
                con.executemany(
                    "INSERT INTO audit_log (ts, command, exit_code) VALUES (?, ?, ?)",
                    [
                        ("2026-01-01T00:00:00", "ok", 0),
                        ("2026-01-01T00:01:00", "bad   command", 2),
                    ],
                )
            con.close()

            payload = audit_failures(db)
            self.assertTrue(payload["available"])
            self.assertEqual(len(payload["failures"]), 1)
            self.assertEqual(payload["failures"][0]["command"], "bad command")


class RouteTests(unittest.TestCase):
    def test_routes(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "tasks.db"
            con = sqlite3.connect(db)
            with con:
                con.execute(
                    """
                    CREATE TABLE tasks (
                        id INTEGER PRIMARY KEY,
                        name TEXT,
                        status TEXT,
                        category TEXT,
                        priority TEXT,
                        notes TEXT,
                        created_at TEXT,
                        updated_at TEXT,
                        phase INTEGER,
                        due_date TEXT,
                        project_id INTEGER,
                        recurrence TEXT,
                        github_issue TEXT,
                        completion_time TEXT
                    )
                    """
                )
                con.execute(
                    """
                    INSERT INTO tasks (id, name, status, category, priority, notes, created_at, updated_at, phase, due_date, project_id, recurrence, github_issue, completion_time)
                    VALUES (1, 'Task Alpha', 'Todo', 'general', 'high', 'Open note', '2026-01-01', '2026-01-02', 0, NULL, NULL, NULL, '99', NULL)
                    """
                )
            con.close()

            server = make_server("127.0.0.1", 0, Settings(db_path=db))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            host, port = server.server_address
            base = f"http://{host}:{port}"
            try:
                root = self._get_json(f"{base}/")
                self.assertTrue(root["ok"])
                self.assertIn("/status", root["endpoints"])
                self.assertIn("/dashboard", root["endpoints"])
                self.assertIn("/tasks/current", root["endpoints"])

                with urllib.request.urlopen(f"{base}/dashboard", timeout=2) as response:
                    dashboard = response.read().decode("utf-8")
                self.assertEqual(response.headers.get_content_type(), "text/html")
                self.assertIn("Personal API Hub", dashboard)
                self.assertIn("/tasks/summary", dashboard)
                self.assertIn("Open Tasks", dashboard)
                self.assertIn("task-card", dashboard)
                self.assertIn("renderOpenTasks", dashboard)
                self.assertIn("No DB", dashboard)
                self.assertIn("No scan", dashboard)
                self.assertIn("No Ollama", dashboard)

                health = self._get_json(f"{base}/health")
                self.assertTrue(health["ok"])

                summary = self._get_json(f"{base}/tasks/summary")
                self.assertEqual(summary["counts"]["Todo"], 1)

                current = self._get_json(f"{base}/tasks/current")
                self.assertTrue(current["available"])
                self.assertEqual(len(current["items"]), 1)

                for route in ("/ports", "/adb", "/models", "/audit/failures"):
                    payload = self._get_json(f"{base}{route}")
                    self.assertIsInstance(payload, dict)

                with self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(f"{base}/missing", timeout=2)
                self.assertEqual(error.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def _get_json(self, url: str) -> dict:
        with urllib.request.urlopen(url, timeout=2) as response:
            return json.loads(response.read().decode("utf-8"))

    def _request_json(
        self, url: str, method: str = "GET", data: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        body = json.dumps(data).encode("utf-8") if data is not None else None
        request = urllib.request.Request(
            url,
            data=body,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=2) as response:
            return json.loads(response.read().decode("utf-8"))

    def test_task_mutation_routes(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "tasks.db"
            con = sqlite3.connect(db)
            with con:
                con.execute(
                    """
                    CREATE TABLE tasks (
                        id INTEGER PRIMARY KEY,
                        name TEXT,
                        status TEXT,
                        category TEXT,
                        priority TEXT,
                        notes TEXT,
                        created_at TEXT,
                        updated_at TEXT,
                        phase INTEGER,
                        due_date TEXT,
                        project_id INTEGER,
                        recurrence TEXT,
                        github_issue TEXT,
                        completion_time TEXT
                    )
                    """
                )
                con.execute(
                    """
                    INSERT INTO tasks (id, name, status, category, priority, notes, created_at, updated_at, phase, due_date, project_id, recurrence, github_issue, completion_time)
                    VALUES (1, 'Task Alpha', 'Todo', 'general', 'high', 'Open note', '2026-01-01', '2026-01-02', 0, NULL, NULL, NULL, '99', NULL)
                    """
                )
            con.close()

            server = make_server("127.0.0.1", 0, Settings(db_path=db))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            host, port = server.server_address
            base = f"http://{host}:{port}"
            try:
                created = self._request_json(
                    f"{base}/tasks",
                    "POST",
                    {"name": "New Task", "status": "Todo", "priority": "low"},
                )
                self.assertTrue(created["ok"])
                new_id = created["item"]["id"]

                fetched = self._get_json(f"{base}/tasks/{new_id}")
                self.assertTrue(fetched["ok"])
                self.assertEqual(fetched["item"]["name"], "New Task")

                updated = self._request_json(
                    f"{base}/tasks/{new_id}",
                    "PATCH",
                    {"due_date": "2026-12-31", "phase": 3, "github_issue": "42"},
                )
                self.assertTrue(updated["ok"])
                self.assertEqual(updated["item"]["phase"], 3)
                self.assertEqual(updated["item"]["github_issue"], "42")

                deleted = self._request_json(f"{base}/tasks/{new_id}", "DELETE")
                self.assertTrue(deleted["ok"])

                with self.assertRaises(urllib.error.HTTPError) as error:
                    self._get_json(f"{base}/tasks/{new_id}")
                self.assertEqual(error.exception.code, 404)

                with self.assertRaises(urllib.error.HTTPError) as error:
                    self._request_json(
                        f"{base}/tasks/{new_id}",
                        "PATCH",
                        {"phase": 1},
                    )
                self.assertEqual(error.exception.code, 404)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_cors_headers(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "tasks.db"
            con = sqlite3.connect(db)
            with con:
                con.execute(
                    """
                    CREATE TABLE tasks (
                        id INTEGER PRIMARY KEY,
                        name TEXT,
                        status TEXT,
                        category TEXT,
                        priority TEXT,
                        notes TEXT,
                        created_at TEXT,
                        updated_at TEXT,
                        phase INTEGER,
                        due_date TEXT,
                        project_id INTEGER,
                        recurrence TEXT,
                        github_issue TEXT,
                        completion_time TEXT
                    )
                    """
                )
            con.close()

            server = make_server("127.0.0.1", 0, Settings(db_path=db))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            host, port = server.server_address
            base = f"http://{host}:{port}"
            try:
                request = urllib.request.Request(
                    f"{base}/health",
                    method="OPTIONS",
                    headers={"Origin": "http://example.com"},
                )
                with urllib.request.urlopen(request, timeout=2) as response:
                    self.assertEqual(response.status, 204)
                    self.assertEqual(
                        response.headers.get("Access-Control-Allow-Origin"), "*"
                    )

                with urllib.request.urlopen(f"{base}/health", timeout=2) as response:
                    self.assertEqual(
                        response.headers.get("Access-Control-Allow-Origin"), "*"
                    )
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


class RobustnessTests(unittest.TestCase):
    def test_db_query_degrades_when_table_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "empty.db"
            sqlite3.connect(db).close()
            # Existing file, no tables: summary/status must not raise.
            summary = task_summary(db)
            self.assertTrue(summary["available"])
            self.assertEqual(summary["counts"], {})
            self.assertEqual(status_payload(Settings(db_path=db))["ok"], True)


class AuthTests(unittest.TestCase):
    def _start(self, api_key: str) -> tuple[Any, threading.Thread, str]:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "tasks.db"
        sqlite3.connect(db).close()
        server = make_server("127.0.0.1", 0, Settings(db_path=db, api_key=api_key))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def _stop() -> None:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

        self.addCleanup(_stop)
        host, port = server.server_address
        return server, thread, f"http://{host}:{port}"

    def _status(self, url: str, key: str | None) -> int:
        headers = {"X-API-Key": key} if key is not None else {}
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=2) as response:
                return response.status
        except urllib.error.HTTPError as error:
            return error.code

    def test_no_key_allows_all_requests(self) -> None:
        _, _, base = self._start(api_key="")
        self.assertEqual(self._status(f"{base}/status", None), 200)

    def test_missing_key_is_rejected(self) -> None:
        _, _, base = self._start(api_key="secret")
        self.assertEqual(self._status(f"{base}/status", None), 401)

    def test_wrong_key_is_rejected(self) -> None:
        _, _, base = self._start(api_key="secret")
        self.assertEqual(self._status(f"{base}/status", "nope"), 401)

    def test_correct_key_is_accepted(self) -> None:
        _, _, base = self._start(api_key="secret")
        self.assertEqual(self._status(f"{base}/status", "secret"), 200)

    def test_health_is_public_without_key(self) -> None:
        _, _, base = self._start(api_key="secret")
        self.assertEqual(self._status(f"{base}/health", None), 200)

    def test_api_key_defaults_from_environment(self) -> None:
        import os
        from unittest import mock

        with mock.patch.dict(os.environ, {"API_KEY": "from-env"}):
            self.assertEqual(Settings().api_key, "from-env")


if __name__ == "__main__":
    unittest.main()
