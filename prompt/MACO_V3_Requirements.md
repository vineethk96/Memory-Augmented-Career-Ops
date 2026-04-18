# Requirements Document: Memory-Augmented Career-Ops (MACO) V3

> **Revision history**
> V1 — Initial draft
> V2 — MCP bridge strategy introduced; Python/Node language conflict resolved
> V3 — Corrected MCP tool names; fixed MemPalace tool count (19, not 29);
>       replaced non-existent `mempalace_wake_up` with `mempalace_status`;
>       L1 changed from AAAK to Raw Verbatim; Graphify staging flow made
>       explicit; `/sync-github` retyped as Claude Code skill file;
>       conflict detection moved to own diff logic; one merged graph confirmed;
>       platform-specific `.mcp.json` venv paths added; MemPalace init
>       prerequisite documented.
> V3.1 — Corrected Graphify operating modes: CLI tool cannot process markdown
>        and has no LLM access; graph building must use `/graphify` as a nested
>        Claude Code skill call, not a Bash tool call; installation now requires
>        two distinct steps for Graphify (skill install + venv for MCP server);
>        `graphify update` CLI command removed from all flows; Section 2 expanded
>        with Graphify dual-mode architecture explanation; Section 3 setup
>        sequence updated with `graphify install` skill registration step;
>        Section 11 reasoning updated accordingly.

---

## 1. Purpose

The objective of this integration is to transform **Career-Ops** into a
**Memory-Augmented Agentic System**. By decoupling structural technical data
(**Graphify**) from narrative episodic memory (**MemPalace**), the system
provides high-precision career research and artifact generation while
maintaining a token-efficient query architecture.

The system preserves the full Career-Ops slash-command workflow. All new
capabilities are introduced as additional skill files under `modes/`, requiring
no changes to existing modes, the Go dashboard, or the `.mjs` utility scripts.

---

## 2. Architecture

### 2.1 Component Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│  CAREER-OPS  (Node.js / Go — Claude Code)                          │
│                                                                     │
│  modes/sync-github.md   ← new: GitHub ingest skill                 │
│  modes/commit.md        ← new: ledger commit skill                 │
│  modes/oferta.md        ← existing: evaluation (now memory-aware)  │
│  modes/deep.md          ← existing: research (now memory-aware)    │
│                                                                     │
│  data/sync_state.json   ← tracks last_synced_sha per repo          │
│  data/changelog.md      ← human-auditable staging ledger           │
│  data/staging/          ← temp folder: raw metadata before graph   │
└──────────────┬──────────────────────────────────────────────────────┘
               │
       ┌───────┴──────────────────────────────┐
       │  Skill call (graph build)            │  MCP stdio (graph query)
       │  /graphify ./data/staging --update   │  query_graph, get_neighbors,
       │                                      │  get_node, shortest_path
       ▼                                      ▼
