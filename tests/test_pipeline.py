"""Tests for memory/pipeline.py — Unit 5: L0→L1 generation pipeline."""

import json
from pathlib import Path

import pytest

from memory.pipeline import (
    PipelineError,
    _apply_approved,
    _parse_sections,
    cleanup_tmp_files,
    compute_diffs,
    run_pipeline,
)
from memory.review_gate import DiffObject, ReviewResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _approve_all(diffs):
    return [ReviewResult(diff=d, approved=True) for d in diffs]


def _reject_all(diffs):
    return [ReviewResult(diff=d, approved=False) for d in diffs]


def _fake_generate(text: str, domain: str, existing_wiki: str) -> str:
    """Fake generate_fn that returns valid <wiki_entry> output."""
    return (
        f"<wiki_entry>\n"
        f"## Skills\n\nGenerated skill for {domain}\n\n"
        f"## STAR Stories\n\nTest story\n\n"
        f"## Use When\nFor testing.\n"
        f"</wiki_entry>"
    )


def _bad_generate(text: str, domain: str, existing_wiki: str) -> str:
    """Fake generate_fn that returns malformed output (no wiki_entry tags)."""
    return "This response is missing the required xml tags."


def _wiki_structure(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create raw/, wiki/, and return (raw_dir, wiki_dir, hashes_path)."""
    raw = tmp_path / "raw"
    wiki = tmp_path / "wiki"
    for sub in ("resume", "projects", "jobs", "notes", "certifications"):
        (raw / sub).mkdir(parents=True)
    for sub in ("domains", "profile", "stories"):
        (wiki / sub).mkdir(parents=True)
    meta = wiki / "meta"
    meta.mkdir(parents=True)
    hashes_path = meta / ".hashes.json"
    hashes_path.write_text("{}", encoding="utf-8")
    (meta / "generation_log.md").write_text(
        "| Date | Source | Wiki files | Status |\n"
        "|------|--------|------------|--------|\n"
    )
    return raw, wiki, hashes_path


# ---------------------------------------------------------------------------
# _parse_sections
# ---------------------------------------------------------------------------

class TestParseSections:
    def test_extracts_heading_and_body(self):
        text = "## Skills\n\nNode.js, Python\n\n## STAR Stories\n\nBuilt a thing\n"
        sections = _parse_sections(text)
        headings = [s["heading"] for s in sections]
        assert "Skills" in headings
        assert "STAR Stories" in headings

    def test_body_strip(self):
        text = "## Skills\n\n  Node.js  \n\n"
        sections = _parse_sections(text)
        skills = next(s for s in sections if s["heading"] == "Skills")
        assert skills["body"] == "Node.js"

    def test_headingless_text_returns_single_entry_with_empty_heading(self):
        text = "This is a plain document.\nNo headings here."
        sections = _parse_sections(text)
        assert len(sections) == 1
        assert sections[0]["heading"] == ""
        assert "plain document" in sections[0]["body"]


# ---------------------------------------------------------------------------
# compute_diffs
# ---------------------------------------------------------------------------

class TestComputeDiffs:
    def test_headingless_source_returns_absent_diff(self, tmp_path: Path):
        source = tmp_path / "raw" / "resume.pdf.txt"
        source.parent.mkdir(parents=True)
        source.write_text("No headings — plain text content from a PDF")
        wiki_path = tmp_path / "wiki" / "domains" / "general.md"
        diffs = compute_diffs("No headings — plain text content from a PDF", source, wiki_path)
        assert len(diffs) == 1
        assert diffs[0].type == "absent"
        assert diffs[0].heading == ""

    def test_new_wiki_file_returns_new_diff(self, tmp_path: Path):
        source = tmp_path / "raw" / "proj.md"
        source.parent.mkdir()
        source.write_text("## Skills\n\nNode.js\n")
        wiki_path = tmp_path / "wiki" / "backend.md"  # doesn't exist
        diffs = compute_diffs("## Skills\n\nNode.js\n", source, wiki_path)
        assert len(diffs) == 1
        assert diffs[0].type == "new"

    def test_unchanged_section_returns_same(self, tmp_path: Path):
        content = "## Skills\n\nNode.js\n"
        source = tmp_path / "raw" / "proj.md"
        source.parent.mkdir()
        source.write_text(content)
        wiki_path = tmp_path / "wiki" / "backend.md"
        wiki_path.parent.mkdir(parents=True)
        wiki_path.write_text(content)
        diffs = compute_diffs(content, source, wiki_path)
        assert all(d.type == "same" for d in diffs)

    def test_changed_section_returns_change_diff(self, tmp_path: Path):
        source = tmp_path / "raw" / "proj.md"
        source.parent.mkdir()
        new_content = "## Skills\n\nNode.js, Go, Rust, TypeScript, Python\n"
        old_content = "## Skills\n\nNode.js\n"
        source.write_text(new_content)
        wiki_path = tmp_path / "wiki" / "backend.md"
        wiki_path.parent.mkdir(parents=True)
        wiki_path.write_text(old_content)
        diffs = compute_diffs(new_content, source, wiki_path)
        changes = [d for d in diffs if d.type == "change"]
        assert len(changes) >= 1

    def test_diff_source_and_wiki_file_fields(self, tmp_path: Path):
        source = tmp_path / "raw" / "proj.md"
        source.parent.mkdir()
        source.write_text("Plain text content, no headings")
        wiki_path = tmp_path / "wiki" / "general.md"
        diffs = compute_diffs("Plain text content, no headings", source, wiki_path)
        assert diffs[0].source_file == str(source)
        assert diffs[0].wiki_file == str(wiki_path)


# ---------------------------------------------------------------------------
# cleanup_tmp_files
# ---------------------------------------------------------------------------

class TestCleanupTmpFiles:
    def test_removes_orphaned_tmp_files(self, tmp_path: Path):
        wiki = tmp_path / "wiki"
        (wiki / "domains").mkdir(parents=True)
        tmp_file = wiki / "domains" / "backend.md.tmp"
        tmp_file.write_text("stale content")
        deleted = cleanup_tmp_files(wiki)
        assert tmp_file not in tmp_file.parent.iterdir()
        assert tmp_file in deleted

    def test_no_tmp_files_returns_empty_list(self, tmp_path: Path):
        wiki = tmp_path / "wiki"
        (wiki / "domains").mkdir(parents=True)
        (wiki / "domains" / "backend.md").write_text("regular file")
        deleted = cleanup_tmp_files(wiki)
        assert deleted == []

    def test_missing_wiki_dir_returns_empty_list(self, tmp_path: Path):
        assert cleanup_tmp_files(tmp_path / "nonexistent") == []


# ---------------------------------------------------------------------------
# _apply_approved
# ---------------------------------------------------------------------------

class TestApplyApproved:
    def test_full_file_replacement_for_absent_type(self, tmp_path: Path):
        wiki_path = tmp_path / "wiki" / "general.md"
        wiki_path.parent.mkdir()
        generated = "## Skills\n\nNode.js\n## STAR Stories\n\nBuilt a thing\n"
        diff = DiffObject(
            type="absent", source_file="raw/proj.md", wiki_file=str(wiki_path),
            heading="", before="", after=generated,
        )
        result = _apply_approved(wiki_path, [ReviewResult(diff=diff, approved=True)])
        assert "Node.js" in result
        assert "Built a thing" in result

    def test_new_section_added(self, tmp_path: Path):
        wiki_path = tmp_path / "wiki" / "backend.md"
        wiki_path.parent.mkdir()
        wiki_path.write_text("## Skills\n\nNode.js\n")
        diff = DiffObject(
            type="new", source_file="raw/proj.md", wiki_file=str(wiki_path),
            heading="Use When", before="", after="For backend roles.",
        )
        result = _apply_approved(wiki_path, [ReviewResult(diff=diff, approved=True)])
        assert "Node.js" in result
        assert "For backend roles." in result

    def test_changed_section_updated(self, tmp_path: Path):
        wiki_path = tmp_path / "wiki" / "backend.md"
        wiki_path.parent.mkdir()
        wiki_path.write_text("## Skills\n\nNode.js\n")
        diff = DiffObject(
            type="change", source_file="raw/proj.md", wiki_file=str(wiki_path),
            heading="Skills", before="Node.js", after="Node.js, Go, Rust",
        )
        result = _apply_approved(wiki_path, [ReviewResult(diff=diff, approved=True)])
        assert "Go" in result
        assert "Rust" in result

    def test_rejected_diff_not_applied(self, tmp_path: Path):
        wiki_path = tmp_path / "wiki" / "backend.md"
        wiki_path.parent.mkdir()
        wiki_path.write_text("## Skills\n\nNode.js\n")
        diff = DiffObject(
            type="change", source_file="raw/proj.md", wiki_file=str(wiki_path),
            heading="Skills", before="Node.js", after="Go, Rust",
        )
        result = _apply_approved(wiki_path, [ReviewResult(diff=diff, approved=False)])
        assert "Node.js" in result
        assert "Go" not in result


# ---------------------------------------------------------------------------
# run_pipeline — integration
# ---------------------------------------------------------------------------

class TestRunPipeline:
    def test_new_file_approved_creates_wiki(self, tmp_path: Path):
        raw, wiki, hashes_path = _wiki_structure(tmp_path)
        src = raw / "projects" / "sample.md"
        src.write_text(
            "## Skills\n\nBuilt distributed systems with Node.js and Go\n\n"
            "## STAR Stories\n\nReduced latency by 40%\n"
        )
        committed = run_pipeline(
            file_path=src,
            resolver=_approve_all,
            generate_fn=_fake_generate,
            raw_dir=raw,
            wiki_dir=wiki,
            hashes_path=hashes_path,
        )
        assert committed is True
        wiki_file = wiki / "domains" / "backend.md"
        assert wiki_file.exists()
        assert "Generated skill" in wiki_file.read_text()

    def test_rejected_changes_no_wiki_written(self, tmp_path: Path):
        raw, wiki, hashes_path = _wiki_structure(tmp_path)
        src = raw / "projects" / "sample.md"
        src.write_text("## Skills\n\nNode.js\n")
        committed = run_pipeline(
            file_path=src,
            resolver=_reject_all,
            generate_fn=_fake_generate,
            raw_dir=raw,
            wiki_dir=wiki,
            hashes_path=hashes_path,
        )
        assert committed is False
        wiki_file = wiki / "domains" / "backend.md"
        assert not wiki_file.exists() or not wiki_file.read_text().strip()

    def test_malformed_xml_raises_pipeline_error(self, tmp_path: Path):
        raw, wiki, hashes_path = _wiki_structure(tmp_path)
        src = raw / "projects" / "sample.md"
        src.write_text("## Skills\n\nNode.js\n")
        with pytest.raises(PipelineError, match="missing <wiki_entry>"):
            run_pipeline(
                file_path=src,
                resolver=_approve_all,
                generate_fn=_bad_generate,
                raw_dir=raw,
                wiki_dir=wiki,
                hashes_path=hashes_path,
            )

    def test_malformed_xml_leaves_no_tmp_files(self, tmp_path: Path):
        raw, wiki, hashes_path = _wiki_structure(tmp_path)
        src = raw / "projects" / "sample.md"
        src.write_text("## Skills\n\nNode.js\n")
        with pytest.raises(PipelineError):
            run_pipeline(
                file_path=src,
                resolver=_approve_all,
                generate_fn=_bad_generate,
                raw_dir=raw,
                wiki_dir=wiki,
                hashes_path=hashes_path,
            )
        tmp_files = list(wiki.rglob("*.tmp"))
        assert tmp_files == []

    def test_orphaned_tmp_cleaned_at_startup(self, tmp_path: Path):
        raw, wiki, hashes_path = _wiki_structure(tmp_path)
        # Plant an orphaned .tmp file
        orphan = wiki / "domains" / "backend.md.tmp"
        orphan.write_text("stale from prior crash")
        src = raw / "projects" / "sample.md"
        src.write_text("## Skills\n\nNode.js\n")
        run_pipeline(
            file_path=src,
            resolver=_approve_all,
            generate_fn=_fake_generate,
            raw_dir=raw,
            wiki_dir=wiki,
            hashes_path=hashes_path,
        )
        assert not orphan.exists()

    def test_hashes_updated_after_commit(self, tmp_path: Path):
        raw, wiki, hashes_path = _wiki_structure(tmp_path)
        src = raw / "projects" / "sample.md"
        src.write_text("## Skills\n\nNode.js\n")
        run_pipeline(
            file_path=src,
            resolver=_approve_all,
            generate_fn=_fake_generate,
            raw_dir=raw,
            wiki_dir=wiki,
            hashes_path=hashes_path,
        )
        hashes = json.loads(hashes_path.read_text())
        # At least one wiki file should have a generated_hash entry
        has_wiki_hash = any(
            "generated_hash" in v
            for v in hashes.values()
            if isinstance(v, dict)
        )
        assert has_wiki_hash

    def test_generation_log_appended_after_commit(self, tmp_path: Path):
        raw, wiki, hashes_path = _wiki_structure(tmp_path)
        src = raw / "projects" / "sample.md"
        src.write_text("## Skills\n\nNode.js\n")
        run_pipeline(
            file_path=src,
            resolver=_approve_all,
            generate_fn=_fake_generate,
            raw_dir=raw,
            wiki_dir=wiki,
            hashes_path=hashes_path,
        )
        log = (wiki / "meta" / "generation_log.md").read_text()
        # Initial header + at least one data row
        rows = [line for line in log.splitlines() if line.startswith("|") and "---" not in line]
        assert len(rows) >= 2  # header row + at least one data row

    def test_no_stale_files_returns_false(self, tmp_path: Path):
        raw, wiki, hashes_path = _wiki_structure(tmp_path)
        # No raw/ files at all
        result = run_pipeline(
            resolver=_approve_all,
            generate_fn=_fake_generate,
            raw_dir=raw,
            wiki_dir=wiki,
            hashes_path=hashes_path,
        )
        assert result is False

    def test_headingless_source_creates_wiki_via_absent_path(self, tmp_path: Path):
        raw, wiki, hashes_path = _wiki_structure(tmp_path)
        # A .txt file with no markdown headings (simulates PDF extraction output)
        src = raw / "resume" / "cv.txt"
        src.write_text("John Doe. 5 years of Node.js experience. Reduced latency by 40%.")
        committed = run_pipeline(
            file_path=src,
            resolver=_approve_all,
            generate_fn=_fake_generate,
            raw_dir=raw,
            wiki_dir=wiki,
            hashes_path=hashes_path,
        )
        assert committed is True
