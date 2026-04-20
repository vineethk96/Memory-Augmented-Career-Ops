# Mode: memory — Wiki Management

Provides an interactive menu for managing the L0–L4 memory infrastructure.

## Menu

Show this menu when the user runs `/career-ops memory` with no further arguments:

```
Memory — Wiki Management

Your career knowledge base: skills, STAR stories, preferences.

Status:
  python -m memory wiki status

Actions:
  1. Add source material   → copy/paste file path to raw/resume/, raw/projects/, raw/notes/, raw/jobs/, or raw/certifications/
  2. Generate wiki         → python -m memory pipeline
  3. Generate (one file)   → python -m memory pipeline --file <path>
  4. Check wiki status     → python -m memory wiki status
  5. Rebuild search index  → python -m memory embed --rebuild-all
  6. Search memory         → python -m memory search --query "<text>" --type skill|star_story
  7. Check for lint issues → python -m memory lint

Type a number or describe what you want to do.
```

Run `python -m memory wiki status` immediately and display its output above the menu so the user sees the current state at a glance.

## Handling User Choices

### 1. Add source material

Ask: "What type of file are you adding? (resume / projects / notes / jobs / certifications)"

Map to subdirectory:
- resume → `raw/resume/`
- projects → `raw/projects/`
- notes → `raw/notes/`
- jobs → `raw/jobs/`
- certifications → `raw/certifications/`

Ask for the filename or path. If the user pastes text content, write it to the appropriate subdirectory as a `.md` file. Use the file's first heading or first line as the filename (slugified). Confirm the path where the file was written.

After adding: suggest running option 2 (Generate wiki) to process the new file.

### 2. Generate wiki (all stale files)

Run: `python -m memory pipeline`

Stream the output to the user. The pipeline will pause at the review gate for approval — stay active and present the diff chunks to the user, prompting approve/reject/edit for each.

After pipeline completes: confirm how many wiki files were updated, then suggest running option 5 (Rebuild search index) if new files were committed.

### 3. Generate (one file)

Ask for the file path (relative to repo root). Run: `python -m memory pipeline --file <path>`

Same review gate behavior as option 2.

### 4. Check wiki status

Run: `python -m memory wiki status` and display the output.

Interpret the output for the user:
- Stale raw/ files → "These source files have changed and need re-processing. Run option 2 to regenerate."
- Manually edited wiki files → "These wiki files were edited directly. Running the pipeline will prompt before overwriting."
- Domains with no update in 90+ days → "These domains haven't been updated in a while. Consider adding new source material."

### 5. Rebuild search index

Run: `python -m memory embed --rebuild-all`

Inform the user this re-embeds all wiki content into ChromaDB. It may take a moment on the first run (downloads ~90MB model if not cached). Subsequent runs are fast.

### 6. Search memory

Ask for the search query and type (skill / star_story). Run:
`python -m memory search --query "<query>" --type <type> --top-k 5`

Display results clearly: for each result, show the text and source file. This is useful to verify what context gets injected during evaluations.

### 7. Check for lint issues

Run: `python -m memory lint` (intra mode by default — checks wiki files against each other).

If violations are found, explain each one and suggest which wiki file to review. For cross-layer checking (wiki vs raw/ sources), run: `python -m memory lint --mode cross`

## Notes

- The `raw/` directory is your source of truth. The LLM never writes to it.
- The `wiki/` directory is LLM-generated. Do not edit wiki files directly — changes will be flagged as "manual edits" on the next pipeline run.
- The `.chroma/` directory is the search index. It can always be rebuilt from `wiki/`.
- For power users: all operations above have direct CLI equivalents via `python -m memory <command>`.
