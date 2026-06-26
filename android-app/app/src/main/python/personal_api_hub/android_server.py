"""Bootstrap the Personal API Hub HTTP server inside an Android app."""

from __future__ import annotations

import os
import pkgutil
import sqlite3
import threading
from pathlib import Path


def _schema_sql() -> str:
    # Read through the package loader so this works both on a real filesystem
    # and when the package is imported from Chaquopy's bundled ZIP, where
    # __file__ is not a readable path.
    data = pkgutil.get_data("personal_api_hub", "schema.sql")
    if data is None:
        raise FileNotFoundError("personal_api_hub/schema.sql not found")
    return data.decode("utf-8")


def _ensure_database(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        return
    con = sqlite3.connect(db_path)
    try:
        with con:
            con.executescript(_schema_sql())
    finally:
        con.close()


def start(files_dir: str, github_repo: str = "") -> None:
    """Start the server on 127.0.0.1:8001 using *files_dir* for the database."""
    db_path = Path(files_dir) / "vibe_coding.db"

    # Configure the process environment before importing the server module so
    # Path.home() and disk_status() resolve to the app's files directory.
    os.environ["VIBE_DB_PATH"] = str(db_path)
    os.environ.setdefault("HOME", files_dir)
    if github_repo:
        os.environ["GITHUB_REPO"] = github_repo

    # Import after environment setup.
    from personal_api_hub.server import Settings, make_server

    _ensure_database(db_path)

    settings = Settings(db_path=db_path)
    httpd = make_server("127.0.0.1", 8001, settings)

    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
