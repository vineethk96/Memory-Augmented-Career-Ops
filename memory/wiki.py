"""Wiki file I/O, hash tracking, freshness warnings, and token budget guard."""

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

HASHES_PATH = Path("wiki/meta/.hashes.json")
RAW_DIR = Path("raw")
WIKI_DIR = Path("wiki")
STALE_DAYS = 90


def compute_hash(path: Path) -> str:
    """Return SHA-256 hex digest of a file's content."""
    sha = hashlib.sha256()
    sha.update(path.read_bytes())
    return sha.hexdigest()


def _hash_key(path: Path, base: Path) -> str:
    """Return a portable relative-path key for the hash store."""
    return path.relative_to(base).as_posix()


def load_hashes(hashes_path: Path = None) -> dict:
    """Load the hash store. Returns empty dict if file is absent or empty."""
    p = hashes_path or HASHES_PATH
    if not p.exists():
        return {}
    text = p.read_text(encoding="utf-8").strip()
    if not text:
        return {}
    return json.loads(text)


def save_hashes(hashes: dict, hashes_path: Path = None) -> None:
    """Persist the hash store to .hashes.json."""
    p = hashes_path or HASHES_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(hashes, indent=2, sort_keys=True), encoding="utf-8")


def update_raw_hash(path: Path, hashes: dict, base: Path = None) -> dict:
    """Update a raw/ file entry with current content hash and last_seen timestamp."""
    key = _hash_key(path, base or path.parent.parent)
    hashes[key] = {
        "hash": compute_hash(path),
        "last_seen": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return hashes


def update_wiki_hash(path: Path, hashes: dict, base: Path = None) -> dict:
    """Record the generated_hash for a wiki file after pipeline commit."""
    key = _hash_key(path, base or path.parent.parent)
    entry = hashes.get(key, {})
    entry["generated_hash"] = compute_hash(path)
    hashes[key] = entry
    return hashes


def get_stale_raw_files(
    raw_dir: Path = None,
    hashes_path: Path = None,
) -> list[Path]:
    """Return raw/ files whose current content hash differs from the stored hash.

    Also returns files with no hash entry (never processed).
    """
    raw = raw_dir or RAW_DIR
    if not raw.exists():
        return []
    hashes = load_hashes(hashes_path)
    base = raw.parent
    stale: list[Path] = []
    for path in sorted(raw.rglob("*")):
        if not path.is_file():
            continue
        key = _hash_key(path, base)
        entry = hashes.get(key)
        if entry is None or compute_hash(path) != entry.get("hash", ""):
            stale.append(path)
    return stale


def get_old_raw_files(
    raw_dir: Path = None,
    hashes_path: Path = None,
    stale_days: int = STALE_DAYS,
) -> list[Path]:
    """Return raw/ files whose last_seen is older than stale_days days."""
    raw = raw_dir or RAW_DIR
    if not raw.exists():
        return []
    hashes = load_hashes(hashes_path)
    base = raw.parent
    threshold = datetime.now(timezone.utc) - timedelta(days=stale_days)
    old: list[Path] = []
    for path in sorted(raw.rglob("*")):
        if not path.is_file():
            continue
        key = _hash_key(path, base)
        entry = hashes.get(key)
        if not entry:
            continue
        last_seen_str = entry.get("last_seen")
        if not last_seen_str:
            continue
        last_seen = datetime.fromisoformat(last_seen_str.replace("Z", "+00:00"))
        if last_seen < threshold:
            old.append(path)
    return old


def get_manually_edited_wiki_files(
    wiki_dir: Path = None,
    hashes_path: Path = None,
) -> list[Path]:
    """Return wiki files whose content hash differs from the stored generated_hash."""
    wiki = wiki_dir or WIKI_DIR
    if not wiki.exists():
        return []
    hashes = load_hashes(hashes_path)
    base = wiki.parent
    edited: list[Path] = []
    for path in sorted(wiki.rglob("*.md")):
        if not path.is_file():
            continue
        key = _hash_key(path, base)
        entry = hashes.get(key)
        if not entry:
            continue
        generated_hash = entry.get("generated_hash")
        if generated_hash and compute_hash(path) != generated_hash:
            edited.append(path)
    return edited


def get_domain_freshness(
    raw_dir: Path = None,
    hashes_path: Path = None,
) -> dict[str, str | None]:
    """Return per-domain last_seen dates (or None if never processed)."""
    raw = raw_dir or RAW_DIR
    if not raw.exists():
        return {}
    hashes = load_hashes(hashes_path)
    base = raw.parent
    freshness: dict[str, str | None] = {}
    for subdir in sorted(raw.iterdir()):
        if not subdir.is_dir():
            continue
        domain = subdir.name
        latest: str | None = None
        for path in subdir.rglob("*"):
            if not path.is_file():
                continue
            entry = hashes.get(_hash_key(path, base))
            if not entry:
                continue
            ts = entry.get("last_seen")
            if ts and (latest is None or ts > latest):
                latest = ts
        freshness[domain] = latest
    return freshness
