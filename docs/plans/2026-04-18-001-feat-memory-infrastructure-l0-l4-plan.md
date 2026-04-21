---
title: "feat: Add L0–L4 Memory Infrastructure to Career-Ops"
type: feat
status: completed
date: 2026-04-18
origin: docs/career_ops_spec_v1.1.docx
deepened: 2026-04-19
---

# feat: Add L0–L4 Memory Infrastructure to Career-Ops

## Overview

Career-Ops currently has no persistent memory across sessions. Every evaluation starts cold with only the user's static profile files (`cv.md`, `config/profile.yml`, `modes/_profile.md`). This plan implements the full memory stack defined in `docs/career_ops_spec_v1.1.docx` — a five-layer hybrid system that gives Career-Ops durable knowledge of the user's skills, experience, and job search history without relying on any cloud service.

The memory layer is a Python module/CLI (`memory/`) that sits alongside the existing Node.js `.mjs` scripts and integrates into the Career-Ops skill via context injection and subprocess calls.

## Problem Frame

The system loses context between sessions. When a user evaluates 50 offers over three weeks, the AI cannot recall: which companies were already researched, which STAR stories are strongest for a given domain, or how the user's preferences have evolved. The spec defines a clean separation of concerns across five layers, organized by **mutability and staleness risk**, that solves this without cloud dependencies or fragile session state.

## Requirements Trace

- R1. L0 raw/ directory accepts user-authored source material in any format (MD, TXT, PDF, DOCX, JSON). LLM never writes to it.
- R2. L1 wiki/ is LLM-generated from L0 with a mandatory user-approval review gate before any commit. Quantified metrics are verbatim from raw/.
- R3. L2 ChromaDB local index embeds skill statements and STAR story summaries from L1 for semantic job matching.
- R4. L3 SQLite ledger tracks companies, applications, and search sessions with deduplication logic (`should_research()`).
- R5. L4 outputs (resumes, cover letters, interview prep) are always regenerated from L1+L2 and never stored as retrieval artifacts. User approval required before saving.
- R6. No cloud dependencies. All storage, embedding, and generation can run locally (ChromaDB embedded mode, sentence-transformers, SQLite). Wiki generation uses Claude API but is swappable.
- R7. Career-Ops skill modes inject relevant L1 wiki context at evaluation time, and write L3 ledger rows after research/application events.
- R8. The data contract is preserved: user layer files (`cv.md`, `config/profile.yml`, `modes/_profile.md`, `data/`, `reports/`) are never touched by the memory system.

## Scope Boundaries

- L4 resume generation is covered as a flow and integration spec; the existing `generate-pdf.mjs` handles actual PDF rendering — this plan wires the data, not the renderer.
- Ollama/local LLM as wiki generation backend is out of scope for v1 (Claude API only).
- MemPalace session memory layer is explicitly deferred (see spec §11.1).
- Temporal knowledge graph (spec §11.3) and streaming ingestion (spec §11.4) are future considerations.
- The Nix `flake.nix` devshell is not modified; Python is assumed available system-wide or via the user's own venv.
- Multi-language wiki support (domain files in DE/FR/JA) is out of scope for v1.

## Context & Research

### Relevant Code and Patterns

- `SKILL.md` — Mode router at `.claude/skills/career-ops/SKILL.md`. Context loading happens here before mode execution. This is the primary integration seam for L1 wiki injection (lines 72–95).
- `modes/_shared.md` — Loads `cv.md`, `article-digest.md`, `config/profile.yml`, `modes/_profile.md` as sources of truth. Memory integration adds `wiki/` files to this list.
- `modes/_profile.md` — User customization file. `wiki/profile/preferences.md` complements but never replaces it.
- `doctor.mjs` — Prerequisites checker. Must be extended to validate Python, pip, and core `memory/` dependencies.
- `test-all.mjs` — 63+ check test suite. New Python subprocess smoke tests attach here.
- `data/applications.md` — Existing application tracker. L3 SQLite does not replace it; it mirrors activity metadata for dedup queries.
- `batch/` — Headless workers invoke `claude -p` without Playwright. L3 writes from batch mode use Python subprocess calls that are safe in headless pipe mode.
- `flake.nix` — Nix devshell with Node.js + Playwright only. No Python packages; memory layer uses system Python.

### External References

- ChromaDB: local embedded mode, no server required — `chromadb>=0.4` with `PersistentClient(path=".chroma")`
- sentence-transformers: `all-MiniLM-L6-v2` — fast (384-dim), strong for semantic technical text, no API calls
- pdfplumber: more reliable text extraction than PyMuPDF for structured PDFs (tables, columns)
- Click: preferred CLI framework over argparse for subcommand trees invoked by Node.js subprocess
- Claude API: `claude-sonnet-4-6` for wiki generation; structured output via `<wiki_entry>` XML tags in prompt to enforce schema
- SQLite: Python stdlib `sqlite3` — no ORM needed for three-table ledger schema

## Key Technical Decisions

- **Python `memory/` package, not Node.js extension:** The spec's technology choices (ChromaDB, sentence-transformers, pdfplumber) are all Python-native. Adding them to Node.js would require fragile WASM ports. The Python module is invoked via `child_process.execFileSync` from `.mjs` scripts and returns JSON on stdout. (see origin: docs/career_ops_spec_v1.1.docx §10)
- **Click CLI with JSON stdout for structured data:** Node.js callers need machine-readable output. All `memory` CLI commands that return data print JSON to stdout; human-readable output goes to stderr. This allows `mjs` scripts to `JSON.parse(stdout)` safely.
- **Single `pyproject.toml` + `requirements.txt`:** `pyproject.toml` defines the package; `requirements.txt` (pinned exact versions) is the lockfile for reproducible installs. No virtual env is enforced — user manages their own environment consistent with the project's existing philosophy (no `.venv` committed).
- **ChromaDB collections: one per content type:** Separate collections for `skills`, `star_stories`, and `preferences` prevent cross-type noise in semantic search. Metadata filtering by `domain` and `seniority` narrows results further. (see origin: docs/career_ops_spec_v1.1.docx §5.4)
- **Hash store at `wiki/meta/.hashes.json`:** SHA-256 hashes of all raw/ files are stored here. On each pipeline run, changed hashes trigger regeneration of affected wiki sections. If a wiki file's stored hash doesn't match its content hash, a "manual edit detected" warning is emitted.
- **Review gate as interactive terminal CLI:** The review gate (`memory review`) presents colored diffs in the terminal — green for new content, amber for changes, red for conflicts. Users approve/reject/edit individual chunks. This is the only interactive command; all others are scriptable.
- **L3 writes are fire-and-forget from mjs scripts:** After a `deep` or `pdf` or `apply` mode completes, the `.mjs` script (or mode instruction) calls `python -m memory ledger record --event research --company "Acme"` as a non-blocking subprocess. Failure is logged but does not break the career-ops flow.
- **wiki/ is gitignored by default:** The wiki is a derived artifact (like `output/`). Users who want version control of their wiki are encouraged to `git init` inside `wiki/` separately, or remove it from `.gitignore`. raw/ should be committed.
- **`sentence-transformers` model: `all-MiniLM-L6-v2` over spec-recommended `BAAI/bge-small-en-v1.5`:** The spec (§8.1) recommends `BAAI/bge-small-en-v1.5` for technical vocabulary precision. `all-MiniLM-L6-v2` is chosen instead for three reasons: (1) it is pre-cached by most sentence-transformers installs, reducing first-run download friction; (2) it has the largest community benchmark coverage, making future model evaluation easier; (3) at 384 dimensions vs bge-small's 384, quality is comparable for general technical English. If a user evaluates highly specialized domain text (firmware or industrial control vocabulary) and finds retrieval quality insufficient, swapping the model is a one-line config change — see `memory/config.py` `EMBED_MODEL`. The model (~90MB) is downloaded automatically on first `memory embed` invocation. A `memory setup` command handles this explicitly.