┌─────────────────────────────────────────────────────────────────────┐
│  GRAPHIFY (Python)                                                  │
│                                                                     │
│  Mode A — Claude Code Skill (/graphify)                            │
│    Triggered by: nested skill call from sync-github.md              │
│    Processes: ALL file types including markdown staging files        │
│    LLM access: yes — inherits Claude Code session API               │
│    Output: graphify-out/graph.json (merged, all repos)              │
│                                                                     │
│  Mode B — MCP Server (python -m graphify.serve)                    │
│    Triggered by: .mcp.json registration, always-on during session   │
│    Purpose: query-only — reads existing graph.json                  │
│    LLM access: none — pure graph traversal                          │
│    Tools: query_graph, get_node, get_neighbors, shortest_path       │
└─────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│  MEMPALACE (Python) — MCP stdio only                               │
│                                                                     │
│  MCP tools (19):                                                    │
│  mempalace_status          mempalace_search                         │
│  mempalace_list_wings      mempalace_add_drawer                     │
│  mempalace_list_rooms      mempalace_kg_query                       │
│  mempalace_get_taxonomy    mempalace_kg_add                         │
│  mempalace_traverse        mempalace_kg_timeline                    │
│  mempalace_find_tunnels    mempalace_kg_invalidate                  │
│  mempalace_graph_stats     mempalace_kg_stats                       │
│  mempalace_check_duplicate mempalace_get_aaak_spec                  │
│  mempalace_diary_write     mempalace_diary_read                     │
│  mempalace_delete_drawer                                            │
└─────────────────────────────────────────────────────────────────────┘
```

### 2.2 Graphify Dual-Mode Architecture

Graphify operates in two completely separate modes with different capabilities.
Understanding this distinction is critical — using the wrong mode will silently
fail to process staging files.

**Mode A — Claude Code Skill (`/graphify`)**

This is the full pipeline. It is invoked as a slash command within a Claude
Code session. Because it runs inside the session, it inherits the session's
API key and can spawn LLM subagents to perform semantic extraction. This is
the only mode that can process markdown files, and therefore the only mode
used to build the knowledge graph from staging files.

The skill runs in three passes:
1. **Deterministic AST pass** — processes code files via tree-sitter. No LLM.
2. **Audio/video pass** — transcribes media files locally. No LLM.
3. **LLM subagent pass** — processes markdown, PDFs, and images. Uses the
   session's API access to spawn Claude subagents that extract nodes and edges.

All staging files (repo metadata markdown) are processed in pass 3.
The `--update` flag activates the SHA256 cache: files whose hash matches the
cache are skipped; only changed or new files trigger LLM re-extraction.

**Mode B — CLI Tool (`graphify` in `.venv-graphify/bin/`)**

This is a limited standalone tool. It has no Claude Code session and therefore
no API key and no LLM access. It can only perform AST extraction on code files.
Running `graphify update ./data/staging` against a folder of markdown files
produces: `No code files found - nothing to rebuild.`

The CLI tool in the venv serves exactly one purpose in MACO: to run the
**MCP server** (`python -m graphify.serve`) that serves `graph.json` for
query-time access by Career-Ops evaluation modes.

**Summary:**

| Action | Mode | Command |
|:---|:---|:---|
| Build / update the graph from staging markdown | Mode A — Skill | `/graphify ./data/staging --update` (nested skill call from sync-github.md) |
| Query the graph during evaluation | Mode B — MCP server | Registered in `.mcp.json`, always-on |
| Run the MCP server process | Mode B — CLI | `python -m graphify.serve graphify-out/graph.json` |

These two modes never overlap. Build and query are entirely separate concerns
handled by entirely separate mechanisms.

### 2.3 The MCP Bridge Layer

Career-Ops communicates with both memory backends during evaluation and commit
workflows exclusively via **MCP (stdio)**. Claude Code natively supports MCP
servers registered in `.mcp.json`. No HTTP server, no subprocess management,
no Node-to-Python FFI required.

**Graphify MCP** — Serves the query interface for the already-built graph.
Registered in `.mcp.json` pointing to the venv Python and `graphify.serve`.
Available tools: `query_graph`, `get_node`, `get_neighbors`, `shortest_path`.
This server reads `graph.json` but never writes to it.

**MemPalace MCP** — Serves all 19 palace tools. Registered in `.mcp.json`
pointing to the venv Python and `mempalace.mcp_server`. The session wake-up
tool is `mempalace_status`, which loads L0 + L1 context in raw verbatim format.

### 2.4 The Merged Knowledge Graph (Single Graph Strategy)

Graphify maintains **one merged `graph.json`** across all synced repositories.
This is the correct scope for career intelligence: a merged graph surfaces
cross-repo patterns (shared toolchains, recurring architectural decisions,
language evolution) that per-repo graphs cannot express.

Each sync run invokes `/graphify ./data/staging --update` as a nested skill
call. The `--update` flag activates incremental processing: only files whose
SHA256 hash has changed since the last run trigger LLM re-extraction. The
result is merged into the existing `graph.json`. The MCP server reflects the
updated graph on the next query without requiring a restart.

---

## 3. One-Time Setup Sequence

This must be completed before any sync operations. It is not part of the
recurring workflow.

### Step 1 — Install Graphify

Graphify requires **two separate install steps**: one to make `/graphify`
available as a Claude Code skill, and one to make the MCP query server
available. Both are needed. Neither alone is sufficient.

```bash
cd career-ops

