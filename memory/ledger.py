"""L3 SQLite activity ledger — companies, applications, search sessions."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from memory import config

_SCHEMA = """
    CREATE TABLE IF NOT EXISTS companies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        url TEXT,
        researched_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company_id INTEGER NOT NULL REFERENCES companies(id),
        role TEXT,
        applied_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS search_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        query TEXT NOT NULL,
        count INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    );
"""


def _connect(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Open (or create) the DB file and ensure the schema exists."""
    path = Path(db_path or config.MEMORY_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    # executescript commits before running — safe at connection time, idempotent
    conn.executescript(_SCHEMA)
    return conn


def init_db(db_path: Optional[str] = None) -> None:
    """Create the DB file and schema tables if they do not already exist."""
    _connect(db_path).close()


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_company(
    name: str, url: Optional[str] = None, db_path: Optional[str] = None
) -> int:
    """Upsert a company research event. Returns the company id."""
    now = _utcnow()
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO companies (name, url, researched_at)
            VALUES (?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                url = COALESCE(excluded.url, companies.url),
                researched_at = excluded.researched_at
            """,
            (name, url, now),
        )
        row = conn.execute(
            "SELECT id FROM companies WHERE name = ?", (name,)
        ).fetchone()
        return row["id"]


def record_application(
    company_id: int,
    role: Optional[str] = None,
    db_path: Optional[str] = None,
) -> None:
    """Record an application event for a known company id."""
    now = _utcnow()
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO applications (company_id, role, applied_at) VALUES (?, ?, ?)",
            (company_id, role, now),
        )


def record_session(
    query: str, count: int = 0, db_path: Optional[str] = None
) -> None:
    """Record a search session (query string + result count)."""
    now = _utcnow()
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO search_sessions (query, count, created_at) VALUES (?, ?, ?)",
            (query, count, now),
        )


def should_research(
    name: str, max_age_days: int = 30, db_path: Optional[str] = None
) -> bool:
    """Return True if the company is unknown or its research record is stale."""
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT researched_at FROM companies WHERE name = ?", (name,)
        ).fetchone()
    if row is None:
        return True
    if max_age_days == 0:
        return True
    last = datetime.fromisoformat(row["researched_at"])
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - last).days
    return age >= max_age_days


def query_company(name: str, db_path: Optional[str] = None) -> dict:
    """Return a JSON-serialisable dict of company state."""
    with _connect(db_path) as conn:
        company_row = conn.execute(
            "SELECT * FROM companies WHERE name = ?", (name,)
        ).fetchone()
        if company_row is None:
            return {"found": False, "name": name}
        company = dict(company_row)
        apps = conn.execute(
            "SELECT role, applied_at FROM applications WHERE company_id = ?",
            (company["id"],),
        ).fetchall()
    company["applications"] = [dict(a) for a in apps]
    company["should_research"] = should_research(name, db_path=db_path)
    company["found"] = True
    return company
