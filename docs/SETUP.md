# Setup Guide

## Prerequisites

- [Claude Code](https://claude.ai/code) installed and configured
- Node.js 18+ (for PDF generation and utility scripts)
- Python 3.11+ (for the memory layer — `pip install -e .` from repo root)
- (Optional) Go 1.21+ (for the dashboard TUI)

## Quick Start (5 steps)

### 1. Clone and install

```bash
git clone https://github.com/santifer/career-ops.git
cd career-ops
npm install
npx playwright install chromium   # Required for PDF generation
pip install -e .                  # Install memory layer (Python 3.11+ required)
python -m memory setup            # Download embedding model (~90 MB, first run only)
```

### 2. Configure your profile

```bash
cp config/profile.example.yml config/profile.yml
```

Edit `config/profile.yml` with your personal details: name, email, target roles, narrative, proof points.

### 3. Add your CV

Create `cv.md` in the project root with your full CV in markdown format. This is the source of truth for all evaluations and PDFs.

(Optional) Create `article-digest.md` with proof points from your portfolio projects/articles.

### 4. Configure portals

```bash
cp templates/portals.example.yml portals.yml
```

Edit `portals.yml`:
- Update `title_filter.positive` with keywords matching your target roles
- Add companies you want to track in `tracked_companies`
- Customize `search_queries` for your preferred job boards

### 5. Start using

Open Claude Code in this directory:

```bash
claude
```

Then paste a job offer URL or description. Career-ops will automatically evaluate it, generate a report, create a tailored PDF, and track it.

## Available Commands

| Action | How |
|--------|-----|
| Evaluate an offer | Paste a URL or JD text |
| Search for offers | `/career-ops scan` |
| Process pending URLs | `/career-ops pipeline` |
| Generate a PDF | `/career-ops pdf` |
| Batch evaluate | `/career-ops batch` |
| Check tracker status | `/career-ops tracker` |
| Fill application form | `/career-ops apply` |
| Manage memory / wiki | `/career-ops memory` |

## Memory Layer Configuration

The memory layer reads these environment variables (all have sensible defaults):

| Variable | Default | Description |
|----------|---------|-------------|
| `EMBED_MODEL` | `all-MiniLM-L6-v2` | sentence-transformers model name. Swap for higher-quality models at the cost of speed. |
| `WIKI_CONTEXT_PER_FILE_TOKENS` | `4000` | Max tokens injected per wiki domain file into evaluations. |
| `WIKI_CONTEXT_TOTAL_TOKENS` | `8000` | Total token budget for all wiki context injected per evaluation. |
| `CLAUDE_MODEL` | `claude-sonnet-4-6` | Claude model used for wiki generation. |
| `CHROMA_PATH` | `.chroma` | Path to the ChromaDB persistent store. |
| `MEMORY_SKIP_EMBED` | _(unset)_ | Set to `1` to skip ChromaDB embedding (useful in CI). |
| `CAREER_OPS_BATCH` | _(unset)_ | Set to `1` to enable batch mode (skips interactive review gate). |

## Verify Setup

```bash
node cv-sync-check.mjs      # Check configuration
node verify-pipeline.mjs     # Check pipeline integrity
node doctor.mjs              # Full prerequisites check including Python + memory module
```

## Build Dashboard (Optional)

```bash
cd dashboard
go build -o career-dashboard .
./career-dashboard --path ..  # Opens TUI pipeline viewer
```
