"""Tests for .docx/.pdf/.pptx/.xlsx ingestion via markitdown and text chunking."""

from __future__ import annotations

from pathlib import Path

import pytest

from agora import cli
from agora.connectors.files import MAX_CHUNK_CHARS, chunk_text, ingest_paths


def _minimal_pdf(path: Path, text: str) -> None:
    """Write a one-page PDF with a single line of Helvetica text."""
    stream = f"BT /F1 18 Tf 20 100 Td ({text}) Tj ET".encode()
    bodies = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(bodies, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(bodies) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(bodies) + 1,
        xref,
    )
    path.write_bytes(out)


def test_docx_is_converted_to_markdown(tmp_path: Path) -> None:
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_heading("Survey notes", 1)
    document.add_paragraph("Customers love the matte finish.")
    path = tmp_path / "notes.docx"
    document.save(path)

    [item] = ingest_paths([path])
    assert item.title == "notes.docx"
    assert "# Survey notes" in item.text
    assert "matte finish" in item.text
    assert item.source_type == "upload"
    assert item.meta["converted_from"] == "docx"


def test_xlsx_and_pptx_are_converted(tmp_path: Path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    pptx = pytest.importorskip("pptx")
    workbook = openpyxl.Workbook()
    workbook.active.append(["question", "answer"])
    workbook.active.append(["favourite finish", "matte"])
    xlsx_path = tmp_path / "survey.xlsx"
    workbook.save(xlsx_path)
    deck = pptx.Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = "Audience"
    slide.placeholders[1].text = "Gen Z discovers on TikTok"
    pptx_path = tmp_path / "deck.pptx"
    deck.save(pptx_path)

    sheet, slides = ingest_paths([xlsx_path, pptx_path])
    assert "| favourite finish | matte |" in sheet.text
    assert "Gen Z discovers on TikTok" in slides.text


def test_pdf_is_converted(tmp_path: Path) -> None:
    path = tmp_path / "report.pdf"
    _minimal_pdf(path, "Hello PDF evidence")
    [item] = ingest_paths([path])
    assert "Hello PDF evidence" in item.text


def test_unreadable_document_raises_value_error(tmp_path: Path) -> None:
    path = tmp_path / "broken.docx"
    path.write_bytes(b"not a zip")
    with pytest.raises(ValueError, match="broken.docx"):
        ingest_paths([path])


def test_long_markdown_is_chunked_on_paragraphs(tmp_path: Path) -> None:
    paragraphs = [f"Paragraph {i}. " + "word " * 60 for i in range(10)]
    path = tmp_path / "long.md"
    path.write_text("\n\n".join(paragraphs), encoding="utf-8")

    items = ingest_paths([path])
    assert len(items) > 1
    assert [item.title for item in items][:2] == ["long.md#part1", "long.md#part2"]
    assert all(len(item.text) <= MAX_CHUNK_CHARS for item in items)
    joined = " ".join(item.text for item in items)
    for i in range(10):
        assert f"Paragraph {i}." in joined


def test_chunk_text_short_text_unchanged_and_hard_splits_giant_paragraph() -> None:
    assert chunk_text("short") == ["short"]
    assert chunk_text("   ") == []
    giant = "x" * 2000
    pieces = chunk_text(giant, limit=500)
    assert all(len(piece) <= 500 for piece in pieces)
    assert "".join(pieces) == giant


def test_cli_ingest_file_accepts_docx(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    docx = pytest.importorskip("docx")
    project = tmp_path / "proj"
    assert cli.main(["init", "-p", str(project)]) == 0
    document = docx.Document()
    document.add_paragraph("Interview: the price feels fair.")
    path = tmp_path / "interview.docx"
    document.save(path)
    assert cli.main(["ingest", "file", "-p", str(project), str(path)]) == 0
    assert "Ingested 1 new evidence item(s)" in capsys.readouterr().out