## Open Questions

### Resolved During Planning

- **How does the LLM extract the domain signal for Phase 2 memory search?** `_shared.md` must include an explicit extraction instruction: condense JD tech requirements into a 3–8 word query string, then invoke the `memory search` subprocess with that string. Without this instruction, the LLM has no guidance on query construction. (see Unit 7 Approach)
- **What keyword set drives `identify_domain()`, and what happens on zero-match?** Keywords are defined in a hardcoded `DOMAIN_KEYWORDS` dict in `ingest.py`, seeded from the domain names in spec §2.1. Zero-match returns `["general"]` — never an empty list. Multi-domain files return all matching domain names. (see Unit 3 Approach)
- **How does the 90-day staleness check get its timestamp data?** `.hashes.json` entries are extended to store a `last_seen` ISO-8601 timestamp alongside the hash. Timestamps are written on every pipeline run. File mtime is not used. (see Unit 4 Approach)
- **Which diff algorithm does Step 2 use?** Structural section comparison (parse both texts into `{heading, body}` blocks using the spec §4.2 schema, classify by presence and 10% body-change threshold). This avoids LLM diff cost and format-mismatch noise. (see Unit 5 Approach)
- **Where is the `memory wiki status` subcommand registered?** A `wiki` Click group is added to `cli.py` in Unit 1, with `status` as its subcommand. Unit 4 implements the logic. (see Unit 1 Approach)
- **Which Python executable should be used (`python` vs `python3`)?** `config.py` resolves at import time using `shutil.which`, trying `python3` first. The resolved name is exposed as `PYTHON_EXECUTABLE`. `doctor.mjs` and all `.mjs` IPC calls use this resolved name. (see Unit 1 Approach, Unit 8 Approach)
- **Where is the `tests/` directory scaffold created?** Unit 1 creates `tests/__init__.py` and `tests/conftest.py` with shared fixtures. Later units add test files into this directory. (see Unit 1 Files)
- **What scope does standalone `memory lint` cover?** Two modes via `--mode intra|cross`. `intra` (default) checks wiki files against each other. `cross` checks wiki files against raw/ source files. Both modes exit non-zero on violations and make no writes. (see Unit 5 Approach)
- **When should orphaned `.tmp` files be cleaned up?** At pipeline startup (Step 0), not at teardown. This prevents stale `.tmp` files from persisting between a crash and the next `memory embed` or `memory search` call. (see Unit 5 Approach)
- **Are token budget constants defined in Unit 1?** Yes — `WIKI_CONTEXT_PER_FILE_TOKENS` (default 4000) and `WIKI_CONTEXT_TOTAL_TOKENS` (default 8000) are now listed in `config.py` in Unit 1. (see Unit 1 Approach)

- **Should L3 SQLite replace `data/applications.md`?** No. The markdown tracker is the user-visible source of truth for application state. L3 is a thin metadata mirror for dedup queries only — it does not store scores, reports, or statuses. (see origin: docs/career_ops_spec_v1.1.docx §6)
- **Where does `.chroma/` live?** At the project root (`.chroma/`), gitignored. Same pattern as `output/` and `batch/logs/`.
- **Does `wiki/` go in the data contract user layer or system layer?** User layer. It is generated from the user's own raw/ content and must never be overwritten by `update-system.mjs`. Add to `DATA_CONTRACT.md`.
- **How does the review gate handle non-interactive batch mode?** When `CAREER_OPS_BATCH=1` env var is set, the review gate writes proposed changes to `wiki/meta/pending_review.md` and exits with code 2. The user resolves the review in their next interactive session.

### Deferred to Implementation

- **Exact ChromaDB collection schema versioning:** How to handle breaking schema changes between versions of the memory module will be determined once the first collection is live.
- **Embedding re-index performance on large wikis:** Whether to re-embed only changed files or all files on each commit will depend on observed performance with real wiki sizes.
- **Claude API prompt tuning for wiki generation:** The exact XML schema and few-shot examples for structured wiki generation will be refined during implementation testing.
- **L3 bootstrapping from existing `data/applications.md`:** Users who have been running Career-Ops before installing the memory layer have populated application history in `data/applications.md`. When the memory layer is first installed, `data/memory.db` starts empty — the system will re-research companies it has already evaluated. A `memory ledger import --from data/applications.md` command (parsing the TSV tracker table to extract company names, dates, and status) would pre-populate L3 and prevent redundant research. This is not in v1 scope because (a) it requires a markdown table parser that duplicates some of `merge-tracker.mjs`'s logic; (b) the deduplication benefit is marginal until the user has multiple `deep` research sessions. Implement in v1.1. The import command should be idempotent (ON CONFLICT IGNORE) so it can be re-run safely.

## High-Level Technical Design

> *This illustrates the intended approach and is directional guidance for review, not implementation specification. The implementing agent should treat it as context, not code to reproduce.*

### Data Flow

```
┌───────────────────────────────────────────────────────────────────┐
│                         USER ACTIONS                              │
│   Adds files to raw/          Evaluates JD       Generates PDF   │
└───────────┬────────────────────────┬────────────────────┬─────────┘
            │                        │                    │
            ▼                        ▼                    ▼
┌─────────────────────┐    ┌─────────────────┐   ┌───────────────────┐
│  memory pipeline    │    │  SKILL.md modes │   │  memory ledger    │
│  (Python CLI)       │    │  (career-ops)   │   │  (Python CLI)     │
│  Ingest→Diff→       │    │                 │   │  record event     │
│  Generate→Lint→     │    │  loads wiki/    │   │  to L3 SQLite     │
│  Review Gate→Commit │    │  context        │   └───────────────────┘
└────────┬────────────┘    └────────┬────────┘
         │                          │
         ▼                          │
┌─────────────────────┐             │
│  L0  raw/           │             │
│  (user-authored)    │──source──►  │
└─────────────────────┘             │
         │ commit approved          │
         ▼                          │
┌─────────────────────┐             │
│  L1  wiki/          │◄────────────┘
│  (markdown, LLM-    │  injected into
│   generated,        │  evaluation context
│   user-approved)    │
└────────┬────────────┘
         │ re-embed on commit
         ▼
┌─────────────────────┐
│  L2  .chroma/       │
│  ChromaDB skills +  │◄── semantic_search() called
│  STAR story index   │    by pdf/oferta modes
└─────────────────────┘
```

