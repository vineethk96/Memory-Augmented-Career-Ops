"""Tests for memory/lint.py — Unit 5: contradiction detection."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from memory.cli import memory
from memory.lint import Violation, lint_cross, lint_intra


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def wiki_dir(tmp_path: Path) -> Path:
    wiki = tmp_path / "wiki"
    for sub in ("domains", "stories", "profile"):
        (wiki / sub).mkdir(parents=True)
    return wiki


@pytest.fixture()
def raw_dir(tmp_path: Path) -> Path:
    raw = tmp_path / "raw"
    for sub in ("resume", "projects", "notes"):
        (raw / sub).mkdir(parents=True)
    return raw


# ---------------------------------------------------------------------------
# lint_intra — metric conflict
# ---------------------------------------------------------------------------

class TestLintIntraMetricConflict:
    def test_clean_wiki_returns_no_violations(self, wiki_dir: Path):
        (wiki_dir / "domains" / "backend.md").write_text(
            "## Skills\n\nLatency: 40% reduction in p99\n"
        )
        violations = lint_intra(wiki_dir)
        errors = [v for v in violations if v.type == "metric_conflict"]
        assert errors == []

    def test_detects_conflicting_percentages(self, wiki_dir: Path):
        (wiki_dir / "domains" / "backend.md").write_text(
            "## Skills\n\nLatency: 40%\n"
        )
        (wiki_dir / "domains" / "frontend.md").write_text(
            "## Skills\n\nLatency: 50%\n"
        )
        violations = lint_intra(wiki_dir)
        conflicts = [v for v in violations if v.type == "metric_conflict"]
        assert len(conflicts) >= 1
        conflict = conflicts[0]
        assert isinstance(conflict, Violation)
        assert conflict.severity == "error"
        # Both file names appear in source_files
        file_names = {Path(f).name for f in conflict.source_files}
        assert "backend.md" in file_names
        assert "frontend.md" in file_names

    def test_same_value_no_conflict(self, wiki_dir: Path):
        (wiki_dir / "domains" / "backend.md").write_text(
            "## Skills\n\nLatency: 40%\n"
        )
        (wiki_dir / "domains" / "devops.md").write_text(
            "## Skills\n\nLatency: 40%\n"
        )
        violations = lint_intra(wiki_dir)
        conflicts = [v for v in violations if v.type == "metric_conflict"]
        assert conflicts == []

    def test_empty_wiki_dir_returns_no_violations(self, wiki_dir: Path):
        assert lint_intra(wiki_dir) == []

    def test_missing_wiki_dir_returns_no_violations(self, tmp_path: Path):
        assert lint_intra(tmp_path / "nonexistent") == []


# ---------------------------------------------------------------------------
# lint_intra — timeline overlap
# ---------------------------------------------------------------------------

class TestLintIntraTimelineOverlap:
    def test_detects_overlapping_date_ranges(self, wiki_dir: Path):
        (wiki_dir / "stories" / "story_a.md").write_text(
            "Led project from 2020–2022 at Acme Corp.\n"
        )
        (wiki_dir / "stories" / "story_b.md").write_text(
            "Led team from 2021–2023 at BetaCo.\n"
        )
        violations = lint_intra(wiki_dir)
        overlaps = [v for v in violations if v.type == "timeline_overlap"]
        assert len(overlaps) >= 1
        overlap = overlaps[0]
        assert overlap.severity == "warning"
        file_names = {Path(f).name for f in overlap.source_files}
        assert "story_a.md" in file_names
        assert "story_b.md" in file_names

    def test_non_overlapping_ranges_no_violation(self, wiki_dir: Path):
        (wiki_dir / "stories" / "story_a.md").write_text(
            "Led project from 2018–2020.\n"
        )
        (wiki_dir / "stories" / "story_b.md").write_text(
            "Led team from 2021–2023.\n"
        )
        violations = lint_intra(wiki_dir)
        overlaps = [v for v in violations if v.type == "timeline_overlap"]
        assert overlaps == []


# ---------------------------------------------------------------------------
# lint_cross — paraphrase drift
# ---------------------------------------------------------------------------

class TestLintCrossParaphraseDrift:
    def test_detects_vague_language(self, wiki_dir: Path, raw_dir: Path):
        (wiki_dir / "domains" / "backend.md").write_text(
            "## Skills\n\nSignificantly reduced query latency.\n"
        )
        (raw_dir / "projects" / "proj.md").write_text(
            "Reduced query latency by 40%.\n"
        )
        violations = lint_cross(wiki_dir, raw_dir)
        drift = [v for v in violations if v.type == "paraphrase_drift"]
        assert len(drift) >= 1
        assert drift[0].severity == "warning"
        assert "significantly" in drift[0].message.lower()

    def test_no_vague_language_no_drift(self, wiki_dir: Path, raw_dir: Path):
        (wiki_dir / "domains" / "backend.md").write_text(
            "## Skills\n\nLatency: 40% reduction in p99.\n"
        )
        (raw_dir / "projects" / "proj.md").write_text(
            "Latency: 40% reduction in p99.\n"
        )
        violations = lint_cross(wiki_dir, raw_dir)
        drift = [v for v in violations if v.type == "paraphrase_drift"]
        assert drift == []


# ---------------------------------------------------------------------------
# lint_cross — untraceable metric
# ---------------------------------------------------------------------------

class TestLintCrossUntraceable:
    def test_detects_untraceable_metric(self, wiki_dir: Path, raw_dir: Path):
        # Wiki claims a metric not present in any raw/ file
        (wiki_dir / "domains" / "backend.md").write_text(
            "## Skills\n\nThroughput: 99% improvement in response time.\n"
        )
        (raw_dir / "projects" / "proj.md").write_text(
            "Improved throughput significantly.\n"
        )
        violations = lint_cross(wiki_dir, raw_dir)
        untraceable = [v for v in violations if v.type == "untraceable_metric"]
        assert len(untraceable) >= 1
        assert untraceable[0].severity == "error"

    def test_traceable_metric_no_violation(self, wiki_dir: Path, raw_dir: Path):
        (wiki_dir / "domains" / "backend.md").write_text(
            "## Skills\n\nThroughput: 99% improvement.\n"
        )
        # Raw/ has the exact metric string
        (raw_dir / "projects" / "proj.md").write_text(
            "Throughput: 99% improvement in response time.\n"
        )
        violations = lint_cross(wiki_dir, raw_dir)
        untraceable = [v for v in violations if v.type == "untraceable_metric"]
        assert untraceable == []

    def test_missing_raw_dir_returns_no_violations(self, wiki_dir: Path, tmp_path: Path):
        (wiki_dir / "domains" / "backend.md").write_text(
            "## Skills\n\nLatency: 40%\n"
        )
        violations = lint_cross(wiki_dir, tmp_path / "nonexistent")
        assert violations == []


# ---------------------------------------------------------------------------
# CLI: memory lint
# ---------------------------------------------------------------------------

class TestLintCLI:
    def test_lint_exits_zero_on_clean_wiki(self, tmp_path: Path):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path("wiki/domains").mkdir(parents=True)
            Path("wiki/domains/backend.md").write_text("## Skills\n\nNode.js\n")
            result = runner.invoke(memory, ["lint"], catch_exceptions=False)
        assert result.exit_code == 0
        assert "No contradictions found" in result.output

    def test_lint_exits_nonzero_on_conflict(self, tmp_path: Path):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path("wiki/domains").mkdir(parents=True)
            Path("wiki/domains/backend.md").write_text(
                "## Skills\n\nLatency: 40%\n"
            )
            Path("wiki/domains/frontend.md").write_text(
                "## Skills\n\nLatency: 50%\n"
            )
            result = runner.invoke(memory, ["lint"])
        assert result.exit_code != 0

    def test_lint_json_flag_emits_json_array(self, tmp_path: Path):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path("wiki/domains").mkdir(parents=True)
            Path("wiki/domains/backend.md").write_text(
                "## Skills\n\nLatency: 40%\n"
            )
            Path("wiki/domains/frontend.md").write_text(
                "## Skills\n\nLatency: 50%\n"
            )
            result = runner.invoke(memory, ["lint", "--json"])
        parsed = json.loads(result.output)
        assert isinstance(parsed, list)
        assert len(parsed) >= 1
        assert "type" in parsed[0]
        assert "source_files" in parsed[0]

    def test_lint_cross_mode_exits_zero_on_clean(self, tmp_path: Path):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path("wiki/domains").mkdir(parents=True)
            Path("raw/projects").mkdir(parents=True)
            Path("wiki/domains/backend.md").write_text(
                "## Skills\n\nLatency: 40%\n"
            )
            Path("raw/projects/proj.md").write_text(
                "Latency: 40% improvement.\n"
            )
            result = runner.invoke(memory, ["lint", "--mode", "cross"], catch_exceptions=False)
        assert result.exit_code == 0
