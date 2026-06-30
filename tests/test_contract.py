from __future__ import annotations

import inspect
import json
import sqlite3
import threading
import urllib.request
from pathlib import Path

import pytest

from personal_api_hub import server as hub


CONTRACT = json.loads(
    Path("/root/contracts/personal-api-hub-v1.json").read_text()
)


@pytest.fixture
def contract_db(tmp_path: Path) -> Path:
    path = tmp_path / "vibe_coding.db"
    import subprocess

    subprocess.run(
        ["/root/bin/task-db", "--db", str(path), "migrate", "--no-backup", "--quiet"],
        check=True,
    )
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO projects(name, description) VALUES ('Hub', 'Contract fixture')"
        )
        connection.execute(
            """
            INSERT INTO tasks(name, status, category, priority, created_at, updated_at)
            VALUES ('Open task', 'Todo', 'test', 'high', datetime('now'), datetime('now'))
            """
        )
        connection.execute(
            "INSERT INTO audit_log(ts, phase, exit_code, command) VALUES (datetime('now'), 'test', 1, 'false')"
        )
    return path


def test_contract_routes_are_dispatched() -> None:
    get_source = inspect.getsource(hub.ApiHandler.do_GET)
    post_source = inspect.getsource(hub.ApiHandler.do_POST)
    for definition in CONTRACT["resources"].values():
        assert definition["path"] in get_source
    for definition in CONTRACT["actions"].values():
        assert definition["path"] in post_source
    assert CONTRACT["websocket"]["path"] in get_source


def test_live_resource_payloads_conform_to_shared_contract(
    contract_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hub, "run_command", lambda *args, **kwargs: None)
    monkeypatch.setattr(hub, "process_running", lambda *args, **kwargs: False)
    server = hub.make_server("127.0.0.1", 0, hub.Settings(db_path=contract_db))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        for definition in CONTRACT["resources"].values():
            with urllib.request.urlopen(
                f"http://{host}:{port}{definition['path']}", timeout=3
            ) as response:
                payload = json.loads(response.read())
            assert set(definition["required"]) <= set(payload)
            selector = definition.get("selector")
            if selector:
                assert isinstance(payload[selector], list)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_safe_action_payload_conforms_to_shared_contract(contract_db: Path) -> None:
    definition = CONTRACT["actions"]["clearCompletedTasks"]
    server = hub.make_server("127.0.0.1", 0, hub.Settings(db_path=contract_db))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    request = urllib.request.Request(
        f"http://{host}:{port}{definition['path']}",
        data=b"{}",
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            payload = json.loads(response.read())
        assert set(definition["required"]) <= set(payload)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