# Create the venv and install the package.
# IMPORTANT: The PyPI package is graphifyy (double-y).
# Installing graphify (single-y) installs an unrelated package.
python3 -m venv .venv-graphify
.venv-graphify/bin/pip install "graphifyy[mcp]"

# Register the /graphify skill into Claude Code's skills directory.
# This is what makes /graphify work as a slash command inside Claude Code.
# Without this step, nested skill calls from sync-github.md will fail silently.
.venv-graphify/bin/graphify install

# Verify the skill was registered
cat ~/.claude/skills/graphify/SKILL.md   # must exist and have content
```

### Step 2 — Install MemPalace

```bash
# Create the venv and install the package
python3 -m venv .venv-mempalace
.venv-mempalace/bin/pip install mempalace

# Initialize the palace — define wings per career archetype.
# Follow the guided prompts. Create wings that mirror your profile.yml
# archetypes, e.g.: wing_llmops, wing_agentic, wing_embedded, wing_pm
# Also define people wings for key collaborators and managers.
.venv-mempalace/bin/mempalace init ~/.mempalace
```

### Step 3 — Register MCP Servers

Edit `.mcp.json` in the career-ops root (see Section 3.1). The MCP servers
handle query-only access. The Graphify skill (for building the graph) was
registered in Step 1 via `graphify install` and does not appear in `.mcp.json`.

### Step 4 — Create State Files

```bash
mkdir -p data/staging
echo "{}" > data/sync_state.json
# changelog.md will be created automatically by the first sync run
```

### Step 5 — Verify

```bash
# Both MCP servers should appear
claude mcp list

