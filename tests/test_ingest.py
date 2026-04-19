"""Tests for memory/ingest.py — text extraction and domain classification."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from memory.ingest import (
    DOMAIN_KEYWORDS,
    extract_text,
    identify_domain,
)


# ---------------------------------------------------------------------------
# Helpers — minimal fixture builders
# ---------------------------------------------------------------------------


def _build_minimal_pdf(text: str = "Test PDF content") -> bytes:
    """Build a minimal valid single-page PDF with text content."""
    stream_content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET\n"
    stream_bytes = stream_content.encode("latin-1")
    stream_obj = (
        b"<</Length " + str(len(stream_bytes)).encode() + b">>\nstream\n"
        + stream_bytes + b"endstream"
    )

    objects: list[bytes] = [
        b"<</Type /Catalog /Pages 2 0 R>>",
        b"<</Type /Pages /Kids [3 0 R] /Count 1>>",
        b"<</Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources <</Font <</F1 4 0 R>>>> /Contents 5 0 R>>",
        b"<</Type /Font /Subtype /Type1 /BaseFont /Helvetica>>",
        stream_obj,
    ]

    body = b"%PDF-1.4\n"
    offsets: list[int] = []
    for i, obj_data in enumerate(objects, start=1):
        offsets.append(len(body))
        body += f"{i} 0 obj\n".encode() + obj_data + b"\nendobj\n"

    xref_offset = len(body)
    n = len(objects) + 1
    xref = b"xref\n0 " + str(n).encode() + b"\n"
    xref += b"0000000000 65535 f \n"
    for off in offsets:
        xref += f"{off:010d} 00000 n \n".encode()

    trailer = (
        b"trailer\n<</Size " + str(n).encode()
        + b" /Root 1 0 R>>\nstartxref\n"
        + str(xref_offset).encode() + b"\n%%EOF\n"
    )
    return body + xref + trailer


def _build_empty_pdf() -> bytes:
    """Build a valid PDF with 0 pages — pdfplumber should return '' without raising."""
    objects: list[bytes] = [
        b"<</Type /Catalog /Pages 2 0 R>>",
        b"<</Type /Pages /Kids [] /Count 0>>",
    ]

    body = b"%PDF-1.4\n"
    offsets: list[int] = []
    for i, obj_data in enumerate(objects, start=1):
        offsets.append(len(body))
        body += f"{i} 0 obj\n".encode() + obj_data + b"\nendobj\n"

    xref_offset = len(body)
    n = len(objects) + 1
    xref = b"xref\n0 " + str(n).encode() + b"\n"
    xref += b"0000000000 65535 f \n"
    for off in offsets:
        xref += f"{off:010d} 00000 n \n".encode()

    trailer = (
        b"trailer\n<</Size " + str(n).encode()
        + b" /Root 1 0 R>>\nstartxref\n"
        + str(xref_offset).encode() + b"\n%%EOF\n"
    )
    return body + xref + trailer


# ---------------------------------------------------------------------------
# extract_text — markdown / txt
# ---------------------------------------------------------------------------


def test_extract_text_md(tmp_path: Path) -> None:
    f = tmp_path / "resume" / "cv.md"
    f.parent.mkdir(parents=True)
    f.write_text("# My CV\n\nPython developer with 5 years experience.", encoding="utf-8")

    result = extract_text(f)

    assert "Python developer" in result
    assert "My CV" in result


def test_extract_text_txt(tmp_path: Path) -> None:
    f = tmp_path / "notes" / "notes.txt"
    f.parent.mkdir(parents=True)
    f.write_text("plain text content", encoding="utf-8")

    assert extract_text(f) == "plain text content"


# ---------------------------------------------------------------------------
# extract_text — PDF
# ---------------------------------------------------------------------------


def test_extract_text_pdf_minimal(tmp_path: Path) -> None:
    pdf_path = tmp_path / "resume" / "cv.pdf"
    pdf_path.parent.mkdir(parents=True)
    pdf_path.write_bytes(_build_minimal_pdf("Test PDF content"))

    result = extract_text(pdf_path)

    assert isinstance(result, str)
    assert len(result) > 0


def test_extract_text_pdf_empty_pages(tmp_path: Path) -> None:
    pdf_path = tmp_path / "empty.pdf"
    pdf_path.write_bytes(_build_empty_pdf())

    result = extract_text(pdf_path)

    assert result == ""


# ---------------------------------------------------------------------------
# extract_text — DOCX
# ---------------------------------------------------------------------------


def test_extract_text_docx(tmp_path: Path) -> None:
    pytest.importorskip("docx")
    import docx  # noqa: PLC0415

    docx_path = tmp_path / "projects" / "case_study.docx"
    docx_path.parent.mkdir(parents=True)
    doc = docx.Document()
    doc.add_paragraph("First paragraph about embedded systems.")
    doc.add_paragraph("Second paragraph about RTOS.")
    doc.save(str(docx_path))

    result = extract_text(docx_path)

    assert "First paragraph" in result
    assert "Second paragraph" in result


# ---------------------------------------------------------------------------
# extract_text — JSON
# ---------------------------------------------------------------------------


def test_extract_text_json_flat(tmp_path: Path) -> None:
    data = {"name": "Alice", "title": "Senior Engineer", "skills": ["Python", "Go"]}
    json_path = tmp_path / "resume" / "linkedin.json"
    json_path.parent.mkdir(parents=True)
    json_path.write_text(json.dumps(data), encoding="utf-8")

    result = extract_text(json_path)

    assert "Alice" in result
    assert "Senior Engineer" in result
    assert "Python" in result


def test_extract_text_json_nested(tmp_path: Path) -> None:
    data = {"profile": {"summary": "Backend engineer with Go expertise"}}
    json_path = tmp_path / "linkedin.json"
    json_path.write_text(json.dumps(data), encoding="utf-8")

    result = extract_text(json_path)

    assert "Backend engineer" in result


# ---------------------------------------------------------------------------
# extract_text — error path
# ---------------------------------------------------------------------------


def test_extract_text_unsupported_extension(tmp_path: Path) -> None:
    bad_file = tmp_path / "archive.zip"
    bad_file.write_bytes(b"PK fake zip")

    with pytest.raises(ValueError, match=r"\.zip"):
        extract_text(bad_file)


# ---------------------------------------------------------------------------
# identify_domain — happy paths
# ---------------------------------------------------------------------------


def test_identify_domain_embedded_single(tmp_raw_dir: Path) -> None:
    text = "We use RTOS and firmware for ARM Cortex microcontrollers."
    result = identify_domain(text)
    assert result == ["embedded"]


def test_identify_domain_multi_domain(tmp_raw_dir: Path) -> None:
    text = "This project uses RTOS for firmware on ARM, plus MQTT and ESP32 for IoT telemetry."
    result = identify_domain(text)
    assert "embedded" in result
    assert "iot" in result
    assert len(result) >= 2


def test_identify_domain_case_insensitive(tmp_raw_dir: Path) -> None:
    # lowercase "rtos" must still match the "embedded" domain
    result = identify_domain("we build rtos-based firmware for arm cortex devices")
    assert "embedded" in result


# ---------------------------------------------------------------------------
# identify_domain — fallback to "general"
# ---------------------------------------------------------------------------


def test_identify_domain_no_match_returns_general() -> None:
    result = identify_domain("This text has no technical keywords at all.")
    assert result == ["general"]


def test_identify_domain_empty_string_returns_general() -> None:
    assert identify_domain("") == ["general"]


# ---------------------------------------------------------------------------
# DOMAIN_KEYWORDS structure
# ---------------------------------------------------------------------------


def test_domain_keywords_contains_general() -> None:
    """'general' must be present as the explicit fallback domain."""
    assert "general" in DOMAIN_KEYWORDS


def test_domain_keywords_general_has_empty_keywords() -> None:
    """'general' domain has no keywords — it is never matched by the loop."""
    assert DOMAIN_KEYWORDS["general"] == []


def test_domain_keywords_all_domains_have_lists() -> None:
    for domain, keywords in DOMAIN_KEYWORDS.items():
        assert isinstance(keywords, list), f"Domain {domain!r} keywords must be a list"


# ---------------------------------------------------------------------------
# wiki scaffolding (general.md created by memory setup)
# ---------------------------------------------------------------------------


def test_scaffold_wiki_creates_general_md(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """_scaffold_wiki_structure() must create wiki/domains/general.md."""
    monkeypatch.chdir(tmp_path)
    from memory.cli import _scaffold_wiki_structure  # noqa: PLC0415

    _scaffold_wiki_structure()

    general_md = tmp_path / "wiki" / "domains" / "general.md"
    assert general_md.exists(), "wiki/domains/general.md must be created by scaffolding"
    content = general_md.read_text(encoding="utf-8")
    assert "general" in content.lower()


def test_scaffold_wiki_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Calling _scaffold_wiki_structure() twice does not overwrite existing general.md."""
    monkeypatch.chdir(tmp_path)
    from memory.cli import _scaffold_wiki_structure  # noqa: PLC0415

    _scaffold_wiki_structure()
    general_md = tmp_path / "wiki" / "domains" / "general.md"
    general_md.write_text("# Custom content\n", encoding="utf-8")

    _scaffold_wiki_structure()

    assert general_md.read_text(encoding="utf-8") == "# Custom content\n"
