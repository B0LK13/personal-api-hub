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

from personal_api_hub.server import (
    DASHBOARD_HTML,
    DEFAULT_DB_PATH,
    Settings,
    audit_failures,
    health_payload,
    task_items,
    make_server,
    ports_payload,
    root_payload,
    status_payload,
    task_summary,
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
            result = subprocess.run([node, "--check", handle.name], capture_output=True, text=True)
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
                    [("Todo", None), ("Todo", "2099-01-01"), ("In Progress", None), ("Completed", None)],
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
                        (1, "Alpha", "Todo", "general", "high", "First note", "2026-01-01", "2026-01-02", 1, "2026-12-31", None, None, "42", None),
                        (2, "Beta", "Completed", "general", "low", "Done note", "2026-01-01", "2026-01-03", 1, None, None, None, None, "2026-01-04"),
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
        self.assertEqual([entry["port"] for entry in payload["ports"]], ["8000", "5173"])
        self.assertTrue(all("listening" in entry for entry in payload["ports"]))

    def test_audit_failures(self) -> None:
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "audit.db"
            con = sqlite3.connect(db)
            with con:
                con.execute("CREATE TABLE audit_log (ts TEXT, command TEXT, exit_code INTEGER)")
                con.executemany(
                    "INSERT INTO audit_log (ts, command, exit_code) VALUES (?, ?, ?)",
                    [("2026-01-01T00:00:00", "ok", 0), ("2026-01-01T00:01:00", "bad   command", 2)],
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
                self.assertIn("Current Tasks", dashboard)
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


if __name__ == "__main__":
    unittest.main()
