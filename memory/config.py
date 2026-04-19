"""Central configuration for the memory module.

All values are read from environment variables with sensible defaults.
Other modules import constants from here — never hardcode these values elsewhere.
"""

import os
import shutil
import subprocess
import sys


def _resolve_python_executable() -> str:
    """Return the first Python 3.11+ executable found, or raise RuntimeError."""
    candidates = ["python3", "python"]
    for name in candidates:
        path = shutil.which(name)
        if path is None:
            continue
        try:
            result = subprocess.run(
                [path, "-c", "import sys; print(sys.version_info[:2])"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                version_tuple = eval(result.stdout.strip())  # e.g. (3, 11)
                if version_tuple >= (3, 11):
                    return name
        except Exception:
            continue
    raise RuntimeError(
        "Python 3.11+ not found. Tried: python3, python. "
        "Install via pyenv (`pyenv install 3.11`), your system package manager, "
        "or python.org."
    )


CLAUDE_MODEL: str = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6")
CHROMA_PATH: str = os.environ.get("CHROMA_PATH", ".chroma")
EMBED_MODEL: str = os.environ.get("EMBED_MODEL", "all-MiniLM-L6-v2")
MEMORY_DB_PATH: str = os.environ.get("MEMORY_DB_PATH", "data/memory.db")
CAREER_OPS_BATCH: str = os.environ.get("CAREER_OPS_BATCH", "")
MEMORY_SKIP_EMBED: str = os.environ.get("MEMORY_SKIP_EMBED", "")
WIKI_CONTEXT_PER_FILE_TOKENS: int = int(
    os.environ.get("WIKI_CONTEXT_PER_FILE_TOKENS", "4000")
)
WIKI_CONTEXT_TOTAL_TOKENS: int = int(
    os.environ.get("WIKI_CONTEXT_TOTAL_TOKENS", "8000")
)

# Resolved at import time so Node.js callers can read it via
# `python -m memory config --key PYTHON_EXECUTABLE` without re-running detection.
PYTHON_EXECUTABLE: str = _resolve_python_executable()