### Python Module Structure

```
memory/
  __init__.py
  cli.py           # Click root: setup, pipeline, review, embed, search, ledger, lint
  config.py        # All config values from env vars with defaults (CLAUDE_MODEL, CHROMA_PATH, etc.)
  ingest.py        # Raw/ text extraction: PDF, DOCX, JSON, MD, TXT
  pipeline.py      # L0→L1 generation: diff, LLM call, lint, commit (staged atomic writes)
  lint.py          # Contradiction detection: metric conflicts, timeline overlaps
  review_gate.py   # run_review(diffs, resolver=None): interactive terminal or test-mode resolver
  wiki.py          # Wiki file I/O, hash tracking, freshness warnings, token budget guard
  embedder.py      # sentence-transformers + ChromaDB collection management
  search.py        # Semantic query API (type/domain/seniority/source-file filters)
  ledger.py        # SQLite L3: companies, applications, search_sessions
```

### Node.js ↔ Python IPC Pattern

```
// In an .mjs script or mode instruction:
const result = JSON.parse(
  execFileSync("python", ["-m", "memory", "search",
    "--query", jobRequirement,
    "--type", "skill",
    "--domain", "embedded",
    "--top-k", "8"
  ]).toString()
);
// result: [{ text, metadata, score }, ...]
```

## Implementation Units

```mermaid
graph TB
  U1[Unit 1: Python Package Scaffold] --> U2
  U1 --> U3
  U2[Unit 2: L3 SQLite Ledger] --> U7
  U3[Unit 3: L0 raw/ Structure + Ingest] --> U4
  U4[Unit 4: L1 Wiki Scaffold + Hash Tracking] --> U5
  U5[Unit 5: L0→L1 Generation Pipeline] --> U6
  U6[Unit 6: L2 ChromaDB Semantic Index] --> U7
  U7[Unit 7: Career-Ops Integration] --> U8
  U8[Unit 8: Tests + doctor.mjs Updates]
```

---

- [x] **Unit 1: Python Package Scaffold**

**Goal:** Establish the `memory/` Python package with Click CLI entrypoint, dependency manifest, and install instructions. No logic yet — just the skeleton that all other units build on.

**Requirements:** R6 (no cloud), R8 (data contract preserved)

**Dependencies:** None

