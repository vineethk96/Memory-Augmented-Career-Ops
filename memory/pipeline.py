"""L0→L1 wiki generation pipeline.

Six-step orchestrator:
  Step 0: Cleanup orphaned .tmp files from prior crashed runs
  Step 1: Ingest — extract text + identify domain
  Step 2: Diff — structural section comparison (headingless fallback: single "absent" block)
  Step 3: Generate — Claude API call wrapped in <wiki_entry> tags
  Step 4: Lint — metric conflicts, timeline overlaps, paraphrase drift
  Step 5: Review gate — interactive or test-mode via resolver
  Step 6: Commit — staged atomic write (.tmp → rename → update hashes)
"""

from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from memory.review_gate import DiffObject, ReviewResult

_WIKI_ENTRY_RE = re.compile(r"<wiki_entry>(.*?)</wiki_entry>", re.DOTALL)

WIKI_DIR = Path("wiki")
RAW_DIR = Path("raw")
HASHES_PATH = Path("wiki/meta/.hashes.json")


class PipelineError(Exception):
    """Raised when the pipeline encounters a non-recoverable error."""


# ---------------------------------------------------------------------------
# Step 0: Cleanup
# ---------------------------------------------------------------------------


def cleanup_tmp_files(wiki_dir: Path = None) -> list[Path]:
    """Delete orphaned .tmp files from a previous crashed run. Returns deleted paths."""
    wiki = wiki_dir or WIKI_DIR
    deleted: list[Path] = []
    if not wiki.exists():
        return deleted
    for tmp in sorted(wiki.rglob("*.tmp")):
        if tmp.is_file():
            tmp.unlink()
            deleted.append(tmp)
            print(f"pipeline: removed orphaned temp file {tmp}", file=sys.stderr)
    return deleted


# ---------------------------------------------------------------------------
# Step 2: Diff helpers
# ---------------------------------------------------------------------------


def _parse_sections(text: str) -> list[dict[str, str]]:
    """Parse markdown text into [{heading, body}] blocks.

    Top-level (## ) headings delimit sections.  Content before the first
    heading is returned with heading="".
    """
    sections: list[dict[str, str]] = []
    current_heading = ""
    current_lines: list[str] = []

    for line in text.splitlines():
        if line.startswith("## "):
            sections.append({"heading": current_heading, "body": "\n".join(current_lines).strip()})
            current_heading = line[3:].strip()
            current_lines = []
        else:
            current_lines.append(line)

    sections.append({"heading": current_heading, "body": "\n".join(current_lines).strip()})
    return [s for s in sections if s["heading"] or s["body"]]