# Verify the Graphify skill is available:
# Open Claude Code in the career-ops directory and type:
# /graphify --help
# It should describe available commands, not return an error.
```

### 3.1 `.mcp.json` Configuration

Use **absolute paths** to the venv Python executables. Relative paths will
fail because the MCP server processes are spawned by Claude Code from an
unpredictable working directory.

System Python must not be used. It will fail on Ubuntu (PEP 668) and produce
path collisions on Windows.

**macOS / Linux / WSL:**
```json
{
  "mcpServers": {
    "graphify": {
      "type": "stdio",
      "command": "/absolute/path/to/career-ops/.venv-graphify/bin/python3",
      "args": ["-m", "graphify.serve", "graphify-out/graph.json"]
    },
    "mempalace": {
      "type": "stdio",
      "command": "/absolute/path/to/career-ops/.venv-mempalace/bin/python3",
      "args": ["-m", "mempalace.mcp_server"]
    }
  }
}
```

**Windows (native):**
```json
{
  "mcpServers": {
    "graphify": {
      "type": "stdio",
      "command": "C:\\absolute\\path\\to\\career-ops\\.venv-graphify\\Scripts\\python.exe",
      "args": ["-m", "graphify.serve", "graphify-out\\graph.json"]
    },
    "mempalace": {
      "type": "stdio",
      "command": "C:\\absolute\\path\\to\\career-ops\\.venv-mempalace\\Scripts\\python.exe",
      "args": ["-m", "mempalace.mcp_server"]
    }
  }
}
```

---

## 4. Skill Files (New Modes)

Both new capabilities are implemented as **Claude Code skill files** in
`modes/`. This is consistent with Career-Ops' existing architecture and
requires no new Node.js entry points, no `.mjs` utility scripts, and no
changes to `package.json`.

### 4.1 `modes/sync-github.md` — The GitHub Ingest Skill

Trigger: `/career-ops sync-github`

**Responsibilities:**

1. Read `data/sync_state.json` to retrieve `last_synced_sha` per repo.
2. For each configured repo in `portals.yml` (or a new `sync-repos.yml`),
   fetch via GitHub API in this priority order:
   - `README.md`
   - Manifest files: `package.json`, `go.mod`, `CMakeLists.txt`, `pyproject.toml`
   - Git diff since `last_synced_sha` (code structure only — filenames,
     function signatures, imports)
3. Apply the **Privacy Shield** for private repos: extract only tool names,
   languages, and protocols. Do not infer or log business logic, data schemas,
   or proprietary algorithm details.
4. Prompt the LLM to map discovered technical nodes to archetypes defined in
   `config/profile.yml` (e.g. LLMOps, Agentic, Embedded, PM).
5. Write extracted metadata as structured markdown files to `data/staging/`,
   one file per repo, using the staging file format defined in Section 5.4.
6. Invoke `/graphify ./data/staging --update` as a **nested skill call**.
   This is not a Bash command. It is a Claude Code skill invocation that
   runs the full Graphify LLM extraction pipeline on the staging markdown
   files and merges results into `graphify-out/graph.json`. Wait for
   completion before proceeding to the next step.
7. Run the **conflict check** (see Section 5.3) and write `[CONFLICT]`
   items to `data/changelog.md`.
8. Write proposed MemPalace narrative entries and proposed KG triples to
   `data/changelog.md` as `[PENDING]` items.
9. Update `data/sync_state.json` with the new `last_synced_sha` for each repo.

### 4.2 `modes/commit.md` — The Ledger Commit Skill

Trigger: `/career-ops commit`

**Responsibilities:**

1. Read `data/changelog.md` and present the user with a summary of all
   `[PENDING]` items grouped by repo.
2. Pause for human review. The user approves, edits, or deletes items.
3. For each approved `[PENDING]` item:
   - Call `mempalace_add_drawer` to write the narrative entry to the
     appropriate wing and room.
   - Call `mempalace_kg_add` to add any approved KG triples.
4. Mark processed items as `[COMMITTED]` with a timestamp.
5. Leave `[CONFLICT]` items untouched — they require explicit manual
   resolution before commit.

---

## 5. The Staging Layer (Human-in-the-Loop)

All proposed memory updates flow through `data/changelog.md` before touching
permanent storage. Nothing reaches MemPalace's drawers or KG without passing
through this ledger. The Graphify graph is updated at sync time (step 6 of
sync-github.md) because it is an intermediate structural representation that
can be regenerated from staging files — it is not the permanent career record.

### 5.1 Changelog Entry Format

```markdown
## 2026-04-14 | repo: my-auth-service | archetype: LLMOps

### [PENDING] MemPalace narrative
- Wing: wing_llmops
- Hall: hall_facts
- Room: oauth-migration
- Content: "Implemented PKCE flow in my-auth-service to replace implicit
  grant. Chose jose-jwt over jsonwebtoken for stricter RFC compliance.
  Decision made 2026-04-14."

### [PENDING] KG triple
- Triple: (my-auth-service) --uses--> (PKCE) valid_from: 2026-04-14