**Files:**
- Create: `memory/__init__.py`
- Create: `memory/cli.py`
- Create: `memory/config.py`
- Create: `pyproject.toml`
- Create: `requirements.txt`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py` (shared pytest fixtures: `tmp_raw_dir`, `tmp_wiki_dir`, `tmp_db_path`, `mock_hash_store`)
- Modify: `.gitignore` (add `.chroma/`, `memory/__pycache__/`, `*.egg-info/`)
- Modify: `DATA_CONTRACT.md` (add `raw/` and `wiki/` to user layer; add `.chroma/` as derived/gitignored)

**Approach:**
- `pyproject.toml` uses `[project]` table with `requires-python = ">=3.11"` and dependency list: `anthropic`, `chromadb>=0.4`, `sentence-transformers`, `pdfplumber`, `python-docx`, `click>=8`, `rich`
- `requirements.txt` pins exact versions (generated via `pip freeze` after install)
- `memory/config.py` is the single source of truth for all configuration values. It reads from environment variables with sensible defaults:
  - `CLAUDE_MODEL` → default `claude-sonnet-4-6`
  - `CHROMA_PATH` → default `.chroma`
  - `EMBED_MODEL` → default `all-MiniLM-L6-v2`
  - `MEMORY_DB_PATH` → default `data/memory.db`
  - `CAREER_OPS_BATCH` → default `""` (falsy = interactive mode)
  - `MEMORY_SKIP_EMBED` → default `""` (falsy = embed runs)
  - `WIKI_CONTEXT_PER_FILE_TOKENS` → default `4000`
  - `WIKI_CONTEXT_TOTAL_TOKENS` → default `8000`
  - `PYTHON_EXECUTABLE` → resolved at import time: try `python3` first (via `shutil.which`), fall back to `python`; raise `RuntimeError` at import if neither resolves to Python ≥ 3.11. All Node.js subprocess calls and `doctor.mjs` read this constant from the CLI (`python -m memory config --key PYTHON_EXECUTABLE`) rather than hardcoding `"python"`.
  - All other units import constants from `memory.config` — never hardcode these values elsewhere.
- `memory/cli.py` defines the Click group `memory` with placeholder subcommands: `setup`, `pipeline`, `review`, `embed`, `search`, `ledger`, `lint`; also registers a `wiki` Click group with subcommand `status` (see Unit 4)
- `memory setup` downloads the sentence-transformers model and initializes ChromaDB collections
- Install: `pip install -e .` from repo root

**Test scenarios:**
- Happy path: `python -m memory --help` exits 0 and lists all subcommands including `lint` and the `wiki` group
- Happy path: `python -m memory setup` completes without errors on clean install
- Happy path: `config.CLAUDE_MODEL` returns `claude-sonnet-4-6` by default; returns override value when `CLAUDE_MODEL` env var is set
- Happy path: `config.CHROMA_PATH` returns `.chroma` by default; returns override value when `CHROMA_PATH` env var is set
- Happy path: `config.WIKI_CONTEXT_PER_FILE_TOKENS` returns `4000` by default
- Happy path: `config.WIKI_CONTEXT_TOTAL_TOKENS` returns `8000` by default
- Happy path: `config.PYTHON_EXECUTABLE` returns the string `"python3"` on a system where `python3` resolves to ≥3.11
- Error path: importing `memory.config` on a system with no Python 3.11+ executable raises `RuntimeError` with a clear message listing both names tried
- Test expectation: conftest.py fixtures are verified separately as test utilities; no behavioral tests here — behavioral tests live in later units

**Verification:**
- `python -m memory --help` shows all subcommands
- `pyproject.toml` and `requirements.txt` exist at repo root
- `.gitignore` excludes `.chroma/` and `memory/__pycache__/`

---

- [x] **Unit 2: L3 SQLite Ledger**

**Goal:** Implement the activity ledger (`memory/ledger.py`) with the three-table schema from spec §6.1, plus the `should_research()` deduplication query and CLI commands for recording events and querying state.

**Requirements:** R4

**Dependencies:** Unit 1

**Files:**
- Create: `memory/ledger.py`
- Modify: `memory/cli.py` (wire `ledger` subcommands)
- Create: `tests/test_ledger.py`

**Approach:**
- Database lives at `data/memory.db` (user layer, gitignored)
- Schema: `companies`, `applications`, `search_sessions` as specified in §6.1
- `ledger.py` exposes: `init_db()`, `record_company(name, url)`, `record_application(company_id, role, ...)`, `record_session(query, count)`, `should_research(name, max_age_days=30)`
- CLI commands: `memory ledger record --event research|application|session --company NAME [--url URL] [--role TITLE]`; `memory ledger query --company NAME` → JSON stdout
- All structured return values go to stdout as JSON; human-readable status lines go to stderr
- `ON CONFLICT` upsert pattern for `researched_at` as shown in spec §6.2

**Patterns to follow:**
- `data/` directory for user-layer data files (`data/memory.db` follows the same convention as `data/applications.md`)

**Test scenarios:**
- Happy path: `record_company("Acme", "acme.com")` inserts a row; `should_research("Acme")` returns False immediately after
- Edge case: `should_research("Acme", max_age_days=0)` returns True immediately
- Edge case: `should_research("Unknown Corp")` returns True when company has no record
- Happy path: calling `record_company` twice for the same name updates `researched_at` (upsert, no duplicate row)
- Happy path: `record_session(query="senior engineer remote", count=12)` inserts a search_sessions row
- Error path: `ledger record` with missing `--company` flag exits non-zero with clear error message to stderr

**Verification:**
- `tests/test_ledger.py` passes with pytest
- `python -m memory ledger query --company Acme` returns valid JSON
- `data/memory.db` is created on first `init_db()` call; existing db is not recreated

---

- [x] **Unit 3: L0 raw/ Directory Structure + Ingestion**

**Goal:** Scaffold the `raw/` directory with the five subdirectories from spec §2.1, document user responsibilities in `raw/README.md` (the primary L0 user-facing documentation), and implement `memory/ingest.py` for text extraction from all supported formats (PDF, DOCX, JSON, MD, TXT).

**Requirements:** R1, R6

**Dependencies:** Unit 1

**Files:**
- Create: `raw/README.md`
- Create: `raw/resume/.gitkeep`
- Create: `raw/projects/.gitkeep`
- Create: `raw/jobs/.gitkeep`
- Create: `raw/notes/.gitkeep`
- Create: `raw/certifications/.gitkeep`
- Create: `memory/ingest.py`
- Modify: `.gitignore` (raw/ files are committed; ensure no accidental exclusion of PDF/DOCX)
- Modify: `DATA_CONTRACT.md` (document raw/ user responsibilities)

**Approach:**
- `raw/README.md` contains the user responsibilities from spec §2.3 — concise, no schema required
- `ingest.py` exposes `extract_text(path: Path) -> str` dispatching by file extension: `.pdf` → pdfplumber, `.docx` → python-docx, `.json` → stdlib json with field flattening, `.md`/`.txt` → plain read
- `identify_domain(text: str) -> list[str]` uses keyword matching against a hardcoded keyword map derived from `wiki/domains/` filenames. The map is defined in `ingest.py` as a module-level constant `DOMAIN_KEYWORDS: dict[str, list[str]]` where each key is a domain name (e.g., `"embedded"`) and the value is a list of keywords (e.g., `["RTOS", "firmware", "ARM", "Cortex", "FreeRTOS"]`). Implementers should seed the map with at minimum the domains from spec §2.1; it can be extended without changing the function signature.
  - **Multi-domain:** Returns all domains whose keyword lists have at least one match — a file can legitimately return `["embedded", "iot"]`.
  - **Zero-match fallback:** Returns `["general"]` (never an empty list). The `general` domain maps to `wiki/domains/general.md`, which catches all content that doesn't fit a specific domain. This prevents silent routing failures.
  - **Case-insensitive matching:** All keyword comparisons are case-insensitive.
- No LLM calls in `ingest.py` — pure text extraction

**Patterns to follow:**
- `liveness-core.mjs` pattern: pure logic module with no side effects, imported by higher-level modules

**Test scenarios:**
- Happy path: `extract_text(Path("raw/resume/test.md"))` returns the file's text content
- Happy path: `extract_text` on a minimal PDF returns non-empty string
- Happy path: `extract_text` on a `.docx` with paragraphs returns joined text
- Happy path: `extract_text` on a LinkedIn `.json` export returns flattened field values
- Error path: `extract_text` on an unsupported extension raises `ValueError` with the extension name
- Edge case: empty PDF (0 pages) returns empty string without raising
- Happy path (`identify_domain`): text containing "RTOS" and "firmware" returns `["embedded"]`
- Happy path (`identify_domain`): text containing "RTOS" and "MQTT" and "ESP32" returns `["embedded", "iot"]` (multi-domain)
- Edge case (`identify_domain`): text with no matching keywords returns `["general"]` — never an empty list
- Edge case (`identify_domain`): keyword matching is case-insensitive ("rtos" matches the "embedded" domain)

**Verification:**
- `tests/test_ingest.py` passes with all format fixtures
- `memory ingest --file raw/projects/sample.md` prints extracted text to stdout
- No calls to external APIs or services

---

- [x] **Unit 4: L1 Wiki Scaffold + Hash Tracking**

**Goal:** Create the `wiki/` directory structure from spec §4.1, implement `memory/wiki.py` for hash-based file tracking and freshness warnings, and initialize `wiki/meta/generation_log.md` and `wiki/meta/.hashes.json`.

**Requirements:** R2 (hash-based freshness), R8 (data contract)

**Dependencies:** Unit 3

**Files:**
- Create: `wiki/domains/.gitkeep`
- Create: `wiki/profile/.gitkeep`
- Create: `wiki/stories/.gitkeep`
- Create: `wiki/meta/generation_log.md`
- Create: `wiki/meta/.hashes.json` (initial empty `{}`)
- Create: `wiki/README.md`
- Create: `memory/wiki.py`
- Modify: `.gitignore` (add `wiki/` — derived artifact)

**Approach:**
- `wiki.py` exposes: `compute_hash(path: Path) -> str` (SHA-256), `load_hashes() -> dict`, `save_hashes(hashes: dict)`, `get_stale_raw_files() -> list[Path]` (raw/ files whose hashes differ from stored), `get_manually_edited_wiki_files() -> list[Path]` (wiki files whose content hash differs from last-generated hash)
- **Staleness timestamp mechanism:** `.hashes.json` entries are extended to include a `last_seen` ISO-8601 timestamp alongside the hash: `{"raw/projects/foo.md": {"hash": "abc123", "last_seen": "2026-01-15T09:30:00Z"}}`. On every pipeline run, `save_hashes()` writes the current UTC timestamp for each processed file. `get_stale_raw_files()` uses the `last_seen` field (not file mtime) to compute the 90-day freshness window. This approach keeps all tracking state in the single existing `.hashes.json` file — no additional file required.
- **`memory wiki status` subcommand:** `cli.py` registers a `wiki` Click group (alongside `ledger`, `lint`, etc.) with a `status` subcommand. `memory wiki status` calls `wiki.py` to report: stale raw/ files (hash-changed since last pipeline run), manually edited wiki files (hash-mismatch), per-domain last_seen dates, and domains with no raw/ update in 90+ days. Output goes to stdout as human-readable text (not JSON — this is an interactive command); a `--json` flag emits machine-readable output.
- Freshness warnings follow spec §4.5: 90-day prompt if no raw/ addition in a domain (based on `last_seen` in `.hashes.json`), hash-mismatch warning on manually edited wiki files
- `generation_log.md` is append-only markdown — each pipeline run appends a row: `| YYYY-MM-DD HH:MM | source_file | wiki_files_affected | approved/rejected |`
- `wiki/README.md` explains that wiki files are generated — do not edit directly; use `memory pipeline` to regenerate from raw/

**Test scenarios:**
- Happy path: `compute_hash` returns the same value for the same file content, different value after edit
- Happy path: `get_stale_raw_files()` returns files in raw/ whose SHA-256 differs from `.hashes.json`
- Edge case: `get_stale_raw_files()` returns all raw/ files when `.hashes.json` is empty
- Happy path: `get_manually_edited_wiki_files()` detects when a wiki file's current hash differs from the stored generated-hash
- Happy path: `save_hashes` persists across process restarts (loads correctly on next call)
- Happy path: `save_hashes` writes a `last_seen` ISO-8601 timestamp for each entry; loading the same hashes file returns the stored timestamp unchanged
- Edge case: a raw/ file with `last_seen` older than 90 days is returned in the staleness report from `memory wiki status`
- Happy path: a raw/ file added today is NOT flagged as stale in `memory wiki status`
- Happy path: `memory wiki status --json` exits 0 and returns valid JSON with `stale_files`, `edited_wiki_files`, and `domain_freshness` keys

**Verification:**
- `wiki/` directory exists with correct subdirectory structure
- `memory wiki status` command outputs freshness summary: stale raw/ files, manually edited wiki files, last generation date
- No wiki files are created yet (they are generated by Unit 5)

---

- [x] **Unit 5: L0→L1 Wiki Generation Pipeline**

**Goal:** Implement the six-step generation pipeline from spec §3.2: Ingest → Diff → Generate (Claude API) → Lint → Review Gate → Commit. This is the most complex unit and the core of the L1 layer.

**Requirements:** R1, R2, R3 (metrics verbatim), R6 (no cloud except Claude API)

**Dependencies:** Units 3, 4

**Files:**
- Create: `memory/pipeline.py` (orchestrates all six steps)
- Create: `memory/lint.py` (contradiction detection: metric conflicts, timeline overlaps, paraphrase drift)
- Create: `memory/review_gate.py` (interactive terminal diff with approve/reject/edit per chunk; accepts optional `resolver` argument for testability)
- Modify: `memory/cli.py` (wire `memory pipeline [--file PATH] [--force]`, `memory review`, and standalone `memory lint`)
- Create: `tests/test_lint.py`
- Create: `tests/test_pipeline.py`
- Create: `tests/test_review_gate.py`

**Approach:**
- **Step 1 (Ingest):** Call `ingest.extract_text()` on changed raw/ files. Tag with domain(s) via `ingest.identify_domain()`.
- **Step 2 (Diff) — structural section comparison:** Compare the heading structure of extracted text against the heading structure of the target wiki file. The wiki schema from spec §4.2 defines the canonical section headings (e.g., `## Skills`, `## STAR Stories`, `## Use When`). The diff algorithm: (1) parse both the extracted text and the existing wiki file into `{heading, body}` blocks using a simple markdown heading parser; (2) for each spec-defined section heading, classify as `"new"` (heading absent from wiki), `"change"` (heading present but body differs by >10% character distance), or `"same"` (present and body within threshold); (3) for body text present in the extracted content but absent from any wiki heading, emit an `"absent"` diff object. This produces structured diff objects: `{type: "new"|"change"|"absent"|"same", source_file, wiki_file, heading, before, after}`. This approach avoids LLM diff cost (no extra API call per file) and sidesteps format-mismatch noise by operating on headings rather than raw text. The 10% change threshold prevents cosmetic whitespace noise from triggering regeneration.
- **Step 3 (Generate):** Call Claude API (model from `config.CLAUDE_MODEL`) with a structured prompt. The prompt enforces: wiki schema (headings from spec §4.2), verbatim metric extraction (hard instruction: "copy numbers exactly as they appear"), STAR story structure (spec §4.3), `Use When` field synthesis. Wrap output in `<wiki_entry>` tags to extract structured result.
- **preferences.md special handling:** `wiki/profile/preferences.md` is treated differently from domain files in Step 3. It follows a three-step sub-flow: (a) LLM generates a draft synthesized from all raw/resume and raw/notes content; (b) the review gate presents it as a single chunk with an explicit "This file is partly LLM-generated, partly yours to fill in — approve and then edit directly" message; (c) after approval, any `TODO:` or `FILL IN:` placeholders left by the LLM are surfaced as a summary list so the user knows what to complete. Subsequent pipeline runs on this file detect manual edits (hash mismatch) and prompt the user before overwriting — they are never silently regenerated.
- **Step 4 (Lint):** `lint.py` checks proposed changes for: metric conflicts across raw/ files, timeline overlaps in experience, paraphrase drift (wiki says "significantly faster" but raw/ says "40%"). Lint violations become `{type: "conflict", ...}` objects held for the review gate. Non-blocking warnings are emitted for stylistic drift.
- **Standalone lint command:** `memory lint` (added to `cli.py`) calls `lint.py` directly without triggering ingestion or generation. It supports two distinct modes via `--mode`:
  - `--mode intra` (default): checks wiki files against each other for internal contradictions — metric conflicts across `wiki/domains/` files, timeline overlaps between `wiki/stories/` files. Does not read `raw/`. Use when you've manually edited wiki files and want to verify consistency.
  - `--mode cross`: checks wiki files against their corresponding `raw/` source files for cross-layer consistency — verifies that metrics and claims in wiki files are traceable to raw/ content. Uses the same metric-extraction logic as the pipeline lint step (Step 4). This is the more expensive mode: it reads and re-extracts all raw/ files relevant to the wiki sections being checked.
  - Both modes exit non-zero when violations are found. Both print violations to stdout as structured text (JSON with `--json` flag) and emit no wiki writes.
