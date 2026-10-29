"""Local file ingestion into :class:`agora.types.Evidence` items.

Supports plain text (``.txt``, ``.md``), CSV (``.csv``, one evidence item per
data row; common client exports are recognised and tagged by
:mod:`agora.connectors.exports`), Instagram data-download JSON, and office/PDF
documents (``.docx``, ``.pdf``, ``.pptx``,
``.xlsx``), which Microsoft ``markitdown`` (MIT) converts to markdown before
they take the plain-text path.

Text longer than ``MAX_CHUNK_CHARS`` is split at paragraph boundaries into
several evidence items titled ``name#part<k>``; shorter files stay one item.
The chunk size matches the 800-character evidence snippet the brief and
persona prompts read (``agora.pipeline.brief._SNIPPET_CHARS``), so no part of
a long document is silently cut off downstream.
"""

from __future__ import annotations

import csv
import zipfile
from collections.abc import Iterable
from pathlib import Path

from agora.connectors.exports import (
    csv_rows_to_evidence,
    detect_csv_format,
    ingest_instagram_json,
)
from agora.types import Evidence

_TEXT_EXTENSIONS = {".txt", ".md"}
_CSV_EXTENSIONS = {".csv"}
_JSON_EXTENSIONS = {".json"}
_DOCUMENT_EXTENSIONS = {".docx", ".pdf", ".pptx", ".xlsx"}
SUPPORTED_EXTENSIONS = (
    _TEXT_EXTENSIONS | _CSV_EXTENSIONS | _JSON_EXTENSIONS | _DOCUMENT_EXTENSIONS
)

MAX_CHUNK_CHARS = 800


def _split_long_paragraph(paragraph: str, limit: int) -> list[str]:
    """Hard-split one over-long paragraph on whitespace into <= ``limit`` pieces."""
    pieces: list[str] = []
    current = ""
    for word in paragraph.split():
        while len(word) > limit:  # a single unbroken token longer than a chunk
            if current:
                pieces.append(current)
                current = ""
            pieces.append(word[:limit])
            word = word[limit:]
        candidate = f"{current} {word}" if current else word
        if len(candidate) > limit:
            pieces.append(current)
            current = word
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def chunk_text(text: str, limit: int = MAX_CHUNK_CHARS) -> list[str]:
    """Split text into chunks of at most ``limit`` chars at paragraph boundaries.

    Parameters
    ----------
    text : str
        Source text; paragraphs are separated by blank lines.
    limit : int, optional
        Maximum characters per chunk.

    Returns
    -------
    list of str
        Non-empty chunks in document order. Text within the limit is returned
        unchanged as a single chunk.
    """
    if len(text) <= limit:
        return [text] if text.strip() else []
    chunks: list[str] = []
    current = ""
    for paragraph in (part.strip() for part in text.split("\n\n")):
        if not paragraph:
            continue
        pieces = [paragraph] if len(paragraph) <= limit else _split_long_paragraph(
            paragraph, limit
        )
        for piece in pieces:
            candidate = f"{current}\n\n{piece}" if current else piece
            if len(candidate) > limit:
                chunks.append(current)
                current = piece
            else:
                current = candidate
    if current:
        chunks.append(current)
    return chunks


def _text_evidence(text: str, name: str, meta: dict | None = None) -> list[Evidence]:
    """Build evidence items for one document's text, chunking if long."""
    chunks = chunk_text(text)
    items: list[Evidence] = []
    for index, chunk in enumerate(chunks, start=1):
        title = name if len(chunks) == 1 else f"{name}#part{index}"
        items.append(
            Evidence(
                id="",
                source_type="upload",
                text=chunk,
                url=None,
                title=title,
                author_kind="first_party",
                license_tier="green",
                meta=dict(meta or {}),
            )
        )
    return items


def _ingest_text_file(path: Path) -> list[Evidence]:
    """Build evidence items from a plain text or markdown file.

    Parameters
    ----------
    path : Path
        Path to the ``.txt`` or ``.md`` file.

    Returns
    -------
    list of Evidence
        One item holding the full content, or several ``#part<k>`` chunks
        when the file is longer than ``MAX_CHUNK_CHARS``.
    """
    return _text_evidence(path.read_text(encoding="utf-8"), path.name)


