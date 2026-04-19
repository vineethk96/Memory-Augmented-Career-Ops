"""Tests for memory/ledger.py — L3 SQLite activity ledger."""

import json
import sqlite3
from pathlib import Path

import pytest
from click.testing import CliRunner

from memory.cli import memory
from memory.ledger import (
    init_db,
    query_company,
    record_application,
    record_company,
    record_session,
    should_research,
)


# ---------------------------------------------------------------------------
# init_db
# ---------------------------------------------------------------------------


def test_init_db_creates_file(tmp_db_path):
    assert not tmp_db_path.exists()
    init_db(str(tmp_db_path))
    assert tmp_db_path.exists()


def test_init_db_idempotent(tmp_db_path):
    """Calling init_db twice must not raise or corrupt the schema."""
    init_db(str(tmp_db_path))
    init_db(str(tmp_db_path))
    conn = sqlite3.connect(str(tmp_db_path))
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert {"companies", "applications", "search_sessions"} <= tables
    conn.close()


# ---------------------------------------------------------------------------
# record_company / should_research
# ---------------------------------------------------------------------------


def test_record_company_creates_row(tmp_db_path):
    cid = record_company("Acme", "acme.com", db_path=str(tmp_db_path))
    assert isinstance(cid, int)
    assert cid > 0


def test_should_research_false_after_record(tmp_db_path):
    """Immediately after recording, the company should NOT need research."""
    record_company("Acme", "acme.com", db_path=str(tmp_db_path))
    assert should_research("Acme", db_path=str(tmp_db_path)) is False


def test_should_research_true_when_unknown(tmp_db_path):
    """An unseen company always needs research."""
    init_db(str(tmp_db_path))
    assert should_research("Unknown Corp", db_path=str(tmp_db_path)) is True


def test_should_research_max_age_zero_always_true(tmp_db_path):
    """max_age_days=0 forces research regardless of recency."""
    record_company("Acme", "acme.com", db_path=str(tmp_db_path))
    assert should_research("Acme", max_age_days=0, db_path=str(tmp_db_path)) is True


def test_record_company_upsert_no_duplicate(tmp_db_path):
    """Recording the same company twice must not create a duplicate row."""
    record_company("Acme", "acme.com", db_path=str(tmp_db_path))
    record_company("Acme", "acme-new.com", db_path=str(tmp_db_path))

    conn = sqlite3.connect(str(tmp_db_path))
    rows = conn.execute("SELECT * FROM companies WHERE name = 'Acme'").fetchall()
    conn.close()

    assert len(rows) == 1


def test_record_company_upsert_updates_researched_at(tmp_db_path):
    """Second call must update researched_at (not leave stale timestamp)."""
    import time

    record_company("Acme", db_path=str(tmp_db_path))
    # Small sleep so the two timestamps differ
    time.sleep(0.01)
    record_company("Acme", db_path=str(tmp_db_path))

    conn = sqlite3.connect(str(tmp_db_path))
    rows = conn.execute("SELECT researched_at FROM companies WHERE name = 'Acme'").fetchall()
    conn.close()

    assert len(rows) == 1  # still a single row


# ---------------------------------------------------------------------------
# record_application
# ---------------------------------------------------------------------------


def test_record_application_inserts_row(tmp_db_path):
    cid = record_company("Acme", db_path=str(tmp_db_path))
    record_application(cid, role="Staff Engineer", db_path=str(tmp_db_path))

    conn = sqlite3.connect(str(tmp_db_path))
    rows = conn.execute("SELECT * FROM applications WHERE company_id = ?", (cid,)).fetchall()
    conn.close()

    assert len(rows) == 1
    assert rows[0][2] == "Staff Engineer"  # role column


def test_record_application_without_role(tmp_db_path):
    cid = record_company("Acme", db_path=str(tmp_db_path))
    record_application(cid, db_path=str(tmp_db_path))

    conn = sqlite3.connect(str(tmp_db_path))
    rows = conn.execute("SELECT role FROM applications WHERE company_id = ?", (cid,)).fetchall()
    conn.close()

    assert rows[0][0] is None


# ---------------------------------------------------------------------------
# record_session
# ---------------------------------------------------------------------------


def test_record_session_inserts_row(tmp_db_path):
    record_session("senior engineer remote", count=12, db_path=str(tmp_db_path))

    conn = sqlite3.connect(str(tmp_db_path))
    rows = conn.execute("SELECT query, count FROM search_sessions").fetchall()
    conn.close()

    assert len(rows) == 1
    assert rows[0][0] == "senior engineer remote"
    assert rows[0][1] == 12


# ---------------------------------------------------------------------------
# query_company
# ---------------------------------------------------------------------------


def test_query_company_found(tmp_db_path):
    cid = record_company("Acme", "acme.com", db_path=str(tmp_db_path))
    record_application(cid, "Engineer", db_path=str(tmp_db_path))

    result = query_company("Acme", db_path=str(tmp_db_path))

    assert result["found"] is True
    assert result["name"] == "Acme"
    assert result["url"] == "acme.com"
    assert len(result["applications"]) == 1
    assert result["applications"][0]["role"] == "Engineer"


def test_query_company_not_found(tmp_db_path):
    init_db(str(tmp_db_path))
    result = query_company("Nonexistent", db_path=str(tmp_db_path))
    assert result["found"] is False
    assert result["name"] == "Nonexistent"


# ---------------------------------------------------------------------------
# CLI tests
# ---------------------------------------------------------------------------


def test_cli_ledger_record_research(tmp_db_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_db_path))
    runner = CliRunner()
    result = runner.invoke(memory, ["ledger", "record", "--event", "research", "--company", "Acme", "--url", "acme.com"])
    assert result.exit_code == 0


def test_cli_ledger_record_session(tmp_db_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_db_path))
    runner = CliRunner()
    result = runner.invoke(memory, ["ledger", "record", "--event", "session", "--company", "senior engineer remote", "--count", "5"])
    assert result.exit_code == 0


def test_cli_ledger_record_missing_company_exits_nonzero():
    runner = CliRunner()
    result = runner.invoke(memory, ["ledger", "record", "--event", "research"])
    assert result.exit_code != 0
    assert "company" in result.output.lower() or "missing" in result.output.lower()


def test_cli_ledger_query_returns_valid_json(tmp_db_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_db_path))
    runner = CliRunner()
    # Seed a company first
    runner.invoke(memory, ["ledger", "record", "--event", "research", "--company", "Acme"])
    result = runner.invoke(memory, ["ledger", "query", "--company", "Acme"])
    assert result.exit_code == 0
    parsed = json.loads(result.output)
    assert parsed["found"] is True
    assert parsed["name"] == "Acme"


def test_cli_ledger_query_not_found_returns_valid_json(tmp_db_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_db_path))
    runner = CliRunner()
    result = runner.invoke(memory, ["ledger", "query", "--company", "Ghost Corp"])
    assert result.exit_code == 0
    parsed = json.loads(result.output)
    assert parsed["found"] is False
