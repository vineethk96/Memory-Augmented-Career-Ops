# MACO V3 — Implementation Prompt

Use this prompt with the MACO V3 requirements doc attached or pasted.
Designed for Claude Code running inside the career-ops project directory.

---

## Prompt

You are implementing the **Memory-Augmented Career-Ops (MACO) V3** system
inside an existing Career-Ops project. The attached requirements document is
your single source of truth. Do not invent architecture, tool names, file
paths, or installation commands that are not in it.

Before writing any file, read the following in this exact order:
1. `CLAUDE.md` — understand how Career-Ops expects skills and modes to behave
2. `config/profile.yml` — identify the career archetypes you will map to MemPalace wings
3. `modes/oferta.md` — understand the existing evaluation flow you will later augment
4. The attached MACO V3 requirements document in full

Do not begin implementation until you have read all four.

---

### Ground rules

**Do not modify any existing file** unless the requirements document explicitly
instructs it. The existing modes, `.mjs` scripts, Go dashboard, and
`package.json` are out of scope unless named. If you believe a change to an
existing file is necessary, stop and explain why before touching it.

**Follow Section 12's implementation sequence strictly and in order.** Do not
skip phases. Do not begin Phase N+1 until Phase N is verified and you have
confirmed with me that it is working.

**At the end of each phase, stop and report:**
- What was created or changed
- The exact verification step I should run to confirm it works
- Any decision you made that was not specified in the requirements, and why

Do not proceed to the next phase until I explicitly say to continue.

---

### Critical architecture facts — read before touching anything

The requirements document explains these in detail. Understand them before
writing a single command.

**Graphify operates in two completely separate modes:**

Mode A is the Claude Code skill (`/graphify`). It runs inside the Claude Code
session, has access to the session's API key, and is the only mode that can
process markdown files via LLM subagents. This is what builds the graph.
It is invoked as a nested skill call from within `modes/sync-github.md`, not
as a Bash command.

Mode B is the CLI tool in `.venv-graphify/bin/`. It has no LLM access and
can only process code files via tree-sitter AST. Running it against markdown
staging files produces `No code files found - nothing to rebuild` and exits
without modifying the graph. This mode's only purpose in MACO is to run the
MCP server that serves `graph.json` for query-time access.

**The two modes serve different purposes and must never be swapped:**

| Purpose | Mechanism |
|:---|:---|
| Build the graph from staging markdown | `/graphify ./data/staging --update` (nested skill call) |
| Query the graph during evaluation | Graphify MCP server (registered in `.mcp.json`) |

**The `graphify add` command is not usable for local files.** It only accepts
HTTP/HTTPS URLs. Do not attempt to use it to ingest staging files.

**Graphify requires two separate install steps.** The venv install makes the
MCP server available. The `graphify install` command registers the `/graphify`
skill into Claude Code's skills directory. Both are required. Without
`graphify install`, nested skill calls from `sync-github.md` will fail.

**MemPalace wings do not exist yet.** `mempalace init` has not been run.
Wings must be created before any memory write operations can succeed.

---

### Phase 1 — Setup (start here)

Your goal is a verified MCP connection to both backends, the Graphify skill
registered in Claude Code, and all state files in place. No data should be
written to MemPalace or Graphify yet.

**1. Check for existing venvs.**
Run `ls -la` in the project root. Report whether `.venv-graphify` or
`.venv-mempalace` already exist. If they do, ask me whether to reuse or
recreate them before proceeding.

**2. Install Graphify — venv.**
Create `.venv-graphify` and install `graphifyy[mcp]`. The package name is
`graphifyy` with a double-y. Installing `graphify` (single-y) installs an
unrelated package. Verify with:
```
.venv-graphify/bin/python3 -c "import graphify; print('ok')"
```
If this fails, stop and report the full error before attempting any fix.

**3. Install Graphify — Claude Code skill.**
Run `.venv-graphify/bin/graphify install`. This copies the skill files to
`~/.claude/skills/graphify/`. Verify with:
```
ls ~/.claude/skills/graphify/SKILL.md
```
The file must exist. If it does not exist after running the install command,
stop and report what happened.

**4. Install MemPalace — venv.**
Create `.venv-mempalace` and install `mempalace`. Verify with:
```
.venv-mempalace/bin/python3 -c "import mempalace; print('ok')"
```
Same rule: if this fails, stop and report before fixing.

**5. Write `.mcp.json`.**
Run `pwd` to get the absolute project path. Use the macOS/Linux template from
Section 3.1 of the requirements, substituting the absolute path. Show me the
completed file content before writing it to disk.

