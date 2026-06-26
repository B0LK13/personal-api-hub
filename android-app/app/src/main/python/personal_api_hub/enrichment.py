"""Automated enrichment for task records."""

from __future__ import annotations

import argparse
import re
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any


GITHUB_ISSUE_RE = re.compile(
    r"(?:https?://github\.com/[^/]+/[^/]+/issues/(\d+))"
    r"|(?:\b([\w.-]+/[\w.-]+)#(\d+)\b)"
    r"|(?:#(\d+)\b)"
)

DUE_DATE_OFFSETS: dict[str, int] = {"high": 3, "medium": 7, "low": 14}
PHASE_MAP: dict[str, int] = {"Todo": 0, "In Progress": 1, "Completed": 5}


def extract_github_issue(text: str | None) -> str | None:
    """Return the first GitHub issue number found in *text*, if any."""
    if not text:
        return None
    matches = list(GITHUB_ISSUE_RE.finditer(text))
    if not matches:
        return None
    for match in matches:
        if match.group(1):
            return match.group(1)
    for match in matches:
        if match.group(3):
            return match.group(3)
    for match in matches:
        if match.group(4):
            return match.group(4)
    return None


def suggest_due_date(priority: str | None, reference: date | None = None) -> str | None:
    """Suggest a due date based on priority relative to *reference*."""
    if not priority:
        return None
    offset = DUE_DATE_OFFSETS.get(str(priority).lower())
    if offset is None:
        return None
    ref = reference or date.today()
    return (ref + timedelta(days=offset)).isoformat()


def infer_phase(status: str | None) -> int | None:
    """Infer a default phase from a task status."""
    if not status:
        return None
    return PHASE_MAP.get(str(status).strip())


def _db_query(
    db_path: Path, query: str, params: tuple[Any, ...] = ()
) -> list[sqlite3.Row]:
    if not db_path.exists():
        return []
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        with con:
            return con.execute(query, params).fetchall()
    finally:
        con.close()


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).date()
    except ValueError:
        return None


def enrichment_preview(db_path: Path) -> dict[str, Any]:
    """Return proposed field changes for all open tasks without applying them."""
    if not db_path.exists():
        return {"db_path": str(db_path), "available": False, "proposals": []}

    rows = _db_query(
        db_path,
        """
        SELECT id, name, status, priority, notes, due_date, phase, github_issue, created_at
        FROM tasks
        WHERE status != 'Completed'
        ORDER BY id
        """,
    )

    proposals: list[dict[str, Any]] = []
    today = date.today()
    for row in rows:
        changes: dict[str, Any] = {}

        if not row["github_issue"]:
            issue = extract_github_issue(row["notes"])
            if issue:
                changes["github_issue"] = issue

        if not row["due_date"]:
            ref = _parse_date(row["created_at"]) or today
            suggested = suggest_due_date(row["priority"], ref)
            if suggested:
                changes["due_date"] = suggested

        if row["phase"] is None or row["phase"] == 0:
            phase = infer_phase(row["status"])
            if phase is not None:
                changes["phase"] = str(phase)

        if changes:
            proposals.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "changes": changes,
                }
            )

    return {"db_path": str(db_path), "available": True, "proposals": proposals}


def enrichment_apply(db_path: Path) -> dict[str, Any]:
    """Apply all proposed enrichments and return how many tasks were updated."""
    if not db_path.exists():
        return {
            "ok": False,
            "error": "database unavailable",
            "updated": 0,
        }

    from personal_api_hub.server import task_update

    preview = enrichment_preview(db_path)
    updated = 0
    for proposal in preview.get("proposals", []):
        result = task_update(db_path, proposal["id"], proposal["changes"])
        if result.get("ok"):
            updated += 1

    return {"ok": True, "updated": updated}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Enrich task records")
    parser.add_argument("--db", type=Path, default=Path.home() / "vibe_coding.db")
    parser.add_argument("--apply", action="store_true", help="Apply proposed changes")
    args = parser.parse_args(argv)

    if args.apply:
        result = enrichment_apply(args.db)
        if result.get("ok"):
            print(f"Updated {result['updated']} tasks")
            return 0
        print("Error:", result.get("error"))
        return 1

    preview = enrichment_preview(args.db)
    if not preview["available"]:
        print("Database unavailable:", preview["db_path"])
        return 1

    proposals = preview["proposals"]
    print(f"{len(proposals)} tasks can be enriched (dry run):")
    for proposal in proposals:
        changes = ", ".join(
            f"{key}={value!r}" for key, value in proposal["changes"].items()
        )
        print(f"  #{proposal['id']} {proposal['name']}: {changes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
