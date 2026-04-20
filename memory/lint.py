"""Contradiction detection for wiki files.

Two modes:
- intra: checks wiki files against each other (metric conflicts, timeline overlaps)
- cross: checks wiki files against raw/ source files (paraphrase drift, untraceable metrics)

Both modes are read-only and write nothing.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

WIKI_DIR = Path("wiki")
RAW_DIR = Path("raw")

# Matches: "Latency: 40%" or "throughput — 3x" or "Response time: 200ms"
# Label group uses [^\S\n] (spaces/tabs only, not newlines) to prevent cross-line matches.
_LABELED_METRIC_RE = re.compile(
    r'\b([A-Za-z][a-zA-Z0-9 \t]{1,20}?)\s*[:–\-]\s*(\d+(?:\.\d+)?)\s*(%|x|ms|sec|seconds?|min|minutes?|hours?|days?|weeks?|months?|years?|GB|MB|KB|rpm|rps)',
    re.IGNORECASE,
)
# Vague language patterns — signal for paraphrase drift
_VAGUE_RE = re.compile(
    r'\b(significantly|dramatically|substantially|greatly|vastly|considerably|'
    r'much (?:faster|better|larger|smaller|more|less)|far (?:faster|better|more))\b',
    re.IGNORECASE,
)
# Year ranges: "2020–2022" or "2021-present"
_YEAR_RANGE_RE = re.compile(
    r'\b(20\d\d)\s*[-–]\s*(20\d\d|present)\b',
    re.IGNORECASE,
)


@dataclass
class Violation:
    type: str  # "metric_conflict" | "timeline_overlap" | "paraphrase_drift" | "untraceable_metric"
    severity: str  # "error" | "warning"
    message: str
    source_files: list[str]
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def _extract_labeled_metrics(text: str) -> dict[str, list[tuple[str, str]]]:
    """Return {label: [(value, unit), ...]} for all labeled metric patterns in text."""
    result: dict[str, list[tuple[str, str]]] = {}
    for m in _LABELED_METRIC_RE.finditer(text):
        label = m.group(1).strip().lower()
        value = m.group(2)
        unit = m.group(3).lower()
        result.setdefault(label, []).append((value, unit))
    return result


def _extract_year_ranges(text: str) -> list[tuple[int, int]]:
    """Extract (start_year, end_year) pairs from text. 'present' maps to 9999."""
    ranges = []
    for m in _YEAR_RANGE_RE.finditer(text):
        start = int(m.group(1))
        end_str = m.group(2).lower()
        end = 9999 if end_str == "present" else int(end_str)
        ranges.append((start, end))
    return ranges


def lint_intra(wiki_dir: Path = None) -> list[Violation]:
    """Check wiki files against each other for metric conflicts and timeline overlaps."""
    wiki = wiki_dir or WIKI_DIR
    violations: list[Violation] = []

    if not wiki.exists():
        return violations

    wiki_files = sorted(f for f in wiki.rglob("*.md") if f.is_file())

    # Collect per-file labeled metrics
    file_metrics: dict[str, dict[str, list[tuple[str, str]]]] = {}
    for wf in wiki_files:
        file_metrics[str(wf)] = _extract_labeled_metrics(wf.read_text(encoding="utf-8"))

    # Cross-file metric conflict check
    paths = list(file_metrics.keys())
    for i, fa in enumerate(paths):
        for fb in paths[i + 1 :]:
            metrics_a = file_metrics[fa]
            metrics_b = file_metrics[fb]
            for label in set(metrics_a) & set(metrics_b):
                pairs_a = {(v, u) for v, u in metrics_a[label]}
                pairs_b = {(v, u) for v, u in metrics_b[label]}
                for va, ua in pairs_a:
                    for vb, ub in pairs_b:
                        if ua == ub and va != vb:
                            violations.append(
                                Violation(
                                    type="metric_conflict",
                                    severity="error",
                                    message=(
                                        f"Metric conflict for '{label}': "
                                        f"{va}{ua} (in {Path(fa).name}) vs "
                                        f"{vb}{ub} (in {Path(fb).name})"
                                    ),
                                    source_files=[fa, fb],
                                    details={
                                        "label": label,
                                        "value_a": f"{va}{ua}",
                                        "value_b": f"{vb}{ub}",
                                    },
                                )
                            )

    # Timeline overlap check — stories files only
    story_files = [f for f in paths if "stories" in f]
    file_ranges: dict[str, list[tuple[int, int]]] = {}
    for sf in story_files:
        text = Path(sf).read_text(encoding="utf-8")
        ranges = _extract_year_ranges(text)
        if ranges:
            file_ranges[sf] = ranges

    story_paths = list(file_ranges.keys())
    for i, fa in enumerate(story_paths):
        for fb in story_paths[i + 1 :]:
            for sa, ea in file_ranges[fa]:
                for sb, eb in file_ranges[fb]:
                    if sa <= eb and sb <= ea:
                        overlap = min(ea, eb) - max(sa, sb)
                        if overlap >= 1:
                            end_a = "present" if ea == 9999 else str(ea)
                            end_b = "present" if eb == 9999 else str(eb)
                            violations.append(
                                Violation(
                                    type="timeline_overlap",
                                    severity="warning",
                                    message=(
                                        f"Timeline overlap: {sa}–{end_a} in "
                                        f"{Path(fa).name} overlaps "
                                        f"{sb}–{end_b} in {Path(fb).name}"
                                    ),
                                    source_files=[fa, fb],
                                    details={
                                        "range_a": f"{sa}-{end_a}",
                                        "range_b": f"{sb}-{end_b}",
                                    },
                                )
                            )

    return violations


def lint_cross(wiki_dir: Path = None, raw_dir: Path = None) -> list[Violation]:
    """Check wiki files against raw/ source files for paraphrase drift and untraceable metrics."""
    from memory.ingest import extract_text  # noqa: PLC0415

    wiki = wiki_dir or WIKI_DIR
    raw = raw_dir or RAW_DIR
    violations: list[Violation] = []

    if not wiki.exists() or not raw.exists():
        return violations

    # Build combined raw/ text corpus
    all_raw_text = ""
    for rf in sorted(raw.rglob("*")):
        if not rf.is_file():
            continue
        try:
            all_raw_text += "\n" + extract_text(rf)
        except (ValueError, Exception):
            continue

    for wf in sorted(wiki.rglob("*.md")):
        if not wf.is_file():
            continue
        text = wf.read_text(encoding="utf-8")

        # Paraphrase drift: vague language in wiki that should be a number
        for m in _VAGUE_RE.finditer(text):
            violations.append(
                Violation(
                    type="paraphrase_drift",
                    severity="warning",
                    message=(
                        f"Vague language '{m.group(0)}' in {wf.name} — "
                        f"check whether raw/ has a specific metric"
                    ),
                    source_files=[str(wf)],
                    details={"match": m.group(0)},
                )
            )

        # Untraceable metrics: labeled metrics in wiki not found verbatim in raw/
        for m in _LABELED_METRIC_RE.finditer(text):
            metric_str = m.group(0).strip()
            if metric_str not in all_raw_text:
                violations.append(
                    Violation(
                        type="untraceable_metric",
                        severity="error",
                        message=(
                            f"Wiki metric '{metric_str}' in {wf.name} "
                            f"has no verbatim match in raw/"
                        ),
                        source_files=[str(wf)],
                        details={"metric": metric_str},
                    )
                )

    return violations