### [PENDING] KG triple
- Triple: (jose) --replaced--> (jsonwebtoken) valid_from: 2026-04-14
```

### 5.2 Grouping Small Commits

Related changes within the same repo and archetype are grouped into a single
changelog block to minimize review time. The LLM is instructed to prefer one
"Technical Evolution" block per repo per sync over individual file-level
entries.

### 5.3 Conflict Detection

Conflicts are detected at sync time by the `/sync-github` skill itself —
not by MemPalace's `fact_checker.py`, which is not yet wired into KG
operations as of MemPalace v3.1.0.

The skill checks for conflicts by:

1. Calling `query_graph` for nodes related to the current repo before
   proposing new ones.
2. Calling `mempalace_kg_query` for existing triples about the repo's
   primary language, frameworks, and ownership.
3. Comparing proposed updates against existing data. Any contradiction
   (e.g. primary language shifting from C++ to Rust, ownership change,
   framework removal) is written as a `[CONFLICT]` block with both the
   existing and proposed values shown side by side.

`[CONFLICT]` items are never auto-committed. They require explicit manual
editing and re-queuing as `[PENDING]` before `/career-ops commit` processes them.

### 5.4 Staging File Format

Each file written to `data/staging/` follows this format. The Architecture
and Technical Evolution sections must use explicit subject-verb-object
sentences. This is the primary quality lever available over Graphify's
extraction: explicit sentences produce `EXTRACTED` edges (confidence 1.0);
vague sentences produce `INFERRED` edges (confidence < 1.0).

```markdown
# Repo: {repo-name}
Synced: {ISO date}
SHA: {current commit sha}
Archetype: {archetype from profile.yml}
Visibility: {public | private}

## Summary
{2-3 sentences: what the repo does and its role in the broader system.}

## Languages
- {Primary language}
- {Secondary language if present}

## Frameworks and Libraries
- {library name} ({one-line purpose})

## Protocols
- {protocol name}

## Architecture
{Explicit subject-verb-object sentences about component relationships.}
{Example: "PKCEHandler calls TokenValidator before passing to ScopeGuard."}
{Example: "ScopeGuard reads a route manifest at startup."}

## Technical Evolution (since last sync)
{Explicit statements of what changed and why.}
{Example: "Replaced jsonwebtoken with jose for stricter RFC 9068 compliance."}

## Dependencies on Other Systems
- Called by: {upstream system name, or "none"}
- Calls: {downstream system name, or "none"}
```

> **Private repo constraint:** For private repos, Architecture, Technical
> Evolution, and Dependencies sections must contain only tool, protocol, and
> language relationships. No business logic, schema field names, or
> customer-facing feature descriptions. See Section 10.

---

## 6. Dual-Memory Access Strategy

| Layer | Source | Access Tool | Format | When Used |
|:---|:---|:---|:---|:---|
| **L1: Identity + Critical Facts** | MemPalace L0+L1 | `mempalace_status` | Raw Verbatim | Always, on session start ("Wake-up") |
| **L2: Technical Structure** | Graphify merged graph | `query_graph`, `get_neighbors`, `shortest_path` | Structured JSON subgraph | JD evaluation — justifying Match Scores with architectural evidence |
| **L3: Deep Narrative** | MemPalace drawers | `mempalace_search` | Raw Verbatim | Deep research, interview prep, culture fit analysis |
| **L4: Temporal Facts** | MemPalace KG | `mempalace_kg_query`, `mempalace_kg_timeline` | Entity-relationship triples | Contradiction checking, timeline queries |

> **On AAAK:** AAAK is available via `mempalace_get_aaak_spec` if the LLM
> needs to write compressed output to MemPalace closets in a future workflow.
> It is **not used for retrieval** in any layer. As of April 2026, AAAK
> retrieval regresses LongMemEval accuracy by 12.4 points vs raw verbatim
> (84.2% vs 96.6%). All read paths use raw verbatim.

---

## 7. The Sync Lifecycle (Detailed Flow)

```
User: /career-ops sync-github
         │
         ▼
┌─────────────────────┐
│ Read sync_state.json│  → get last_synced_sha per repo
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ GitHub API Fetch    │  → README, manifests, diff since last SHA
│ (Hierarchical Sieve)│  → Private repos: metadata only (Privacy Shield)
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ Archetype Mapping   │  → LLM maps nodes to profile.yml archetypes
│                     │  → Writes .md files to data/staging/ (Section 5.4)
└────────┬────────────┘
         │
         ▼