- **Step 5 (Review Gate — testable interface):** `review_gate.py` exposes `run_review(diff_objects, resolver=None)`. When `resolver` is `None`, it runs the interactive terminal flow using `rich` (green=new, amber=change, red=conflict; user approves/rejects/edits per chunk). When `resolver` is provided (a callable), it calls `resolver(diff_objects)` and returns the result directly — this is the test seam. Batch mode (`config.CAREER_OPS_BATCH` truthy): write pending review to `wiki/meta/pending_review.md` and exit code 2 without entering the interactive flow.
- **Step 0 (Pipeline startup — cleanup first):** Before any ingestion begins, the pipeline scans `wiki/` recursively for any `*.tmp` files and deletes them. This runs at startup, not at teardown, so orphaned temp files from a previous crash are always cleaned before `memory embed --changed` or `memory search` could read stale state. Log deleted temp files to stderr.
- **Step 6 (Commit — staged atomic write):** To prevent partial-write corruption, commits use a staged pattern: (1) write all approved chunks to temp files (`wiki/<path>.tmp`); (2) verify all temp files are written successfully; (3) atomically rename each temp file to its final path; (4) only after all renames succeed, update `wiki/meta/.hashes.json` with new raw/ file hashes AND new wiki content hashes; (5) append run to `generation_log.md`; (6) trigger L2 re-index for affected wiki files. If the process crashes between steps 1–3, `.hashes.json` still reflects the pre-commit state — a safe re-run will reprocess the same raw/ files (orphaned `.tmp` files are removed by Step 0 at next startup).
- `memory pipeline` with no args processes all stale raw/ files. `--file PATH` processes one file.

