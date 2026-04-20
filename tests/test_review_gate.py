"""Tests for memory/review_gate.py — Unit 5: review gate."""

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from memory.review_gate import (
    DiffObject,
    ReviewResult,
    load_pending_review,
    run_review,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_diff(
    type_: str = "new",
    source: str = "raw/projects/proj.md",
    wiki: str = "wiki/domains/backend.md",
    heading: str = "Skills",
    before: str = "",
    after: str = "Node.js experience",
) -> DiffObject:
    return DiffObject(
        type=type_,
        source_file=source,
        wiki_file=wiki,
        heading=heading,
        before=before,
        after=after,
    )


def _approve_all(diffs: list[DiffObject]) -> list[ReviewResult]:
    return [ReviewResult(diff=d, approved=True) for d in diffs]


def _reject_all(diffs: list[DiffObject]) -> list[ReviewResult]:
    return [ReviewResult(diff=d, approved=False) for d in diffs]


# ---------------------------------------------------------------------------
# Resolver mode
# ---------------------------------------------------------------------------

class TestResolverMode:
    def test_approve_all_returns_all_approved(self):
        diffs = [_make_diff(), _make_diff(type_="change")]
        results = run_review(diffs, resolver=_approve_all)
        assert all(r.approved for r in results)
        assert len(results) == 2

    def test_reject_all_returns_all_rejected(self):
        diffs = [_make_diff(), _make_diff(type_="change")]
        results = run_review(diffs, resolver=_reject_all)
        assert not any(r.approved for r in results)
        assert len(results) == 2

    def test_results_preserve_diff_objects(self):
        diff = _make_diff(after="Generated content here")
        results = run_review([diff], resolver=_approve_all)
        assert results[0].diff is diff

    def test_resolver_exception_propagates(self):
        def bad_resolver(diffs):
            raise ValueError("resolver failure")

        with pytest.raises(ValueError, match="resolver failure"):
            run_review([_make_diff()], resolver=bad_resolver)

    def test_content_property_returns_after_when_no_edit(self):
        diff = _make_diff(after="## Skills\n\nNode.js")
        result = ReviewResult(diff=diff, approved=True)
        assert result.content == "## Skills\n\nNode.js"

    def test_content_property_returns_edited_when_set(self):
        diff = _make_diff(after="## Skills\n\nNode.js")
        result = ReviewResult(diff=diff, approved=True, edited_content="## Skills\n\nGo")
        assert result.content == "## Skills\n\nGo"


# ---------------------------------------------------------------------------
# Batch mode
# ---------------------------------------------------------------------------

class TestBatchMode:
    def test_batch_mode_exits_code_2(self, tmp_path: Path):
        pending = tmp_path / "pending_review.md"
        diffs = [_make_diff()]

        with patch.dict(os.environ, {"CAREER_OPS_BATCH": "1"}):
            # Must re-import config after patching env
            import importlib

            import memory.config as cfg
            importlib.reload(cfg)

            with pytest.raises(SystemExit) as exc_info:
                run_review(diffs, pending_path=pending)

        assert exc_info.value.code == 2
        # Restore
        importlib.reload(cfg)

    def test_batch_mode_writes_pending_review_file(self, tmp_path: Path):
        pending = tmp_path / "pending_review.md"
        diffs = [_make_diff(after="Generated content")]

        with patch.dict(os.environ, {"CAREER_OPS_BATCH": "1"}):
            import importlib

            import memory.config as cfg
            importlib.reload(cfg)

            with pytest.raises(SystemExit):
                run_review(diffs, pending_path=pending)

        importlib.reload(cfg)
        assert pending.exists()

    def test_batch_mode_pending_review_is_valid_json(self, tmp_path: Path):
        pending = tmp_path / "pending_review.md"
        diffs = [_make_diff(after="## Skills\n\nNode.js")]

        with patch.dict(os.environ, {"CAREER_OPS_BATCH": "1"}):
            import importlib

            import memory.config as cfg
            importlib.reload(cfg)

            with pytest.raises(SystemExit):
                run_review(diffs, pending_path=pending)

        importlib.reload(cfg)
        payload = json.loads(pending.read_text())
        assert "diffs" in payload
        assert "created_at" in payload
        assert isinstance(payload["diffs"], list)

    def test_batch_mode_pending_review_preserves_diff_fields(self, tmp_path: Path):
        pending = tmp_path / "pending_review.md"
        diffs = [
            DiffObject(
                type="new",
                source_file="raw/projects/test.md",
                wiki_file="wiki/domains/backend.md",
                heading="Skills",
                before="",
                after="## Skills\n\nNode.js",
            )
        ]

        with patch.dict(os.environ, {"CAREER_OPS_BATCH": "1"}):
            import importlib

            import memory.config as cfg
            importlib.reload(cfg)

            with pytest.raises(SystemExit):
                run_review(diffs, pending_path=pending)

        importlib.reload(cfg)
        payload = json.loads(pending.read_text())
        d = payload["diffs"][0]
        assert d["type"] == "new"
        assert d["source_file"] == "raw/projects/test.md"
        assert d["after"] == "## Skills\n\nNode.js"

    def test_batch_mode_resolver_not_called(self, tmp_path: Path):
        pending = tmp_path / "pending_review.md"
        called = []

        def counting_resolver(diffs):
            called.append(True)
            return [ReviewResult(diff=d, approved=True) for d in diffs]

        with patch.dict(os.environ, {"CAREER_OPS_BATCH": "1"}):
            import importlib

            import memory.config as cfg
            importlib.reload(cfg)

            with pytest.raises(SystemExit):
                run_review([_make_diff()], resolver=counting_resolver, pending_path=pending)

        importlib.reload(cfg)
        assert called == []


# ---------------------------------------------------------------------------
# load_pending_review
# ---------------------------------------------------------------------------

class TestLoadPendingReview:
    def test_load_returns_empty_for_missing_file(self, tmp_path: Path):
        result = load_pending_review(tmp_path / "nonexistent.md")
        assert result == []

    def test_roundtrip_through_json(self, tmp_path: Path):
        pending = tmp_path / "pending_review.md"
        diffs = [
            DiffObject(
                type="change",
                source_file="raw/resume/cv.md",
                wiki_file="wiki/domains/backend.md",
                heading="Skills",
                before="old content",
                after="new content",
            )
        ]

        with patch.dict(os.environ, {"CAREER_OPS_BATCH": "1"}):
            import importlib

            import memory.config as cfg
            importlib.reload(cfg)

            with pytest.raises(SystemExit):
                run_review(diffs, pending_path=pending)

        importlib.reload(cfg)

        loaded = load_pending_review(pending)
        assert len(loaded) == 1
        d = loaded[0]
        assert d.type == "change"
        assert d.source_file == "raw/resume/cv.md"
        assert d.before == "old content"
        assert d.after == "new content"