┌─────────────────────────────────┐
│ /graphify ./data/staging --update│  ← NESTED SKILL CALL
│                                 │     Not a Bash command.
│ Graphify skill (Mode A):        │     Invoked from within the
│  - LLM subagents read markdown  │     Claude Code session.
│  - SHA256 cache skips unchanged │
│  - Merges into graph.json       │
└────────┬────────────────────────┘
         │
         ▼
┌─────────────────────┐
│ Conflict Check      │  → query_graph + mempalace_kg_query
│                     │  → Compare proposed vs existing data
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ Write changelog.md  │  → [PENDING] items + [CONFLICT] items
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ Update sync_state   │  → Write new last_synced_sha per repo
└─────────────────────┘

         ↓  User reviews changelog.md  ↓

User: /career-ops commit
         │
         ▼
┌─────────────────────┐
│ Present [PENDING]   │  → Grouped by repo, await human approval
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ For each approved:  │
│  mempalace_add_     │  → Narrative to wing/hall/room
│    drawer           │
│  mempalace_kg_add   │  → Temporal triple to KG
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ Mark [COMMITTED]    │  → Permanent audit trail in changelog.md
└─────────────────────┘
```

---

## 8. The Evaluation Lifecycle (Memory-Aware Oferta Mode)

```
User pastes JD
         │
         ▼
┌─────────────────────┐
│ mempalace_status    │  → Load L1: identity, team, goals, preferences
│ (Wake-up)           │     (~170 tokens raw verbatim)
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ Archetype Detection │  → Existing Career-Ops logic (unchanged)
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ query_graph         │  → Pull technical evidence matching JD requirements
│ (Graphify MCP)      │     Returns: nodes, edges, source repos, confidence
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│ Gap Analysis        │  → LLM compares JD requirements vs graph evidence
└────────┬────────────┘
         │         │
    no gaps     gaps found
         │         │
         │         ▼
         │  ┌──────────────────┐
         │  │ mempalace_search │  → L3 deep search: past projects, feedback,
         │  └────────┬─────────┘     interview notes that fill the gap
         │           │
         └─────┬─────┘
               │
               ▼
