"""Review gate for L0→L1 wiki generation pipeline.

Exposes run_review(diff_objects, resolver) with three execution paths:
  1. resolver provided → test/automation mode (no terminal interaction)
  2. CAREER_OPS_BATCH truthy → write pending_review.md as JSON, sys.exit(2)
  3. Neither → interactive terminal flow using rich

pending_review.md stores serialised DiffObject JSON so that `memory review`
can deserialise and re-enter the gate in the next interactive session.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Optional

PENDING_REVIEW_PATH = Path("wiki/meta/pending_review.md")


@dataclass
class DiffObject:
    type: str  # "new" | "change" | "absent" | "same"
    source_file: str
    wiki_file: str
    heading: str
    before: str
    after: str


@dataclass
class ReviewResult:
    diff: DiffObject
    approved: bool
    edited_content: Optional[str] = field(default=None)

    @property
    def content(self) -> str:
        """Final content to write: edited if provided, otherwise diff.after."""
        return self.edited_content if self.edited_content is not None else self.diff.after


def _diff_to_dict(diff: DiffObject) -> dict:
    return asdict(diff)


def _dict_to_diff(d: dict) -> DiffObject:
    return DiffObject(
        type=d["type"],
        source_file=d["source_file"],
        wiki_file=d["wiki_file"],
        heading=d["heading"],
        before=d["before"],
        after=d["after"],
    )


def _write_pending_review(
    diff_objects: list[DiffObject],
    pending_path: Path = None,
) -> None:
    """Serialise diff objects to pending_review.md as JSON."""
    from datetime import datetime, timezone  # noqa: PLC0415

    path = pending_path or PENDING_REVIEW_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "diffs": [_diff_to_dict(d) for d in diff_objects],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_pending_review(pending_path: Path = None) -> list[DiffObject]:
    """Load serialised diff objects from pending_review.md.

    Returns empty list if the file is absent.
    """
    path = pending_path or PENDING_REVIEW_PATH
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [_dict_to_diff(d) for d in payload.get("diffs", [])]


def run_review(
    diff_objects: list[DiffObject],
    resolver: Optional[Callable[[list[DiffObject]], list[ReviewResult]]] = None,
    pending_path: Path = None,
) -> list[ReviewResult]:
    """Run the review gate and return a list of ReviewResult objects.

    Three execution paths:
    1. resolver provided: call resolver(diff_objects) — used in tests and automation.
    2. CAREER_OPS_BATCH truthy: write pending_review.md as JSON, exit(2).
    3. Neither: interactive terminal diff using rich.

    The resolver must return list[ReviewResult] matching diff_objects length.
    """
    from memory.config import CAREER_OPS_BATCH  # noqa: PLC0415

    if CAREER_OPS_BATCH:
        _write_pending_review(diff_objects, pending_path)
        print(
            "Batch mode: pending wiki changes written to "
            f"{pending_path or PENDING_REVIEW_PATH}. "
            "Run `memory review` in your next interactive session.",
            file=sys.stderr,
        )
        sys.exit(2)

    if resolver is not None:
        return resolver(diff_objects)

    return _interactive_review(diff_objects)


def _interactive_review(diff_objects: list[DiffObject]) -> list[ReviewResult]:
    """Interactive terminal review using rich for colored diff display."""
    try:
        from rich.console import Console  # noqa: PLC0415
        from rich.panel import Panel  # noqa: PLC0415
        from rich.text import Text  # noqa: PLC0415
    except ImportError:
        # Fallback: plain-text review if rich is unavailable
        return _plain_review(diff_objects)

    console = Console()
    results: list[ReviewResult] = []

    actionable = [d for d in diff_objects if d.type != "same"]
    if not actionable:
        console.print("[green]No changes to review — wiki is up to date.[/green]")
        return []

    for i, diff in enumerate(actionable):
        console.print(
            f"\n[bold]Change {i + 1}/{len(actionable)}[/bold] — "
            f"[cyan]{diff.type.upper()}[/cyan] "
            f"| source: {diff.source_file} → wiki: {Path(diff.wiki_file).name}"
        )
        if diff.heading:
            console.print(f"  Section: [bold]{diff.heading}[/bold]")

        if diff.before:
            console.print(Panel(Text(diff.before, style="red"), title="Before", expand=False))

        console.print(Panel(Text(diff.after, style="green"), title="After (proposed)", expand=False))

        while True:
            choice = console.input(
                "[bold]Approve? [/bold][green](y)[/green]es / [red](n)[/red]o / [yellow](e)[/yellow]dit: "
            ).strip().lower()
            if choice in ("y", "yes", ""):
                results.append(ReviewResult(diff=diff, approved=True))
                break
            elif choice in ("n", "no"):
                results.append(ReviewResult(diff=diff, approved=False))
                break
            elif choice in ("e", "edit"):
                console.print("Enter replacement content (end with a line containing only '.'):")
                lines = []
                while True:
                    line = console.input("")
                    if line == ".":
                        break
                    lines.append(line)
                edited = "\n".join(lines)
                results.append(ReviewResult(diff=diff, approved=True, edited_content=edited))
                break

    return results


def _plain_review(diff_objects: list[DiffObject]) -> list[ReviewResult]:
    """Fallback plain-text review when rich is not available."""
    results: list[ReviewResult] = []
    actionable = [d for d in diff_objects if d.type != "same"]
    for i, diff in enumerate(actionable):
        print(f"\n--- Change {i + 1}/{len(actionable)} ---")
        print(f"Type: {diff.type} | {diff.source_file} → {diff.wiki_file}")
        if diff.heading:
            print(f"Section: {diff.heading}")
        print(f"BEFORE:\n{diff.before or '(empty)'}")
        print(f"AFTER:\n{diff.after}")
        choice = input("Approve? (y/n): ").strip().lower()
        results.append(ReviewResult(diff=diff, approved=choice in ("y", "yes", "")))
    return results
