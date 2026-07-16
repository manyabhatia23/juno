"""Local file ingestion into :class:`agora.types.Evidence` items.

Supports plain text (``.txt``, ``.md``) as one evidence item per file, and
CSV (``.csv``) as one evidence item per data row.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path

from agora.types import Evidence

_TEXT_EXTENSIONS = {".txt", ".md"}
_CSV_EXTENSIONS = {".csv"}


def _ingest_text_file(path: Path) -> Evidence:
    """Build one Evidence item from a plain text or markdown file.

    Parameters
    ----------
    path : Path
        Path to the ``.txt`` or ``.md`` file.

    Returns
    -------
    Evidence
        One evidence item holding the file's full content.
    """
    text = path.read_text(encoding="utf-8")
    return Evidence(
        id="",
        source_type="upload",
        text=text,
        url=None,
        title=path.name,
        author_kind="first_party",
        license_tier="green",
    )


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
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames) if reader.fieldnames else []
        rows = list(reader)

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
        Files to ingest. Supported extensions are ``.txt``, ``.md``
        (one item per file) and ``.csv`` (one item per data row).

    Returns
    -------
    list of Evidence
        Evidence items produced from all given paths, in order.

    Raises
    ------
    FileNotFoundError
        If a given path does not exist.
    ValueError
        If a given path has an unsupported extension.
    """
    items: list[Evidence] = []
    for raw_path in paths:
        path = Path(raw_path)
        if not path.exists():
            raise FileNotFoundError(f"No such file: {path}")

        suffix = path.suffix.lower()
        if suffix in _TEXT_EXTENSIONS:
            items.append(_ingest_text_file(path))
        elif suffix in _CSV_EXTENSIONS:
            items.extend(_ingest_csv_file(path))
        else:
            raise ValueError(f"Unsupported file extension: {suffix}")

    return items
