# raw/ — L0 Source Material

This directory is **yours to fill in**. Everything here is the ground truth that the memory system learns from. The LLM never writes here — only reads.

## What to Put Here

| Subdirectory | Content |
|---|---|
| `resume/` | Your CV in any format — MD, PDF, DOCX, or plain TXT. One file or many versions. |
| `projects/` | Case studies, project write-ups, GitHub README exports, design docs. |
| `jobs/` | Job descriptions you've saved for reference (past roles you held, not applications). |
| `notes/` | Free-form notes: lessons learned, feedback from interviewers, coaching notes. |
| `certifications/` | Certificates, credentials, training completion records. |

## Supported Formats

`memory pipeline` can extract text from:

- **Markdown / plain text** (`.md`, `.txt`) — preferred; cleanest extraction
- **DOCX** (`.docx`) — Microsoft Word; paragraphs extracted in order
- **PDF** (`.pdf`) — text-selectable PDFs only (see limitation below)
- **JSON** (`.json`) — LinkedIn exports, structured data; fields flattened to text

## Workflow

1. Drop files into the relevant subdirectory.
2. Run `memory pipeline` (or `/career-ops memory` in-session) to extract, generate wiki entries, and review the proposed changes.
3. Approve changes in the review gate — nothing is committed without your sign-off.

Files you add are committed to git. The generated wiki is gitignored by default (derived artifact).

## Known Limitation: Scanned PDFs

`pdfplumber` can only extract text from **text-selectable PDFs** — PDFs where the text is encoded as characters, not as a scanned image. If your PDF was created by scanning a physical document, extraction will return an empty string. Workaround: copy-paste the text into a `.txt` file in the same directory.

## What the LLM Never Writes Here

The memory system reads `raw/` to generate wiki entries, but it **never modifies or creates files in this directory**. Your source material is preserved exactly as you wrote it.