┌─────────────────────┐
│ A-F Evaluation      │  → Existing 6-block evaluation (unchanged)
│ + PDF Generation    │     Now uses graph evidence for Match Score
└─────────────────────┘
```

---

## 9. State Files Reference

| File | Owner | Purpose |
|:---|:---|:---|
| `data/sync_state.json` | `/sync-github` skill | Stores `last_synced_sha` per repo. Enables diff-only fetches. |
| `data/staging/` | `/sync-github` skill | Markdown metadata files written before Graphify skill ingest. Cleared after each sync. |
| `data/changelog.md` | Both skills | Permanent audit ledger. `[PENDING]` → `[COMMITTED]` or `[CONFLICT]`. Never deleted. |
| `graphify-out/graph.json` | Graphify skill (Mode A) | The single merged knowledge graph. Written by skill, queried via MCP. |
| `graphify-out/GRAPH_REPORT.md` | Graphify skill (Mode A) | Human-readable summary of god nodes and community structure. |
| `~/.claude/skills/graphify/` | `graphify install` | The `/graphify` skill files registered in Claude Code. Required for nested skill calls. |
| `~/.mempalace/` | MemPalace | Palace storage. Wings, drawers, KG. Managed by MemPalace. |
| `.mcp.json` | Setup | MCP server registrations (query-only). Uses absolute venv paths. |
| `.envrc` | Setup | `GITHUB_TOKEN` for private repo access. Already used by Career-Ops. |

---

## 10. Privacy Shield (Private Repositories)

For any repository flagged as private (detected via GitHub API response or
explicitly listed in `sync-repos.yml`), the ingest skill is constrained to
extract **only**:

- Programming languages and versions
- Framework and library names (no version internals)
- Protocol names (REST, gRPC, GraphQL, etc.)
- File structure shape (directory names, not file contents)
- Commit message subject lines (first line only, no body)

The skill must **not** extract, log, or infer: business domain logic,
data schema field names, algorithm implementations, customer-facing feature
names, or any content that could identify a proprietary system.

This constraint is enforced at the prompt level in `modes/sync-github.md`.

---

## 11. Technical Constraints and Reasoning

**Why MCP over direct integration:** Career-Ops is Node.js/Go. Both memory
backends are Python. MCP eliminates the need to rewrite NetworkX graph logic,
ChromaDB vector search, or tree-sitter AST parsing in JavaScript.

**Why Graphify needs two separate install steps:** The skill (`graphify install`)
and the MCP server (venv + `.mcp.json`) serve different roles invoked by
different mechanisms. The skill handles LLM-powered graph building and requires
a live Claude Code session. The MCP server handles graph queries and runs as a
standalone process with no LLM dependency. Installing only one produces a system
that can either build the graph but not query it, or query it but not build it.

**Why the Graphify CLI tool cannot be used for staging ingestion:** The CLI
tool only processes code files via tree-sitter AST and has no LLM access.
Staging files are markdown — not source code, no AST structure. Running
`graphify update ./data/staging` returns `No code files found - nothing to
rebuild` and exits without modifying the graph. `graphify add` accepts only
HTTP/HTTPS URLs, not local file paths. The only mechanism that processes
markdown into graph nodes and edges is the Claude Code skill invoked with
`/graphify`.

**Why one merged graph:** A single `graph.json` across all repos enables
cross-repo pattern detection — shared toolchains, architectural evolution,
language transitions — that are the most career-differentiating signals.
Per-repo graphs answer "what is in this codebase?" The merged graph answers
"what kind of engineer are you?"

**Why raw verbatim for all read paths:** AAAK is a write-side compression
tool for token density at scale. On the read side, as of MemPalace v3.1.0,
it regresses recall by 12.4 percentage points. All retrieval uses raw verbatim
until MemPalace ships an AAAK mode that matches or exceeds raw recall.

**Why skill files not `.mjs` scripts:** Career-Ops' intelligence lives in
Claude Code skill prompts, not in imperative Node.js logic. Skill files keep
all operations within the same agent context and are the only mechanism that
supports nested skill calls like `/graphify`.

---

## 12. Implementation Sequence

Build in this order to keep each phase independently testable:

1. **Setup** — Create venvs, install `graphifyy[mcp]`, run `graphify install`
   to register the Claude Code skill, install `mempalace`, write `.mcp.json`
   with absolute paths, add `GITHUB_TOKEN` to `.envrc`. Verify with
   `claude mcp list` and confirm `/graphify --help` responds inside Claude Code.

2. **MemPalace wings** — Run `mempalace init`, define wings matching
   `profile.yml` archetypes. Manually add 2-3 seed memories via
   `mempalace_add_drawer` to confirm MCP write connectivity.

3. **Graphify smoke test** — Create one sample staging file in `data/staging/`
   using the format in Section 5.4. Inside Claude Code, invoke
   `/graphify ./data/staging`. Confirm `graphify-out/graph.json` and
   `graphify-out/GRAPH_REPORT.md` are generated. Then confirm `query_graph`
   returns results via the MCP server.

4. **`modes/sync-github.md`** — Build the ingest skill. Public repos only
   first. Confirm staging files are written correctly and the nested
   `/graphify` skill call completes before proceeding to conflict check
   and changelog write.

5. **`modes/commit.md`** — Build the commit skill. Test the full
   sync → review → commit loop on one repo before adding more.

6. **Oferta integration** — Add the three memory query steps to the existing
   `modes/oferta.md`. Gate behind a config flag initially so existing
   evaluations are not disrupted.

7. **Private repo Privacy Shield** — Add private repo detection and metadata-
   only constraint. Test against a known private repo before enabling broadly.
