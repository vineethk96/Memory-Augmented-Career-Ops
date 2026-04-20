"""Click CLI entrypoint for the memory module.

Run via: python -m memory <command>
"""

import click


@click.group()
def memory():
    """Career-Ops memory layer — manage L0–L4 knowledge infrastructure."""


# ---------------------------------------------------------------------------
# wiki group (Unit 4 implements logic)
# ---------------------------------------------------------------------------

@memory.group()
def wiki():
    """Wiki management commands."""


@wiki.command("status")
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
def wiki_status(as_json: bool):
    """Show freshness summary: stale raw/ files, edited wiki files, domain dates."""
    import json as _json  # noqa: PLC0415
    from datetime import datetime, timedelta, timezone  # noqa: PLC0415

    from memory.wiki import (  # noqa: PLC0415
        STALE_DAYS,
        get_domain_freshness,
        get_manually_edited_wiki_files,
        get_old_raw_files,
        get_stale_raw_files,
    )

    stale = [str(p) for p in get_stale_raw_files()]
    old = [str(p) for p in get_old_raw_files()]
    edited = [str(p) for p in get_manually_edited_wiki_files()]
    domain_freshness = get_domain_freshness()

    if as_json:
        click.echo(
            _json.dumps(
                {
                    "stale_files": stale,
                    "edited_wiki_files": edited,
                    "domain_freshness": domain_freshness,
                },
                indent=2,
            )
        )
        return

    # Human-readable output
    threshold = datetime.now(timezone.utc) - timedelta(days=STALE_DAYS)

    click.echo("=== Memory Wiki Status ===\n")

    click.echo(f"Stale raw/ files (hash changed, {len(stale)} total):")
    if stale:
        for f in stale:
            click.echo(f"  {f}")
    else:
        click.echo("  (none)")

    click.echo(f"\nOld raw/ files (no update in {STALE_DAYS}+ days, {len(old)} total):")
    if old:
        for f in old:
            click.echo(f"  {f}")
    else:
        click.echo("  (none)")

    click.echo(f"\nManually edited wiki files ({len(edited)} total):")
    if edited:
        for f in edited:
            click.echo(f"  {f}")
    else:
        click.echo("  (none)")

    click.echo("\nDomain freshness:")
    if domain_freshness:
        for domain, ts in sorted(domain_freshness.items()):
            if ts is None:
                status = "never processed"
            else:
                last = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                age_days = (datetime.now(timezone.utc) - last).days
                flag = " ⚠ stale" if last < threshold else ""
                status = f"{ts} ({age_days}d ago){flag}"
            click.echo(f"  {domain}: {status}")
    else:
        click.echo("  (no raw/ subdirectories found)")


# ---------------------------------------------------------------------------
# Top-level placeholder subcommands
# ---------------------------------------------------------------------------

@memory.command()
@click.argument("file_path", metavar="FILE")
def ingest(file_path: str):
    """Extract text from a raw/ file and print it to stdout."""
    import json as _json  # noqa: PLC0415
    import sys  # noqa: PLC0415
    from pathlib import Path  # noqa: PLC0415

    from memory.ingest import extract_text, identify_domain  # noqa: PLC0415

    path = Path(file_path)
    if not path.exists():
        click.echo(f"File not found: {file_path}", err=True)
        sys.exit(1)
    text = extract_text(path)
    domains = identify_domain(text)
    click.echo(f"# Domains: {', '.join(domains)}", err=True)
    click.echo(text)


@memory.command()
def setup():
    """Download embedding model and initialise ChromaDB collections."""
    _scaffold_wiki_structure()

    from memory import config as cfg  # noqa: PLC0415

    if cfg.MEMORY_SKIP_EMBED:
        click.echo("setup: skipped embedding setup (MEMORY_SKIP_EMBED is set)", err=True)
        return

    click.echo(f"setup: loading embedding model {cfg.EMBED_MODEL!r}...", err=True)
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction  # noqa: PLC0415

    ef = SentenceTransformerEmbeddingFunction(model_name=cfg.EMBED_MODEL)

    import chromadb  # noqa: PLC0415
    from memory.embedder import (  # noqa: PLC0415
        COLLECTION_PREFERENCES,
        COLLECTION_SKILLS,
        COLLECTION_STAR_STORIES,
    )

    client = chromadb.PersistentClient(path=cfg.CHROMA_PATH)
    for name in (COLLECTION_SKILLS, COLLECTION_STAR_STORIES, COLLECTION_PREFERENCES):
        client.get_or_create_collection(name=name, embedding_function=ef)

    click.echo("setup: embedding model ready and ChromaDB collections initialised.", err=True)


