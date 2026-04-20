"""L2 ChromaDB embedding layer for L1 wiki content."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Optional

from memory import config
from memory.wiki import HASHES_PATH, WIKI_DIR, compute_hash, load_hashes, save_hashes

COLLECTION_SKILLS = "skills"
COLLECTION_STAR_STORIES = "star_stories"
COLLECTION_PREFERENCES = "preferences"

_STAR_SITUATION_RE = re.compile(r"\*\*Situation:\*\*\s*(.*)", re.IGNORECASE)
_STAR_RESULT_RE = re.compile(r"\*\*Result:\*\*\s*(.*)", re.IGNORECASE)


def _wiki_hash_key(path: Path, base: Path) -> str:
    """Return a portable relative-path key for .hashes.json."""
    return path.relative_to(base).as_posix()


def _parse_sections(text: str) -> dict[str, str]:
    """Parse markdown ## headings into {heading_lower: body} mapping."""
    sections: dict[str, str] = {}
    current = "_preamble"
    lines: list[str] = []

    for line in text.splitlines():
        if line.startswith("## "):
            sections[current] = "\n".join(lines).strip()
            current = line[3:].strip().lower()
            lines = []
        else:
            lines.append(line)

    sections[current] = "\n".join(lines).strip()
    return sections


def _non_empty_lines(text: str) -> list[str]:
    """Return non-empty, non-comment bullet lines from a markdown body."""
    result = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("<!--") or line.startswith("#"):
            continue
        if line.startswith("- "):
            line = line[2:].strip()
        if line:
            result.append(line)
    return result


# ---------------------------------------------------------------------------
# Per-type extraction helpers
# ---------------------------------------------------------------------------


def extract_skill_records(wiki_path: Path) -> list[dict]:
    """Extract one embedding record per skill bullet from a domain wiki file."""
    text = wiki_path.read_text(encoding="utf-8")
    sections = _parse_sections(text)
    domain = wiki_path.stem

    records = []
    for line in _non_empty_lines(sections.get("skills", "")):
        records.append(
            {
                "text": line,
                "metadata": {
                    "type": "skill",
                    "domain": domain,
                    "source_file": str(wiki_path),
                    "updated": "",
                },
            }
        )
    return records


def extract_story_records(wiki_path: Path) -> list[dict]:
    """Extract a compressed STAR story record from a stories wiki file.

    Embedding text: {situation}. {result}. Use when: {use_when}
    """
    text = wiki_path.read_text(encoding="utf-8")
    sections = _parse_sections(text)

    star_section = sections.get("star stories", "") or sections.get("stories", "")
    use_when = sections.get("use when", "")

    if not star_section.strip():
        return []

    situation_m = _STAR_SITUATION_RE.search(star_section)
    result_m = _STAR_RESULT_RE.search(star_section)

    parts = []
    if situation_m:
        parts.append(situation_m.group(1).strip())
    else:
        for line in star_section.splitlines():
            if line.strip():
                parts.append(line.strip())
                break

    if result_m:
        parts.append(result_m.group(1).strip())

    if use_when.strip():
        parts.append(f"Use when: {use_when.strip()}")

    embed_text = ". ".join(p for p in parts if p) or star_section.strip()[:500]

    return [
        {
            "text": embed_text,
            "metadata": {
                "type": "star_story",
                "source_file": str(wiki_path),
                "updated": "",
            },
        }
    ]


def extract_preference_records(wiki_path: Path) -> list[dict]:
    """Extract one embedding record per preference bullet from the preferences wiki file."""
    text = wiki_path.read_text(encoding="utf-8")
    records = []
    for line in _non_empty_lines(text):
        records.append(
            {
                "text": line,
                "metadata": {
                    "type": "preference",
                    "source_file": str(wiki_path),
                    "updated": "",
                },
            }
        )
    return records


def _collection_for_path(path: Path) -> str | None:
    """Return the ChromaDB collection name for a wiki file, or None if not embeddable."""
    parent_name = path.parent.name
    if parent_name == "domains":
        return COLLECTION_SKILLS
    if parent_name == "stories":
        return COLLECTION_STAR_STORIES
    if path.name == "preferences.md":
        return COLLECTION_PREFERENCES
    return None


def _extract_records(path: Path) -> tuple[str, list[dict]]:
    """Return (collection_name, records) for a wiki file."""
    collection_name = _collection_for_path(path)
    if not collection_name:
        return "", []
    if collection_name == COLLECTION_SKILLS:
        return collection_name, extract_skill_records(path)
    if collection_name == COLLECTION_STAR_STORIES:
        return collection_name, extract_story_records(path)
    return collection_name, extract_preference_records(path)


