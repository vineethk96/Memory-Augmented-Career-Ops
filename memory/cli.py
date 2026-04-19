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
    click.echo("wiki status: not yet implemented (Unit 4)", err=True)


# ---------------------------------------------------------------------------
# Top-level placeholder subcommands
# ---------------------------------------------------------------------------

@memory.command()
def setup():
    """Download embedding model and initialise ChromaDB collections."""
    click.echo("setup: not yet implemented (Unit 6)", err=True)


@memory.command()
@click.option("--file", "file_path", default=None, help="Process a single raw/ file.")
@click.option("--force", is_flag=True, help="Re-process even if hash unchanged.")
def pipeline(file_path, force):
    """Run the L0→L1 generation pipeline (ingest → diff → generate → lint → review → commit)."""
    click.echo("pipeline: not yet implemented (Unit 5)", err=True)


@memory.command()
def review():
    """Interactively review pending wiki changes."""
    click.echo("review: not yet implemented (Unit 5)", err=True)


@memory.command()
@click.option("--changed", is_flag=True, help="Re-embed only changed wiki files.")
def embed(changed):
    """Embed wiki files into ChromaDB (L2 semantic index)."""
    click.echo("embed: not yet implemented (Unit 6)", err=True)


@memory.command()
@click.option("--query", required=True, help="Natural-language search query.")
@click.option(
    "--type",
    "result_type",
    type=click.Choice(["skill", "star_story", "preference"]),
    default="skill",
)
@click.option("--domain", default=None)
@click.option("--top-k", default=8, show_default=True)
def search(query, result_type, domain, top_k):
    """Semantic search over the L2 ChromaDB index. Prints JSON to stdout."""
    click.echo("search: not yet implemented (Unit 6)", err=True)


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
)
@click.option("--json", "as_json", is_flag=True)
def lint(mode, as_json):
    """Check wiki files for contradictions (intra) or raw/ drift (cross)."""
    click.echo("lint: not yet implemented (Unit 5)", err=True)


@memory.command("config")
@click.option("--key", required=True, help="Config key to read (e.g. PYTHON_EXECUTABLE).")
def config_cmd(key):
    """Print a single config value to stdout. Used by Node.js subprocess callers."""
    from memory import config as cfg  # noqa: PLC0415

    value = getattr(cfg, key, None)
    if value is None:
        raise click.ClickException(f"Unknown config key: {key}")
    click.echo(value)