def _render_sections(sections: list[dict[str, str]]) -> str:
    """Reconstruct a markdown file from [{heading, body}] blocks."""
    lines: list[str] = []
    for s in sections:
        if s["heading"]:
            lines.append(f"## {s['heading']}")
        if s["body"]:
            lines.append(s["body"])
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def compute_diffs(
    source_text: str,
    source_file: Path,
    wiki_path: Path,
) -> list[DiffObject]:
    """Step 2: Produce DiffObjects by comparing source text against wiki file.

    Headingless fallback: when extracted text has no ## headings (e.g. PDFs,
    DOCX, plain JSON), the entire content is treated as a single "absent" block
    and routed to the generate step without attempting section-level diffing.
    """
    source_file_str = str(source_file)
    wiki_file_str = str(wiki_path)

    source_sections = _parse_sections(source_text)
    has_headings = any(s["heading"] for s in source_sections)

    if not has_headings:
        # Headingless source → single "absent" block; entire content goes to generate
        return [
            DiffObject(
                type="absent",
                source_file=source_file_str,
                wiki_file=wiki_file_str,
                heading="",
                before="",
                after=source_text,
            )
        ]

    if not wiki_path.exists() or not wiki_path.read_text(encoding="utf-8").strip():
        # Wiki file is new or empty → single "new" block
        return [
            DiffObject(
                type="new",
                source_file=source_file_str,
                wiki_file=wiki_file_str,
                heading="",
                before="",
                after=source_text,
            )
        ]

    # Both exist with headings — section-level comparison
    existing = wiki_path.read_text(encoding="utf-8")
    wiki_sections = _parse_sections(existing)
    wiki_by_heading = {s["heading"]: s["body"] for s in wiki_sections}

    diffs: list[DiffObject] = []
    for section in source_sections:
        heading = section["heading"]
        if not heading:
            continue
        src_body = section["body"]
        if heading not in wiki_by_heading:
            diffs.append(
                DiffObject(
                    type="new",
                    source_file=source_file_str,
                    wiki_file=wiki_file_str,
                    heading=heading,
                    before="",
                    after=src_body,
                )
            )
        else:
            wiki_body = wiki_by_heading[heading]
            max_len = max(len(src_body), len(wiki_body), 1)
            change_pct = abs(len(src_body) - len(wiki_body)) / max_len
            if change_pct > 0.10:
                diffs.append(
                    DiffObject(
                        type="change",
                        source_file=source_file_str,
                        wiki_file=wiki_file_str,
                        heading=heading,
                        before=wiki_body,
                        after=src_body,
                    )
                )

    if not diffs:
        return [
            DiffObject(
                type="same",
                source_file=source_file_str,
                wiki_file=wiki_file_str,
                heading="",
                before=existing,
                after=existing,
            )
        ]

    return diffs


# ---------------------------------------------------------------------------
# Step 3: Generate
# ---------------------------------------------------------------------------


def _extract_wiki_entry(response_text: str) -> str:
    """Extract content between <wiki_entry> tags. Raises ValueError if absent."""
    m = _WIKI_ENTRY_RE.search(response_text)
    if not m:
        raise ValueError(
            "LLM response missing <wiki_entry> tags. "
            f"Response preview: {response_text[:200]!r}"
        )
    return m.group(1).strip()


def _default_generate(text: str, domain: str, existing_wiki: str) -> str:
    """Generate wiki content via Claude API. Returns raw response including XML tags."""
    import anthropic  # noqa: PLC0415

    from memory.config import CLAUDE_MODEL  # noqa: PLC0415

    client = anthropic.Anthropic()
    existing_block = (
        f"Existing wiki content (update and extend, do not discard valid entries):\n{existing_wiki}"
        if existing_wiki.strip()
        else "No existing wiki content — generate fresh entries."
    )
    user_prompt = f"""Domain: {domain}

Source material:
{text}

{existing_block}

Generate a wiki entry with the following sections.
CRITICAL: Copy all numbers and metrics EXACTLY as they appear in the source — never paraphrase quantities.

## Skills
[One skill statement per line. Include specific technologies, frameworks, tools, and methodologies with context.]

## STAR Stories
[One or more stories in this format:]
**Situation:** ...
**Task:** ...
**Action:** ...
**Result:** [Copy metrics verbatim from source — exact numbers and units]
**Use When:** [keywords: role types and technical contexts]

## Use When
[2–4 sentences describing when to present this person for this domain. Reference specific role types.]

Wrap your entire response in <wiki_entry> tags."""

    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=2000,
        system=(
            "You are a technical wiki writer. Generate structured wiki content from "
            "user-provided source material. Follow the requested schema exactly."
        ),
        messages=[{"role": "user", "content": user_prompt}],
    )
    return response.content[0].text


def _target_wiki_path(source_file: Path, domain: str, wiki_dir: Path) -> Path:
    """Determine the target wiki file for a given source file and domain."""
    return wiki_dir / "domains" / f"{domain}.md"


# ---------------------------------------------------------------------------
# Step 6: Commit helpers
# ---------------------------------------------------------------------------


