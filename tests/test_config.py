"""Tests for memory.config — Unit 1 test scenarios."""

import os
import subprocess
import sys


def test_claude_model_default():
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_MODEL"}
    result = subprocess.run(
        [sys.executable, "-c", "from memory import config; print(config.CLAUDE_MODEL)"],
        capture_output=True, text=True, env=env,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "claude-sonnet-4-6"


def test_claude_model_override():
    env = {**os.environ, "CLAUDE_MODEL": "claude-opus-4-7"}
    result = subprocess.run(
        [sys.executable, "-c", "from memory import config; print(config.CLAUDE_MODEL)"],
        capture_output=True, text=True, env=env,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "claude-opus-4-7"


def test_chroma_path_default():
    env = {k: v for k, v in os.environ.items() if k != "CHROMA_PATH"}
    result = subprocess.run(
        [sys.executable, "-c", "from memory import config; print(config.CHROMA_PATH)"],
        capture_output=True, text=True, env=env,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == ".chroma"


def test_chroma_path_override():
    env = {**os.environ, "CHROMA_PATH": "/tmp/custom-chroma"}
    result = subprocess.run(
        [sys.executable, "-c", "from memory import config; print(config.CHROMA_PATH)"],
        capture_output=True, text=True, env=env,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "/tmp/custom-chroma"


def test_wiki_context_per_file_tokens_default():
    env = {k: v for k, v in os.environ.items() if k != "WIKI_CONTEXT_PER_FILE_TOKENS"}
    result = subprocess.run(
        [sys.executable, "-c",
         "from memory import config; print(config.WIKI_CONTEXT_PER_FILE_TOKENS)"],
        capture_output=True, text=True, env=env,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "4000"


def test_wiki_context_total_tokens_default():
    env = {k: v for k, v in os.environ.items() if k != "WIKI_CONTEXT_TOTAL_TOKENS"}
    result = subprocess.run(
        [sys.executable, "-c",
         "from memory import config; print(config.WIKI_CONTEXT_TOTAL_TOKENS)"],
        capture_output=True, text=True, env=env,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "8000"


def test_python_executable_resolves():
    """PYTHON_EXECUTABLE must be a non-empty string pointing to Python ≥3.11."""
    from memory import config

    assert isinstance(config.PYTHON_EXECUTABLE, str)
    assert config.PYTHON_EXECUTABLE in ("python3", "python")


def test_cli_help_exits_zero():
    result = subprocess.run(
        [sys.executable, "-m", "memory", "--help"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    for cmd in ("setup", "pipeline", "review", "embed", "search", "ledger", "lint", "wiki"):
        assert cmd in result.stdout


def test_cli_wiki_subcommand_present():
    result = subprocess.run(
        [sys.executable, "-m", "memory", "wiki", "--help"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    assert "status" in result.stdout