**Patterns to follow:**
- `update-system.mjs` pattern: safe staged operation (check → generate → user approval → apply), never destructive without explicit user confirmation
- LLM generation hard constraints from spec §3.3 must be reflected in the system prompt given to Claude API

**Test scenarios (lint.py):**
- Happy path: no contradictions in clean raw/ → `lint()` returns empty violations list
- Error path: two raw/ files claim different percentages for the same project metric → `lint()` returns a conflict object with both source files named
- Error path: job dates overlap between raw/ files → timeline conflict object returned
- Edge case: existing wiki entry uses vague language ("significantly") where raw/ has a number → paraphrase drift violation returned

**Test scenarios (review_gate.py):**
- Happy path (resolver=approve_all): `run_review(diff_objects, resolver=lambda d: [approve(x) for x in d])` returns all diffs with `approved=True`; no terminal interaction occurs
- Happy path (resolver=reject_all): `run_review(diff_objects, resolver=lambda d: [reject(x) for x in d])` returns all diffs with `approved=False`; no terminal interaction occurs
- Integration: after `run_review` returns all-approved, commit step writes wiki files and rejects are absent
- Integration: after `run_review` returns all-rejected, no wiki files modified and hashes unchanged
- Edge case: `resolver` raises an exception → `run_review` propagates the exception without writing any files
- Happy path (batch mode): when `config.CAREER_OPS_BATCH` is truthy, `run_review` writes `wiki/meta/pending_review.md` and exits with code 2 without calling resolver

**Test scenarios (pipeline.py, integration):**
- Happy path: adding a new `.md` file to raw/ with a project description → pipeline generates a new STAR story and domain skill statement, both appear in review gate
- Happy path: user approves all changes (via resolver) → wiki files are written, hashes updated, generation_log appended
- Happy path: user rejects all changes (via resolver) → no wiki files modified, hashes not updated
- Error path: Claude API returns malformed XML → pipeline logs error to stderr and exits non-zero; no partial wiki writes; no `.tmp` files remain
- Error path (staged commit): simulating crash after temp files written but before rename → re-running pipeline is safe and re-processes the same source files (`.hashes.json` unchanged)
- Happy path (startup cleanup): orphaned `wiki/domains/foo.md.tmp` present from a prior crashed run → pipeline startup deletes it before proceeding; no error raised

**Test scenarios (standalone lint):**
- Happy path: `memory lint` (default `--mode intra`) with no contradictions in current wiki/ → exits 0 with "No contradictions found" to stdout
- Error path: `memory lint --mode intra` with two wiki/domains/ files claiming different values for the same metric → exits non-zero with conflict details naming both files; does NOT read raw/ or trigger generation
- Happy path: `memory lint --mode cross` with wiki metrics matching raw/ content → exits 0
- Error path: `memory lint --mode cross` with a wiki metric that has no traceable source in raw/ → exits non-zero with cross-layer violation; does NOT trigger any commit
- Edge case: `memory lint --json` emits violations as a JSON array (works for both modes)

**Verification:**
- `memory pipeline --file raw/projects/sample.md` completes the full six steps on a test fixture
- After approval, the corresponding wiki file exists in `wiki/stories/` or `wiki/domains/`
- `wiki/meta/.hashes.json` is updated with the new raw/ file hash
- `wiki/meta/generation_log.md` has a new row

---

- [x] **Unit 6: L2 ChromaDB Semantic Index**

**Goal:** Implement `memory/embedder.py` for skill statement and STAR story embedding, and `memory/search.py` for the semantic query API. Sync triggers on L1 commit.

**Requirements:** R3

**Dependencies:** Units 4, 5 (wiki files must exist to embed)

**Files:**
- Create: `memory/embedder.py`
- Create: `memory/search.py`
- Modify: `memory/cli.py` (wire `memory embed [--changed]` and `memory search --query TEXT --type skill|star_story`)
- Create: `tests/test_search.py`

**Approach:**
- `embedder.py`: Initialize `chromadb.PersistentClient(path=config.CHROMA_PATH)` with three collections: `skills`, `star_stories`, `preferences`. Use `config.EMBED_MODEL` (default `all-MiniLM-L6-v2`) via `chromadb.utils.embedding_functions.SentenceTransformerEmbeddingFunction`. Never hardcode the path or model name.
- Skill statement extraction: parse domain wiki files (`wiki/domains/*.md`) into discrete sentences tagged with tech, domain, seniority. Each sentence becomes one embedding.
- STAR story extraction: parse `wiki/stories/*.md`, compress to `{problem}. {result_metrics}. Use when: {use_when}` for the embedding text. Store `source_file` in metadata as pointer back to full L1 file.
- `embedder.embed_wiki_file(path)`: re-embeds a single wiki file. Called by pipeline commit step.
- `embedder.rebuild_all()`: clears and rebuilds all collections from current wiki/ state.
- `search.py`: `query(text, type, domain=None, seniority=None, top_k=8) -> list[dict]` — returns `[{text, metadata, distance}]` as JSON-serializable objects.
- `memory embed --changed` re-embeds only wiki files whose hash differs from the stored embedding hash (tracked in `.hashes.json` under an `embedded` key).

**Patterns to follow:**
- Metadata taxonomy from spec §5.4: `type`, `domain`, `source`, `seniority`, `tech`, `source_file`, `result_metrics`, `updated`

**Test scenarios:**
- Happy path: after embedding a domain wiki file, `query("memory optimization embedded systems", type="skill", domain="embedded")` returns non-empty results
- Happy path: after embedding a STAR story, `query("tell me about improving performance", type="star_story")` returns the story with `source_file` in metadata
- Edge case: query on empty collections returns empty list without error
- Integration: after pipeline commits a new wiki file, `memory embed --changed` picks it up and it becomes queryable

**Verification:**
- `.chroma/` directory exists after `memory embed` runs
- `memory search --query "RTOS firmware" --type skill` returns JSON array
- Re-running `memory embed --changed` on unchanged wiki is a no-op (no redundant re-embedding)