def _apply_approved(wiki_path: Path, results: list[ReviewResult]) -> str:
    """Merge approved ReviewResults into the final wiki file content."""
    # Check for a full-file replacement (headingless or new-file diff)
    for r in results:
        if r.approved and r.diff.type in ("absent", "new") and not r.diff.heading:
            return r.content

    # Section-level merges
    existing = wiki_path.read_text(encoding="utf-8") if wiki_path.exists() else ""
    sections = _parse_sections(existing)
    section_index = {s["heading"]: i for i, s in enumerate(sections)}

    for r in results:
        if not r.approved:
            continue
        diff = r.diff
        if diff.type == "new" and diff.heading:
            sections.append({"heading": diff.heading, "body": r.content})
        elif diff.type == "change" and diff.heading:
            idx = section_index.get(diff.heading)
            if idx is not None:
                sections[idx]["body"] = r.content
            else:
                sections.append({"heading": diff.heading, "body": r.content})

    return _render_sections(sections)


def _append_generation_log(
    wiki_dir: Path,
    source_files: list[str],
    wiki_files: list[str],
    approved: bool,
) -> None:
    """Append a row to wiki/meta/generation_log.md."""
    log_path = wiki_dir / "meta" / "generation_log.md"
    if not log_path.exists():
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            "| Date | Source | Wiki files | Status |\n"
            "|------|--------|------------|--------|\n",
            encoding="utf-8",
        )
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    sources = ", ".join(Path(f).name for f in source_files)
    wikis = ", ".join(Path(f).name for f in wiki_files)
    status = "approved" if approved else "rejected"
    row = f"| {ts} | {sources} | {wikis} | {status} |\n"
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(row)