**6. Check `.envrc` for `GITHUB_TOKEN`.**
Read the existing `.envrc`. If `GITHUB_TOKEN` is not present, add a line:
`export GITHUB_TOKEN=""` and tell me to fill in the value before Phase 4.
Do not invent or hardcode any token value.

**7. Create state files.**
Create `data/staging/` as an empty directory. Create `data/sync_state.json`
containing exactly `{}`. Do not create `changelog.md` — it will be created
by the first sync run.

**8. Verify MCP connectivity.**
Run `claude mcp list` and show me the full output. Then make one test call
to each server:
- Call `mempalace_status` on the MemPalace server and show the raw response.
- Attempt a `query_graph` call on the Graphify server. Note: the graph does
  not exist yet, so an error or empty response here is expected and acceptable.
  What you are confirming is that the server starts and responds, not that it
  has data.

**9. Verify the Graphify skill.**
In this Claude Code session, type `/graphify --help`. Show me what it returns.
It should describe available commands. If it returns an error or is unrecognized,
the skill registration in step 3 did not work — stop and investigate before
proceeding.

Report the Phase 1 summary and wait for my confirmation.

---

### Phase 2 — MemPalace wings

Your goal is an initialized palace with wings matching `config/profile.yml`
archetypes, verified by a successful MCP write.

**1. Read `config/profile.yml`.**
List the archetypes defined there. These become the wing names.

**2. Run `mempalace init`.**
Run `.venv-mempalace/bin/mempalace init ~/.mempalace`. Follow the guided
prompts. For each archetype in `profile.yml`, create a corresponding wing
(e.g. `wing_llmops`, `wing_agentic`). Also create at least one people wing
for a key collaborator. Show me the wing config that was generated.

**3. Confirm MCP write.**
Call `mempalace_add_drawer` via MCP to add one test memory to any wing. Use
placeholder content such as "Test memory — MACO setup verification". Then call
`mempalace_search` with a query that should return it. Show both responses.
If the write succeeds but the search returns nothing, stop and investigate
before proceeding.

**4. Call `mempalace_list_wings`** and show me the output. It should reflect
the wings created in step 2.

Report Phase 2 summary and wait for my confirmation.

---

### Phase 3 — Graphify smoke test

Your goal is a confirmed end-to-end graph build from a markdown file, followed
by a successful MCP query against the result.

**1. Create the sample staging file.**
Write `data/staging/smoke-test.md` using the exact format from Section 5.4
of the requirements. Use realistic but fictional content — a made-up repo
called `auth-service` with TypeScript, jose, and OAuth2 PKCE. The Architecture
section must contain at least two explicit subject-verb-object sentences.

Show me the file content before writing it.

**2. Invoke the Graphify skill.**
In this Claude Code session, invoke:
```
/graphify ./data/staging
```
This is a nested skill call, not a Bash command. Wait for it to complete.
Show me the output.

**3. Verify graph outputs.**
Check that these files exist and have content:
```
graphify-out/graph.json
graphify-out/GRAPH_REPORT.md
```
Show me the first 50 lines of `GRAPH_REPORT.md`.

**4. Verify MCP query.**
Call `query_graph` via MCP with the query `"OAuth2 PKCE"`. Show me the raw
response. It should return nodes and edges related to the content in the
staging file.

**5. Clean up.**
Delete `data/staging/smoke-test.md`. The staging directory should be empty
again. Do not delete `graphify-out/` — the graph persists across syncs.

Report Phase 3 summary and wait for my confirmation.

---

### Phases 4–7 (future sessions)

Work through these one at a time in separate sessions. Begin each session by
pasting the requirements document and a brief status note like:
"Phases 1–3 are complete. Begin Phase 4."

**Phase 4 — `modes/sync-github.md`**
Build the ingest skill using Section 4.1 of the requirements. Public repos
only first. The critical step is 4.1.6: the `/graphify` invocation must be
a nested skill call, not a Bash command.

**Phase 5 — `modes/commit.md`**
Build the commit skill using Section 4.2. Test the full sync → review →
commit loop on one repo before expanding scope.

**Phase 6 — Oferta integration**
Add the three memory query steps (`mempalace_status`, `query_graph`,
`mempalace_search`) to the existing `modes/oferta.md`. Gate behind a config
flag in `config/profile.yml` so existing evaluations continue to work
unchanged while the feature is being tested.

**Phase 7 — Private repo Privacy Shield**
Add private repo detection and the metadata-only extraction constraint
defined in Section 10 of the requirements.

---

### If you encounter ambiguity

If the requirements document does not specify something you need to proceed,
do not invent a solution. Instead:
1. Quote the exact section of the requirements that is ambiguous
2. State the two or three reasonable interpretations
3. Ask me which to use

The requirements document is the contract. Deviating from it — even to
improve on it — is out of scope for this implementation session.