def _convert_document(path: Path) -> str:
    """Convert an office or PDF document to markdown with ``markitdown``.

    Raises
    ------
    ValueError
        If ``markitdown`` is not installed or cannot read the file.
    """
    # markitdown falls back to a plain-text reader on a corrupt file, which
    # would ingest binary garbage; check the container signature first.
    if path.suffix.lower() == ".pdf":
        with path.open("rb") as handle:
            valid = handle.read(5) == b"%PDF-"
    else:
        valid = zipfile.is_zipfile(path)
    if not valid:
        raise ValueError(f"could not read {path.name}: it is not a valid {path.suffix} file")
    try:
        from markitdown import MarkItDown
    except ImportError as error:
        raise ValueError(
            "reading .docx/.pdf/.pptx/.xlsx files needs the markitdown package: "
            'pip install "markitdown[docx,pdf,pptx,xlsx]"'
        ) from error
    try:
        return MarkItDown(enable_plugins=False).convert(str(path)).text_content or ""
    except Exception as error:  # markitdown raises a variety of parser errors
        raise ValueError(f"could not read {path.name}: {error}") from error


def _ingest_document(path: Path) -> list[Evidence]:
    """Convert a document to markdown, then ingest it like a markdown file."""
    text = _convert_document(path).strip()
    if not text:
        raise ValueError(
            f"no text found in {path.name} (a scanned PDF needs OCR before it can be ingested)"
        )
    return _text_evidence(text, path.name, {"converted_from": path.suffix.lower().lstrip(".")})


def _ingest_csv_file(path: Path) -> list[Evidence]:
    """Build one Evidence item per data row of a CSV file.

    Parameters
    ----------
    path : Path
        Path to the ``.csv`` file.

    Returns
    -------
    list of Evidence
        One evidence item per data row, with ``text`` rendered as
        ``column: value`` lines.
    """
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames) if reader.fieldnames else []
        rows = list(reader)

    export = detect_csv_format(path, fieldnames)
    if export is not None:
        return csv_rows_to_evidence(path, export, rows)

    items: list[Evidence] = []
    for row_idx, row in enumerate(rows):
        columns = fieldnames if fieldnames else [f"col{i}" for i in range(len(row))]
        lines: list[str] = []
        for column in columns:
            value = row.get(column, "")
            lines.append(f"{column}: {value}")
        # DictReader stashes any extra, unnamed values under the None key
        # (restkey is unset, so this only triggers on ragged rows).
        extra_values = row.get(None)
        if extra_values:
            for extra_idx, extra_value in enumerate(extra_values):
                lines.append(f"col{len(columns) + extra_idx}: {extra_value}")
        items.append(
            Evidence(
                id="",
                source_type="upload",
                text="\n".join(lines),
                url=None,
                title=f"{path.name}#row{row_idx}",
                author_kind="first_party",
                license_tier="green",
            )
        )
    return items


def ingest_paths(paths: Iterable[str | Path]) -> list[Evidence]:
    """Ingest a collection of local files into Evidence items.

    Parameters
    ----------
    paths : iterable of str or Path
        Files to ingest. Supported extensions are ``.txt``, ``.md``,
        ``.docx``, ``.pdf``, ``.pptx``, ``.xlsx`` (one item per file, or
        per chunk when long) and ``.csv`` (one item per data row).

    Returns
    -------
    list of Evidence
        Evidence items produced from all given paths, in order.

    Raises
    ------
    FileNotFoundError
        If a given path does not exist.
    ValueError
        If a given path has an unsupported extension or cannot be converted.
    """
    items: list[Evidence] = []
    for raw_path in paths:
        path = Path(raw_path)
        if not path.exists():
            raise FileNotFoundError(f"No such file: {path}")

        suffix = path.suffix.lower()
        if suffix in _TEXT_EXTENSIONS:
            items.extend(_ingest_text_file(path))
        elif suffix in _CSV_EXTENSIONS:
            items.extend(_ingest_csv_file(path))
        elif suffix in _JSON_EXTENSIONS:
            exported = ingest_instagram_json(path)
            if exported is None:
                raise ValueError(
                    f"{path.name}: the only .json files Agora reads are from an Instagram "
                    "data download (comments.json, posts_1.json, messages/.../message_1.json)"
                )
            items.extend(exported)
        elif suffix in _DOCUMENT_EXTENSIONS:
            items.extend(_ingest_document(path))
        else:
            supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
            raise ValueError(f"Unsupported file extension: {suffix} (supported: {supported})")

    return items