def _scaffold_wiki_structure() -> None:
    """Create wiki/ directory layout and seed general.md if absent."""
    from pathlib import Path  # noqa: PLC0415

    wiki = Path("wiki")
    for subdir in ("domains", "profile", "stories"):
        (wiki / subdir).mkdir(parents=True, exist_ok=True)
    meta = wiki / "meta"
    meta.mkdir(parents=True, exist_ok=True)

    hashes_file = meta / ".hashes.json"
    if not hashes_file.exists():
        hashes_file.write_text("{}", encoding="utf-8")

    generation_log = meta / "generation_log.md"
    if not generation_log.exists():
        generation_log.write_text(
            "| Date | Source | Wiki files | Status |\n"
            "|------|--------|------------|--------|\n",
            encoding="utf-8",
        )

    general_md = wiki / "domains" / "general.md"
    if not general_md.exists():
        general_md.write_text(
            "# General\n\n"
            "> **Domain:** general  \n"
            "> **Generation owner:** `memory pipeline` (fallback — content routed here "
            "when no specific domain keyword matches)  \n"
            "> **Last generated:** —\n\n"
            "This wiki page captures skills and experiences that span multiple domains "
            "or do not fit a specific technical domain.\n\n"
            "## Skills\n\n"
            "<!-- No entries yet. Run `memory pipeline` to generate content. -->\n\n"
            "## STAR Stories\n\n"
            "<!-- No entries yet. -->\n\n"
            "## Use When\n\n"
            "Use this page for cross-functional skills or content that does not match "
            "any specific technical domain.\n",
            encoding="utf-8",
        )


@memory.command()
@click.option("--file", "file_path", default=None, help="Process a single raw/ file.")
@click.option("--force", is_flag=True, help="Re-process even if hash unchanged.")
def pipeline(file_path, force):
    """Run the L0→L1 generation pipeline (ingest → diff → generate → lint → review → commit)."""
    import sys  # noqa: PLC0415
    from pathlib import Path  # noqa: PLC0415

    from memory.pipeline import PipelineError, run_pipeline  # noqa: PLC0415

    try:
        src = Path(file_path) if file_path else None
        committed = run_pipeline(file_path=src, force=force)
        if committed:
            click.echo("pipeline: wiki files updated.", err=True)
        else:
            click.echo("pipeline: no changes committed.", err=True)
    except PipelineError as exc:
        click.echo(f"pipeline error: {exc}", err=True)
        sys.exit(1)


@memory.command()
def review():
    """Interactively review pending wiki changes from a prior batch run."""
    import sys  # noqa: PLC0415

    from memory.pipeline import PipelineError, _commit_changes  # noqa: PLC0415
    from memory.review_gate import PENDING_REVIEW_PATH, load_pending_review, run_review  # noqa: PLC0415

    diffs = load_pending_review()
    if not diffs:
        click.echo("No pending review found. Run `memory pipeline` to generate changes.", err=True)
        return

    click.echo(f"Resuming review of {len(diffs)} pending change(s) from {PENDING_REVIEW_PATH}", err=True)
    results = run_review(diffs)

    from pathlib import Path  # noqa: PLC0415
    wiki_dir = Path("wiki")
    raw_dir = Path("raw")
    hashes_path = Path("wiki/meta/.hashes.json")

    try:
        committed = _commit_changes(results, wiki_dir, raw_dir, hashes_path)
    except PipelineError as exc:
        click.echo(f"commit error: {exc}", err=True)
        sys.exit(1)

    if committed:
        PENDING_REVIEW_PATH.unlink(missing_ok=True)
        click.echo("review: changes committed and pending_review.md removed.", err=True)
    else:
        click.echo("review: all changes rejected — no files modified.", err=True)


