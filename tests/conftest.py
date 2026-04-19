"""Shared pytest fixtures for the memory module test suite."""

import json
from pathlib import Path

import pytest


@pytest.fixture()
def tmp_raw_dir(tmp_path: Path) -> Path:
    """A temporary raw/ directory with the standard subdirectory layout."""
    raw = tmp_path / "raw"
    for subdir in ("resume", "projects", "jobs", "notes", "certifications"):
        (raw / subdir).mkdir(parents=True)
    return raw


@pytest.fixture()
def tmp_wiki_dir(tmp_path: Path) -> Path:
    """A temporary wiki/ directory with the standard subdirectory layout."""
    wiki = tmp_path / "wiki"
    for subdir in ("domains", "profile", "stories"):
        (wiki / subdir).mkdir(parents=True)
    meta = wiki / "meta"
    meta.mkdir()
    (meta / ".hashes.json").write_text("{}")
    (meta / "generation_log.md").write_text(
        "| Date | Source | Wiki files | Status |\n"
        "|------|--------|------------|--------|\n"
    )
    return wiki


@pytest.fixture()
def tmp_db_path(tmp_path: Path) -> Path:
    """A path inside tmp_path for a fresh SQLite database."""
    return tmp_path / "memory.db"


@pytest.fixture()
def mock_hash_store(tmp_path: Path) -> Path:
    """A temporary .hashes.json file pre-populated with two entries."""
    store = tmp_path / ".hashes.json"
    store.write_text(
        json.dumps(
            {
                "raw/resume/cv.md": {
                    "hash": "abc123",
                    "last_seen": "2026-01-01T00:00:00Z",
                },
                "raw/projects/foo.md": {
                    "hash": "def456",
                    "last_seen": "2026-01-15T12:00:00Z",
                },
            }
        )
    )
    return store