# ---------------------------------------------------------------------------
# Client / embedding function factories (injectable for tests)
# ---------------------------------------------------------------------------


def _make_client(chroma_path: str = None):
    """Create a ChromaDB PersistentClient."""
    import chromadb  # noqa: PLC0415

    return chromadb.PersistentClient(path=chroma_path or config.CHROMA_PATH)


def _make_ef(model_name: str = None):
    """Create a SentenceTransformerEmbeddingFunction."""
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction  # noqa: PLC0415

    return SentenceTransformerEmbeddingFunction(model_name=model_name or config.EMBED_MODEL)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def embed_wiki_file(
    path: Path,
    *,
    hashes_path: Path = None,
    wiki_base: Path = None,
    client: Any = None,
    embedding_function: Any = None,
) -> int:
    """Embed a single wiki file into ChromaDB. Returns number of records upserted.

    Args:
        path: Path to the wiki file.
        hashes_path: Override for wiki/meta/.hashes.json.
        wiki_base: Base path for hash key computation (defaults to WIKI_DIR.parent).
        client: ChromaDB client — inject in tests to use EphemeralClient.
        embedding_function: EmbeddingFunction — inject in tests to avoid model download.
    """
    hp = hashes_path or HASHES_PATH
    base = wiki_base or WIKI_DIR.parent

    collection_name, records = _extract_records(path)
    if not records:
        return 0

    c = client or _make_client()
    ef = embedding_function or _make_ef()
    collection = c.get_or_create_collection(name=collection_name, embedding_function=ef)

    ids = [f"{path.stem}__{collection_name}__{i}" for i in range(len(records))]
    texts = [r["text"] for r in records]
    metadatas = [r["metadata"] for r in records]

    collection.upsert(documents=texts, metadatas=metadatas, ids=ids)

    hashes = load_hashes(hp)
    key = _wiki_hash_key(path, base)
    entry = hashes.get(key, {})
    entry["embedded"] = compute_hash(path)
    hashes[key] = entry
    save_hashes(hashes, hp)

    return len(records)


def rebuild_all(
    *,
    wiki_dir: Path = None,
    hashes_path: Path = None,
    client: Any = None,
    embedding_function: Any = None,
) -> int:
    """Clear all collections and re-embed every eligible wiki file.

    Returns total number of records embedded.
    """
    wiki = wiki_dir or WIKI_DIR
    hp = hashes_path or HASHES_PATH
    base = wiki.parent

    c = client or _make_client()
    ef = embedding_function or _make_ef()

    for name in (COLLECTION_SKILLS, COLLECTION_STAR_STORIES, COLLECTION_PREFERENCES):
        try:
            c.delete_collection(name)
        except Exception:
            pass

    total = 0
    for path in sorted(wiki.rglob("*.md")):
        if "meta" in path.parts:
            continue
        collection_name, records = _extract_records(path)
        if not records:
            continue

        collection = c.get_or_create_collection(name=collection_name, embedding_function=ef)
        ids = [f"{path.stem}__{collection_name}__{i}" for i in range(len(records))]
        texts = [r["text"] for r in records]
        metadatas = [r["metadata"] for r in records]
        collection.upsert(documents=texts, metadatas=metadatas, ids=ids)

        hashes = load_hashes(hp)
        key = _wiki_hash_key(path, base)
        entry = hashes.get(key, {})
        entry["embedded"] = compute_hash(path)
        hashes[key] = entry
        save_hashes(hashes, hp)

        total += len(records)

    return total


def get_changed_wiki_files(
    wiki_dir: Path = None,
    hashes_path: Path = None,
) -> list[Path]:
    """Return wiki files that need re-embedding (new or changed since last embed)."""
    wiki = wiki_dir or WIKI_DIR
    hp = hashes_path or HASHES_PATH
    base = wiki.parent

    if not wiki.exists():
        return []

    hashes = load_hashes(hp)
    changed = []
    for path in sorted(wiki.rglob("*.md")):
        if "meta" in path.parts:
            continue
        if _collection_for_path(path) is None:
            continue
        key = _wiki_hash_key(path, base)
        entry = hashes.get(key, {})
        if entry.get("embedded") != compute_hash(path):
            changed.append(path)
    return changed