@memory.command()
@click.option("--changed", is_flag=True, help="Re-embed only changed wiki files.")
def embed(changed):
    """Embed wiki files into ChromaDB (L2 semantic index)."""
    from memory import config as cfg  # noqa: PLC0415

    if cfg.MEMORY_SKIP_EMBED:
        click.echo("embed: skipped (MEMORY_SKIP_EMBED is set)", err=True)
        return

    from memory.embedder import embed_wiki_file, get_changed_wiki_files, rebuild_all  # noqa: PLC0415

    if changed:
        files = get_changed_wiki_files()
        if not files:
            click.echo("embed: no changed wiki files to embed.", err=True)
            return
        total = 0
        for path in files:
            n = embed_wiki_file(path)
            click.echo(f"embed: {n} records from {path}", err=True)
            total += n
        click.echo(f"embed: done — {total} records from {len(files)} file(s).", err=True)
    else:
        total = rebuild_all()
        click.echo(f"embed: rebuilt all collections — {total} records total.", err=True)


@memory.command()
@click.option("--query", "query_text", required=True, help="Natural-language search query.")
@click.option(
    "--type",
    "result_type",
    type=click.Choice(["skill", "star_story", "preference"]),
    default="skill",
    show_default=True,
)
@click.option("--domain", default=None, help="Filter by domain metadata tag.")
@click.option("--seniority", default=None, help="Filter by seniority metadata tag.")
@click.option("--top-k", default=8, show_default=True, type=int)
def search(query_text, result_type, domain, seniority, top_k):
    """Semantic search over the L2 ChromaDB index. Prints JSON to stdout."""
    import json as _json  # noqa: PLC0415

    from memory.search import query as _query  # noqa: PLC0415

    results = _query(
        query_text, type=result_type, domain=domain, seniority=seniority, top_k=top_k
    )
    click.echo(_json.dumps(results, indent=2))


@memory.group()
def ledger():
    """L3 SQLite ledger commands."""


@ledger.command("record")
@click.option(
    "--event",
    required=True,
    type=click.Choice(["research", "application", "session"]),
)
@click.option("--company", required=True, help="Company name (or search query for session events).")
@click.option("--url", default=None, help="Company URL (research/application events).")
@click.option("--role", default=None, help="Job title (application events).")
@click.option("--count", default=0, type=int, show_default=True, help="Result count (session events).")
def ledger_record(event, company, url, role, count):
    """Record an activity event in the L3 ledger."""
    from memory import ledger as _ledger  # noqa: PLC0415

    if event == "research":
        cid = _ledger.record_company(company, url)
        click.echo(f"Recorded research event for {company!r} (id={cid})", err=True)
    elif event == "application":
        cid = _ledger.record_company(company, url)
        _ledger.record_application(cid, role)
        click.echo(f"Recorded application for {company!r} role={role!r}", err=True)
    elif event == "session":
        _ledger.record_session(company, count)
        click.echo(f"Recorded session query={company!r} count={count}", err=True)


@ledger.command("query")
@click.option("--company", required=True)
def ledger_query(company):
    """Query L3 ledger state for a company. Prints JSON to stdout."""
    import json  # noqa: PLC0415

    from memory import ledger as _ledger  # noqa: PLC0415

    result = _ledger.query_company(company)
    click.echo(json.dumps(result, indent=2))


@memory.command()
@click.option(
    "--mode",
    type=click.Choice(["intra", "cross"]),
    default="intra",
    show_default=True,
    help="intra: wiki vs wiki; cross: wiki vs raw/ source files.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit violations as JSON array.")
def lint(mode, as_json):
    """Check wiki files for contradictions (intra) or raw/ drift (cross)."""
    import json as _json  # noqa: PLC0415
    import sys  # noqa: PLC0415

    from memory.lint import lint_cross, lint_intra  # noqa: PLC0415

    if mode == "intra":
        violations = lint_intra()
    else:
        violations = lint_cross()

    if as_json:
        click.echo(_json.dumps([v.to_dict() for v in violations], indent=2))
    else:
        if not violations:
            click.echo("No contradictions found.")
        else:
            for v in violations:
                icon = "✖" if v.severity == "error" else "⚠"
                click.echo(f"{icon} [{v.type}] {v.message}")
                for sf in v.source_files:
                    click.echo(f"  in: {sf}")

    if violations and any(v.severity == "error" for v in violations):
        sys.exit(1)


@memory.command("config")
@click.option("--key", required=True, help="Config key to read (e.g. PYTHON_EXECUTABLE).")
def config_cmd(key):
    """Print a single config value to stdout. Used by Node.js subprocess callers."""
    from memory import config as cfg  # noqa: PLC0415

    value = getattr(cfg, key, None)
    if value is None:
        raise click.ClickException(f"Unknown config key: {key}")
    click.echo(value)