def _commit_changes(
    results: list[ReviewResult],
    wiki_dir: Path,
    raw_dir: Path,
    hashes_path: Path,
) -> bool:
    """Step 6: Staged atomic commit. Returns True if any files were written."""
    from memory.wiki import load_hashes, save_hashes, update_raw_hash, update_wiki_hash  # noqa: PLC0415

    # Group approved results by target wiki file
    by_wiki: dict[str, list[ReviewResult]] = {}
    for r in results:
        if r.approved and r.diff.type != "same":
            by_wiki.setdefault(r.diff.wiki_file, []).append(r)

    if not by_wiki:
        return False

    tmp_files: list[tuple[Path, Path]] = []

    try:
        # Step 1: Write to .tmp files (one per wiki file)
        for wiki_file_str, approved in by_wiki.items():
            wiki_path = Path(wiki_file_str)
            final_content = _apply_approved(wiki_path, approved)
            tmp_path = wiki_path.with_suffix(wiki_path.suffix + ".tmp")
            wiki_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path.write_text(final_content, encoding="utf-8")
            tmp_files.append((tmp_path, wiki_path))

        # Step 2: Atomic rename
        for tmp_path, final_path in tmp_files:
            tmp_path.rename(final_path)
        tmp_files_after_rename: list[tuple[Path, Path]] = []

        # Step 3: Update hashes
        hashes = load_hashes(hashes_path)
        all_source_files: set[str] = set()
        all_wiki_files: list[str] = []

        for _, final_path in tmp_files:
            update_wiki_hash(final_path, hashes, base=wiki_dir.parent)
            all_wiki_files.append(str(final_path))

        for wiki_file_str, approved in by_wiki.items():
            for r in approved:
                src = Path(r.diff.source_file)
                all_source_files.add(str(src))
                if src.exists():
                    update_raw_hash(src, hashes, base=raw_dir.parent)

        save_hashes(hashes, hashes_path)

        # Step 4: Append generation log
        _append_generation_log(wiki_dir, list(all_source_files), all_wiki_files, approved=True)

    except Exception:
        # Clean up any unfinished .tmp files before re-raising
        for tmp_path, _ in tmp_files:
            if tmp_path.exists():
                tmp_path.unlink()
        raise

    return True


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def run_pipeline(
    file_path: Optional[Path] = None,
    force: bool = False,
    resolver: Optional[Callable] = None,
    generate_fn: Optional[Callable] = None,
    raw_dir: Path = None,
    wiki_dir: Path = None,
    hashes_path: Path = None,
) -> bool:
    """Orchestrate the L0→L1 generation pipeline.

    Args:
        file_path: Process a single raw/ file. None processes all stale files.
        force: Re-process even if hash is unchanged.
        resolver: Review gate test seam. None = interactive terminal.
        generate_fn: Wiki generation test seam. None = call Claude API.
            Signature: (text: str, domain: str, existing_wiki: str) -> str
            The returned string must wrap content in <wiki_entry> tags.
        raw_dir, wiki_dir, hashes_path: Override default paths (used in tests).
    """
    from memory.ingest import extract_text, identify_domain  # noqa: PLC0415
    from memory.lint import lint_intra  # noqa: PLC0415
    from memory.review_gate import run_review  # noqa: PLC0415
    from memory.wiki import get_stale_raw_files  # noqa: PLC0415

    raw = raw_dir or RAW_DIR
    wiki = wiki_dir or WIKI_DIR
    hashes = hashes_path or HASHES_PATH
    gen_fn = generate_fn or _default_generate

    # Step 0: Cleanup orphaned .tmp files from a prior crashed run
    cleanup_tmp_files(wiki)

    # Determine which files to process
    if file_path is not None:
        targets = [file_path]
    elif force:
        targets = sorted(f for f in raw.rglob("*") if f.is_file())
    else:
        targets = get_stale_raw_files(raw, hashes)

    if not targets:
        print("pipeline: no stale files to process.", file=sys.stderr)
        return False

    all_diffs: list[DiffObject] = []

    for src in targets:
        # Step 1: Ingest
        try:
            text = extract_text(src)
        except ValueError as exc:
            print(f"pipeline: skipping {src} — {exc}", file=sys.stderr)
            continue

        if not text.strip():
            print(f"pipeline: skipping {src} — empty text after extraction", file=sys.stderr)
            continue

        domains = identify_domain(text)
        primary_domain = domains[0]

        # Step 2: Diff
        wiki_path = _target_wiki_path(src, primary_domain, wiki)
        wiki_path.parent.mkdir(parents=True, exist_ok=True)
        diffs = compute_diffs(text, src, wiki_path)

        actionable = [d for d in diffs if d.type != "same"]
        if not actionable:
            print(f"pipeline: {src.name} — no changes detected (same)", file=sys.stderr)
            continue

        # Step 3: Generate wiki content for each actionable diff
        existing_wiki = wiki_path.read_text(encoding="utf-8") if wiki_path.exists() else ""
        generated_diffs: list[DiffObject] = []

        for diff in actionable:
            try:
                raw_response = gen_fn(diff.after, primary_domain, existing_wiki)
                generated_content = _extract_wiki_entry(raw_response)
            except (ValueError, Exception) as exc:
                raise PipelineError(
                    f"Wiki generation failed for {src}: {exc}"
                ) from exc
            generated_diffs.append(
                DiffObject(
                    type=diff.type,
                    source_file=diff.source_file,
                    wiki_file=diff.wiki_file,
                    heading=diff.heading,
                    before=diff.before,
                    after=generated_content,
                )
            )

        all_diffs.extend(generated_diffs)

    if not all_diffs:
        return False

    # Step 4: Lint proposed changes
    lint_violations = lint_intra(wiki)
    if lint_violations:
        errors = [v for v in lint_violations if v.severity == "error"]
        if errors:
            print(
                f"pipeline: lint found {len(errors)} error(s) — proceeding to review gate",
                file=sys.stderr,
            )
        # Lint results are informational; the review gate is the final gate

    # Step 5: Review gate
    results = run_review(all_diffs, resolver=resolver)

    # Step 6: Staged atomic commit
    committed = _commit_changes(results, wiki, raw, hashes)

    if not committed:
        _append_generation_log(wiki, [d.source_file for d in all_diffs], [], approved=False)

    return committed
