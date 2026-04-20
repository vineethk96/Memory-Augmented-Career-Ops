"""Tests for memory/wiki.py — Unit 4: L1 Wiki Scaffold + Hash Tracking."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from click.testing import CliRunner

from memory.cli import memory
from memory.wiki import (
    STALE_DAYS,
    compute_hash,
    get_domain_freshness,
    get_manually_edited_wiki_files,
    get_old_raw_files,
    get_stale_raw_files,
    load_hashes,
    save_hashes,
    update_raw_hash,
    update_wiki_hash,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _days_ago_iso(days: int) -> str:
    dt = datetime.now(timezone.utc) - timedelta(days=days)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# compute_hash
# ---------------------------------------------------------------------------

class TestComputeHash:
    def test_same_content_same_hash(self, tmp_path: Path):
        f = tmp_path / "file.md"
        f.write_text("hello world")
        assert compute_hash(f) == compute_hash(f)

    def test_different_content_different_hash(self, tmp_path: Path):
        f = tmp_path / "file.md"
        f.write_text("hello")
        h1 = compute_hash(f)
        f.write_text("world")
        h2 = compute_hash(f)
        assert h1 != h2

    def test_hash_is_hex_string(self, tmp_path: Path):
        f = tmp_path / "file.md"
        f.write_text("content")
        h = compute_hash(f)
        assert isinstance(h, str)
        int(h, 16)  # must be valid hex


# ---------------------------------------------------------------------------
# load_hashes / save_hashes
# ---------------------------------------------------------------------------

class TestHashPersistence:
    def test_load_missing_file_returns_empty(self, tmp_path: Path):
        assert load_hashes(tmp_path / "nonexistent.json") == {}

    def test_save_and_reload(self, tmp_path: Path):
        store_path = tmp_path / ".hashes.json"
        data = {"raw/foo.md": {"hash": "abc", "last_seen": "2026-01-01T00:00:00Z"}}
        save_hashes(data, store_path)
        assert load_hashes(store_path) == data

    def test_save_persists_last_seen_unchanged(self, tmp_path: Path):
        store_path = tmp_path / ".hashes.json"
        ts = "2026-03-15T10:00:00Z"
        data = {"raw/cv.md": {"hash": "xyz", "last_seen": ts}}
        save_hashes(data, store_path)
        loaded = load_hashes(store_path)
        assert loaded["raw/cv.md"]["last_seen"] == ts

    def test_save_creates_parent_dirs(self, tmp_path: Path):
        store_path = tmp_path / "nested" / "dir" / ".hashes.json"
        save_hashes({}, store_path)
        assert store_path.exists()


# ---------------------------------------------------------------------------
# update_raw_hash — writes last_seen timestamp
# ---------------------------------------------------------------------------

class TestUpdateRawHash:
    def test_writes_last_seen_iso_timestamp(self, tmp_path: Path):
        raw = tmp_path / "raw"
        raw.mkdir()
        f = raw / "notes" / "note.md"
        f.parent.mkdir()
        f.write_text("some note")
        hashes: dict = {}
        update_raw_hash(f, hashes, base=tmp_path)
        key = "raw/notes/note.md"
        assert key in hashes
        ts = hashes[key]["last_seen"]
        # Must parse as ISO-8601
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        assert dt.tzinfo is not None

    def test_stores_correct_hash(self, tmp_path: Path):
        raw = tmp_path / "raw"
        raw.mkdir()
        f = raw / "foo.md"
        f.write_text("data")
        hashes: dict = {}
        update_raw_hash(f, hashes, base=tmp_path)
        assert hashes["raw/foo.md"]["hash"] == compute_hash(f)


# ---------------------------------------------------------------------------
# get_stale_raw_files
# ---------------------------------------------------------------------------

class TestGetStaleRawFiles:
    def test_returns_all_when_hashes_empty(self, tmp_raw_dir: Path, tmp_wiki_dir: Path):
        (tmp_raw_dir / "resume" / "cv.md").write_text("my cv")
        (tmp_raw_dir / "projects" / "proj.md").write_text("a project")
        hashes_path = tmp_wiki_dir / "meta" / ".hashes.json"
        # hashes.json is empty {}
        stale = get_stale_raw_files(tmp_raw_dir, hashes_path)
        assert len(stale) == 2

    def test_returns_changed_files(self, tmp_raw_dir: Path, tmp_wiki_dir: Path):
        f = tmp_raw_dir / "resume" / "cv.md"
        f.write_text("version 1")
        hashes_path = tmp_wiki_dir / "meta" / ".hashes.json"

        # Seed hash store with the current hash
        h: dict = {}
        update_raw_hash(f, h, base=tmp_raw_dir.parent)
        save_hashes(h, hashes_path)

        # File unchanged — not stale
        assert get_stale_raw_files(tmp_raw_dir, hashes_path) == []

        # Modify file — now stale
        f.write_text("version 2")
        stale = get_stale_raw_files(tmp_raw_dir, hashes_path)
        assert f in stale

    def test_returns_empty_for_missing_raw_dir(self, tmp_path: Path):
        assert get_stale_raw_files(tmp_path / "nonexistent") == []

    def test_new_untracked_file_is_stale(self, tmp_raw_dir: Path, tmp_wiki_dir: Path):
        hashes_path = tmp_wiki_dir / "meta" / ".hashes.json"
        f = tmp_raw_dir / "notes" / "new.md"
        f.write_text("brand new")
        stale = get_stale_raw_files(tmp_raw_dir, hashes_path)
        assert f in stale


# ---------------------------------------------------------------------------
# get_manually_edited_wiki_files
# ---------------------------------------------------------------------------

class TestGetManuallyEditedWikiFiles:
    def test_detects_hash_mismatch(self, tmp_wiki_dir: Path):
        domain_file = tmp_wiki_dir / "domains" / "backend.md"
        domain_file.write_text("## Skills\n\nNode.js, Python\n")
        hashes_path = tmp_wiki_dir / "meta" / ".hashes.json"

        # Store the original generated_hash
        h: dict = {}
        update_wiki_hash(domain_file, h, base=tmp_wiki_dir.parent)
        save_hashes(h, hashes_path)

        # No edit yet — clean
        assert get_manually_edited_wiki_files(tmp_wiki_dir, hashes_path) == []

        # Simulate manual edit
        domain_file.write_text("## Skills\n\nNode.js, Python, Go\n")
        edited = get_manually_edited_wiki_files(tmp_wiki_dir, hashes_path)
        assert domain_file in edited

    def test_file_without_generated_hash_ignored(self, tmp_wiki_dir: Path):
        domain_file = tmp_wiki_dir / "domains" / "general.md"
        domain_file.write_text("# General\n")
        hashes_path = tmp_wiki_dir / "meta" / ".hashes.json"
        # No entry in hash store — should not be flagged
        assert get_manually_edited_wiki_files(tmp_wiki_dir, hashes_path) == []

    def test_returns_empty_for_missing_wiki_dir(self, tmp_path: Path):
        assert get_manually_edited_wiki_files(tmp_path / "nonexistent") == []


# ---------------------------------------------------------------------------
# get_old_raw_files (90-day staleness by last_seen)
# ---------------------------------------------------------------------------

class TestGetOldRawFiles:
    def test_old_file_returned(self, tmp_raw_dir: Path, tmp_wiki_dir: Path):
        f = tmp_raw_dir / "resume" / "cv.md"
        f.write_text("old cv")
        hashes_path = tmp_wiki_dir / "meta" / ".hashes.json"
        h = {
            "raw/resume/cv.md": {
                "hash": compute_hash(f),
                "last_seen": _days_ago_iso(STALE_DAYS + 1),
            }
        }
        save_hashes(h, hashes_path)
        old = get_old_raw_files(tmp_raw_dir, hashes_path)
        assert f in old

    def test_recent_file_not_returned(self, tmp_raw_dir: Path, tmp_wiki_dir: Path):
        f = tmp_raw_dir / "resume" / "cv.md"
        f.write_text("fresh cv")
        hashes_path = tmp_wiki_dir / "meta" / ".hashes.json"
        h = {
            "raw/resume/cv.md": {
                "hash": compute_hash(f),
                "last_seen": _now_iso(),
            }
        }
        save_hashes(h, hashes_path)
        assert get_old_raw_files(tmp_raw_dir, hashes_path) == []


# ---------------------------------------------------------------------------
# get_domain_freshness
# ---------------------------------------------------------------------------

class TestGetDomainFreshness:
    def test_returns_per_domain_dates(self, tmp_raw_dir: Path, tmp_wiki_dir: Path):
        ts = "2026-02-01T00:00:00Z"
        (tmp_raw_dir / "projects" / "proj.md").write_text("a project")
        hashes_path = tmp_wiki_dir / "meta" / ".hashes.json"
        h = {"raw/projects/proj.md": {"hash": "abc", "last_seen": ts}}
        save_hashes(h, hashes_path)
        freshness = get_domain_freshness(tmp_raw_dir, hashes_path)
        assert freshness["projects"] == ts

    def test_unprocessed_domain_is_none(self, tmp_raw_dir: Path, tmp_wiki_dir: Path):
        hashes_path = tmp_wiki_dir / "meta" / ".hashes.json"
        freshness = get_domain_freshness(tmp_raw_dir, hashes_path)
        for ts in freshness.values():
            assert ts is None


# ---------------------------------------------------------------------------
# CLI: memory wiki status (human-readable)
# ---------------------------------------------------------------------------

class TestWikiStatusCLI:
    def test_exits_zero_with_stale_files(self, tmp_raw_dir: Path, tmp_wiki_dir: Path):
        (tmp_raw_dir / "resume" / "cv.md").write_text("my cv")
        runner = CliRunner()
        result = runner.invoke(
            memory,
            ["wiki", "status"],
            catch_exceptions=False,
            env={
                "MEMORY_DB_PATH": str(tmp_wiki_dir.parent / "data" / "memory.db"),
            },
        )
        assert result.exit_code == 0

    def test_output_contains_section_headers(self, tmp_raw_dir: Path, tmp_wiki_dir: Path):
        runner = CliRunner()
        with runner.isolated_filesystem():
            # Create minimal raw/ and wiki/meta/ structure so defaults resolve
            Path("raw/resume").mkdir(parents=True)
            Path("raw/resume/cv.md").write_text("cv content")
            Path("wiki/meta").mkdir(parents=True)
            Path("wiki/meta/.hashes.json").write_text("{}")
            result = runner.invoke(memory, ["wiki", "status"], catch_exceptions=False)
        assert result.exit_code == 0
        assert "Stale raw/ files" in result.output
        assert "Manually edited wiki files" in result.output
        assert "Domain freshness" in result.output


# ---------------------------------------------------------------------------
# CLI: memory wiki status --json
# ---------------------------------------------------------------------------

class TestWikiStatusJsonFlag:
    def test_exits_zero_and_valid_json(self, tmp_path: Path):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path("raw/resume").mkdir(parents=True)
            Path("raw/resume/cv.md").write_text("my cv")
            Path("wiki/meta").mkdir(parents=True)
            Path("wiki/meta/.hashes.json").write_text("{}")
            result = runner.invoke(
                memory, ["wiki", "status", "--json"], catch_exceptions=False
            )
        assert result.exit_code == 0
        parsed = json.loads(result.output)
        assert isinstance(parsed, dict)

    def test_json_has_required_keys(self, tmp_path: Path):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path("raw/notes").mkdir(parents=True)
            Path("raw/notes/note.md").write_text("a note")
            Path("wiki/meta").mkdir(parents=True)
            Path("wiki/meta/.hashes.json").write_text("{}")
            result = runner.invoke(
                memory, ["wiki", "status", "--json"], catch_exceptions=False
            )
        assert result.exit_code == 0
        parsed = json.loads(result.output)
        assert "stale_files" in parsed
        assert "edited_wiki_files" in parsed
        assert "domain_freshness" in parsed

    def test_json_stale_files_is_list(self, tmp_path: Path):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path("raw/projects").mkdir(parents=True)
            Path("raw/projects/proj.md").write_text("a project")
            Path("wiki/meta").mkdir(parents=True)
            Path("wiki/meta/.hashes.json").write_text("{}")
            result = runner.invoke(
                memory, ["wiki", "status", "--json"], catch_exceptions=False
            )
        parsed = json.loads(result.output)
        assert isinstance(parsed["stale_files"], list)
        assert isinstance(parsed["edited_wiki_files"], list)
        assert isinstance(parsed["domain_freshness"], dict)

    def test_json_recent_file_not_in_stale(self, tmp_path: Path):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path("raw/resume").mkdir(parents=True)
            f = Path("raw/resume/cv.md")
            f.write_text("fresh cv")
            Path("wiki/meta").mkdir(parents=True)
            # Pre-populate hashes with current hash and today's timestamp
            from memory.wiki import compute_hash as _ch
            h = {
                "raw/resume/cv.md": {
                    "hash": _ch(f),
                    "last_seen": _now_iso(),
                }
            }
            Path("wiki/meta/.hashes.json").write_text(json.dumps(h))
            result = runner.invoke(
                memory, ["wiki", "status", "--json"], catch_exceptions=False
            )
        parsed = json.loads(result.output)
        assert parsed["stale_files"] == []

    def test_json_old_file_appears_in_domain_freshness(self, tmp_path: Path):
        runner = CliRunner()
        old_ts = _days_ago_iso(STALE_DAYS + 10)
        with runner.isolated_filesystem():
            Path("raw/projects").mkdir(parents=True)
            f = Path("raw/projects/old_proj.md")
            f.write_text("old project")
            Path("wiki/meta").mkdir(parents=True)
            from memory.wiki import compute_hash as _ch
            h = {
                "raw/projects/old_proj.md": {
                    "hash": _ch(f),
                    "last_seen": old_ts,
                }
            }
            Path("wiki/meta/.hashes.json").write_text(json.dumps(h))
            result = runner.invoke(
                memory, ["wiki", "status", "--json"], catch_exceptions=False
            )
        parsed = json.loads(result.output)
        assert parsed["domain_freshness"].get("projects") == old_ts