---

- [ ] **Unit 7: Career-Ops Skill Integration**

**Goal:** Wire the memory layer into the Career-Ops skill. Three integration points: (1) inject relevant L1 wiki context into evaluation modes, (2) add L3 ledger writes after research/application events, (3) add a `memory` CLI mode to `SKILL.md` for wiki management.

**Requirements:** R7, R8

**Dependencies:** Units 2, 5, 6

**Files:**
- Modify: `.claude/skills/career-ops/SKILL.md` (add `memory` mode routing; add wiki context loading to relevant modes)
- Create: `modes/memory.md` (new skill mode for wiki management UX)
- Modify: `modes/_shared.md` (add wiki context sources to "Sources of Truth" table; add memory query instructions for `oferta` and `pdf` modes)
- Modify: `DATA_CONTRACT.md` (add `raw/`, `wiki/`, `data/memory.db` to user layer documentation)

**Approach:**
- **Wiki context injection — two-phase model:** The injection solves the chicken-and-egg problem (the job domain isn't known when `_shared.md` loads) using two distinct phases:
  - **Phase 1 (context load time):** Load `wiki/profile/preferences.md` wholesale (if it exists) and apply the token budget guard below. This is safe to do before reading the JD because preferences never change per-posting.
  - **Phase 2 (post-JD parse, pre-evaluation):** After the JD text has been read, the mode instruction in `_shared.md` must direct the LLM to extract a compact domain signal before calling the search subprocess. The instruction reads: *"Before evaluating, identify the primary technical domain of this role. Condense the JD's core technical requirements into a 3–8 word query string (e.g., 'embedded RTOS firmware ARM Cortex' or 'backend Node.js distributed systems Kubernetes'). Then run: `python -m memory search --query "<your extracted signal>" --type skill --top-k 5`."* The LLM constructs the query string from JD content already in context — no extra file read is needed. The extraction step is explicit in the mode instruction; without this step, the LLM has no guidance on what signal to pass and will either skip the search or pass the full JD text (which produces low-quality results and may exceed the subprocess argument limit).
  - Affected modes: `auto-pipeline`, `oferta`, `pdf`. The extraction step and subprocess call are added to `modes/_shared.md` in the shared pre-evaluation section, not duplicated in each mode file.
  - The two-phase boundary in each mode is the natural pause after JD text is fetched and before the structured evaluation begins.
- **Wiki context token budget guard:** Each wiki file loaded in Phase 1 or Phase 2 is subject to a budget: `≤4 000 tokens per domain file`, `≤8 000 tokens total wiki context`. Token counting uses a simple heuristic (`len(text) / 4` characters-to-tokens estimate, safe for English prose). If a file exceeds its per-file budget: fall back to semantic search against L2 for that file (`memory search --source-file <path> --top-k 10`) and inject only the top-k results. If the total budget is exceeded: prioritise preferences.md and the closest-matching domain file; drop remaining files. The budget constants are defined in `memory/config.py` (`WIKI_CONTEXT_PER_FILE_TOKENS`, `WIKI_CONTEXT_TOTAL_TOKENS`).
- **L3 ledger writes:** After `deep` mode completes company research, the mode instruction calls `python -m memory ledger record --event research --company "{company_name}" --url "{url}"` as a fire-and-forget subprocess. After `pdf` mode generates a resume, record `--event application`. These calls are non-blocking and failure-tolerant.
- **`memory` mode:** Routes to `modes/memory.md`. Provides a menu for: adding files to raw/, running the generation pipeline, checking wiki status, rebuilding the semantic index.
- **`_shared.md` update:** Add `wiki/profile/preferences.md` (if exists) to the Sources of Truth table with note "overrides nothing in `modes/_profile.md` — supplementary only."

**Execution note:** Integration changes to SKILL.md and `_shared.md` should be made conservatively — the memory context block is optional (check if wiki/ has files before injecting). If wiki/ is empty, the skill behaves exactly as before.

**Test scenarios:**
- Integration: with populated wiki/, running `/career-ops oferta` on a JD injects a Memory Context block derived from Phase 2 semantic search matching the JD's domain keywords
- Integration: `wiki/profile/preferences.md` is loaded in Phase 1 (before JD is parsed) and appears in context before the Phase 2 search results
- Integration: running `/career-ops deep Acme` records a ledger row in `data/memory.db` for Acme
- Happy path: `/career-ops memory` shows the wiki management menu
- Edge case: with empty wiki/ (fresh install, no raw/ files yet), all existing modes work identically to pre-memory behavior — no errors, no empty injection blocks
- Edge case (token budget): when a domain wiki file exceeds `WIKI_CONTEXT_PER_FILE_TOKENS`, the injection falls back to top-k semantic search results for that file rather than wholesale loading; the Memory Context block is still present but sourced from L2
- Edge case (token budget): when total wiki context exceeds `WIKI_CONTEXT_TOTAL_TOKENS`, preferences.md is retained and the excess domain files are dropped; no error is raised

**Verification:**
- `memory` appears in the SKILL.md mode routing table
- `/career-ops memory` shows menu without errors
- With populated wiki, an `oferta` evaluation prompt includes a "Memory Context" section
- L3 ledger row is present in `data/memory.db` after a `deep` mode run

---

- [x] **Unit 8: Tests, doctor.mjs Updates, and Flake Integration**

**Goal:** Extend `doctor.mjs` with Python prerequisites checks, extend `test-all.mjs` with memory module smoke tests, and document the setup process.

**Requirements:** All (quality gate)

**Dependencies:** All previous units

**Files:**
- Modify: `doctor.mjs` (add Python ≥3.11 check, pip install check, `memory setup` verification)
- Modify: `test-all.mjs` (add smoke tests: `python -m memory --help`, `python -m memory ledger --help`, basic import check)
- Modify: `SETUP.md` (add Python prerequisites and `pip install -e .` step)
- Modify: `flake.nix` (optional: add `python3` + `python3Packages.pip` to devShell packages)

**Approach:**
- `doctor.mjs` Python check: try `python3 --version` first, fall back to `python --version`; check that the resolved version is ≥ 3.11. If neither resolves, emit a clear actionable message: "Python 3.11+ not found. Install via pyenv (`pyenv install 3.11`), your system package manager, or python.org." Store the resolved executable name (e.g., `"python3"`) in a local variable for subsequent checks — do not hardcode `"python"` again in the same file.
- `doctor.mjs` package check: use the resolved executable to run `<executable> -m memory --help` — if exits non-zero, display `pip install -e .` reminder.
- All `execFileSync("python", ...)` calls in `.mjs` scripts should use the resolved executable. The resolution logic lives in a small helper in `doctor.mjs` that can also be imported or duplicated in other `.mjs` scripts; the Python module's `config.PYTHON_EXECUTABLE` constant provides the canonical answer for Python-internal use.
- `test-all.mjs` additions: 3 new checks in the "scripts" section — `memory --help` exits 0, `memory ledger --help` exits 0, `python -c "import memory"` exits 0.
- Tests run in `--quick` mode skip the full ChromaDB embed test (it requires model download).
- `flake.nix`: optionally add `python3` to devShell packages so Nix users get a consistent Python version.

**Test scenarios:**
- Happy path: `node doctor.mjs` passes all checks when Python 3.11+ is installed (as `python3`) and `memory` package is installed
- Happy path: `node doctor.mjs` passes all checks when Python 3.11+ is installed as `python` only (no `python3` symlink)
- Error path: `node doctor.mjs` emits a clear actionable install message when neither `python` nor `python3` resolves to ≥3.11
- Error path: `node doctor.mjs` emits a clear `pip install -e .` reminder when Python resolves but `memory` module is not installed
- Happy path: `node test-all.mjs --quick` includes memory smoke tests in the pass count and uses the resolved executable (not hardcoded `python`)

**Verification:**
- `node doctor.mjs` reports a new "Memory module" prerequisites section
- `node test-all.mjs` total check count increases by at least 3
- `SETUP.md` documents Python prerequisites in the Quick Start section

---

## System-Wide Impact

- **Interaction graph:** `SKILL.md` now calls a Python subprocess before and after several modes. Modes `oferta`, `pdf`, `auto-pipeline`, and `deep` are affected. The subagent spawning pattern in SKILL.md (for `scan`, `apply`, `pipeline`) must inject memory context into the subagent prompt string, not via subprocess (subagents don't inherit the parent's shell).
- **Error propagation:** Python subprocess failures must be non-fatal for all L3 ledger writes. A missing `data/memory.db` or crashed `memory ledger record` must log to stderr and not break the career-ops evaluation flow. The wiki generation pipeline (Unit 5) is interactive and its failures are surfaced to the user explicitly.
- **State lifecycle risks:** The `.hashes.json` file is the synchronization state between L0, L1, and L2. If it becomes corrupted or deleted, the rebuild path is `memory embed --rebuild-all` from current wiki/ state. If wiki/ is also gone, `memory pipeline --force` regenerates from raw/. raw/ is the ultimate source of truth.
- **API surface parity:** The new `memory` mode in SKILL.md must follow the same routing and context-loading pattern as all other modes. The `modes/memory.md` file must be added to the system layer in `DATA_CONTRACT.md`.
- **Integration coverage:** The memory context injection in `_shared.md` must be tested end-to-end (Unit 7 integration scenario) — unit tests alone cannot prove that the injected context improves evaluation quality.
- **Unchanged invariants:** `cv.md`, `config/profile.yml`, `modes/_profile.md`, `data/applications.md`, and all `reports/` files are never touched by the memory system. The `update-system.mjs` safe-update mechanism must be verified to exclude `raw/`, `wiki/`, and `data/memory.db` from its scope.

## Risks & Dependencies

| Risk | Mitigation |
|------|------------|
| sentence-transformers model download (~90MB) blocks first run | `memory setup` downloads eagerly and confirms before embedding; skip in CI with `MEMORY_SKIP_EMBED=1` |
| Claude API wiki generation hallucinates facts not in raw/ | System prompt hard constraint + verbatim metric extraction tested in Unit 5; review gate is the final human safety net |
| `.hashes.json` corruption causes incorrect staleness detection | `memory wiki status` command always shows current state; `memory embed --rebuild-all` is documented as the recovery path |
| Partial pipeline commit (crash mid-write) leaves wiki in inconsistent state | Staged atomic write pattern (Unit 5): write to `.tmp` files first, rename atomically, update `.hashes.json` last. A crash before rename leaves `.hashes.json` unchanged — safe re-run reprocesses same source |
| Python subprocess failures break career-ops evaluation flow | L3 writes are fire-and-forget; wiki injection is conditional on wiki/ being non-empty; empty wiki = no change to existing behavior |
| `wiki/` growing large (many domain files) slows context injection | Token budget guard in Unit 7: per-file cap (`WIKI_CONTEXT_PER_FILE_TOKENS`) and total cap (`WIKI_CONTEXT_TOTAL_TOKENS`); overage triggers L2 semantic search fallback rather than wholesale load |
| Two-phase injection latency: Phase 2 search adds a subprocess call to every evaluation | L2 search is local (no network); measured at <200ms on typical hardware for top-5 results. If latency becomes a concern, Phase 2 search can be made async via background preload |
| `CAREER_OPS_BATCH=1` mode cannot run interactive review gate | Spec §3.1 trigger condition: batch mode writes `pending_review.md` and exits code 2; user resolves in next interactive session (see Deferred Questions) |
| pdfplumber fails on scanned/image-only PDFs | Documented in `raw/README.md` as a known limitation; user should provide text-selectable PDFs or copy-paste to .txt |
| Data contract violation: memory system writes to user-layer files | Enforced by design — `memory/` never imports or touches `cv.md`, `applications.md`, `_profile.md`. Verified in Unit 8 tests. |

## Documentation / Operational Notes

- `DATA_CONTRACT.md` must be updated in Unit 1 and Unit 3 to add `raw/` (user layer, never overwritten), `wiki/` (derived/user layer, not overwritten by `update-system.mjs`), and `data/memory.db` (user layer, gitignored).
- `SETUP.md` requires a new Python prerequisites section (Unit 8).
- `raw/README.md` — **owned by Unit 3** — is the primary user-facing documentation for L0. It should be concise, focused on "what to put here and why," and list pdfplumber's limitation with scanned PDFs. It is the canonical L0 documentation; do not duplicate its content in `wiki/README.md` or `SETUP.md`.
- `wiki/README.md` warns against direct edits and explains the regeneration path (`memory pipeline`). It should also mention the standalone `memory lint` command for users who edit wiki files manually and want to check for contradictions.
- The `memory` Career-Ops mode (`modes/memory.md`) is the in-session UX for all memory operations — users do not need to memorize CLI commands. The standalone `memory lint` CLI is documented here as the escape hatch for power users.
- `memory/config.py` environment variables should be documented in `SETUP.md` — particularly `EMBED_MODEL` (for users who want to swap embedding models), `WIKI_CONTEXT_PER_FILE_TOKENS`, and `WIKI_CONTEXT_TOTAL_TOKENS`.

## Sources & References

- **Origin document:** [docs/career_ops_spec_v1.1.docx](docs/career_ops_spec_v1.1.docx)
- Related skill router: `.claude/skills/career-ops/SKILL.md`
- Mode context loading: `modes/_shared.md`
- Data contract: `DATA_CONTRACT.md`
- Existing pipeline utilities: `merge-tracker.mjs`, `verify-pipeline.mjs`, `update-system.mjs`
- ChromaDB: local embedded mode — `chromadb.PersistentClient`
- sentence-transformers: `all-MiniLM-L6-v2` — 384-dim, strong for technical text
- Claude API model: `claude-sonnet-4-6`
