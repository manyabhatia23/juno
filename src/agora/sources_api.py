"""Routes for adding your own sources: list, upload files, add a web page.

Uploaded files are saved under ``<project>/uploads`` and read by the same
file reader as ``agora ingest file`` (documents, spreadsheets, CSV and
Instagram exports, text). A pasted link is fetched (public http(s) only),
converted to text and stored as one or more ``web`` evidence rows. Nothing
here calls a model.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Annotated, Any

import requests
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from pydantic import BaseModel

from agora.brand import BrandFetchError, _get
from agora.connectors.files import SUPPORTED_EXTENSIONS, chunk_text, ingest_paths
from agora.sources.quality import TIER_LABELS, domain_of, evidence_tier
from agora.store.db import connect
from agora.store.evidence import EvidenceStore
from agora.types import Evidence

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_DROP_RE = re.compile(r"<(script|style|noscript|svg|nav|footer|header)\b.*?</\1>", re.I | re.S)
_TAG_RE = re.compile(r"<[^>]+>")


class LinkRequest(BaseModel):
    """Body for ``POST /api/sources/link``."""

    url: str


def _safe_name(name: str) -> str:
    base = Path(name or "upload").name
    stem = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip(" .") or "upload"
    return stem[:120]


def page_text(html: str) -> tuple[str, str]:
    """Readable text and title from an HTML page (markitdown when available)."""
    match = _TITLE_RE.search(html)
    title = re.sub(r"\s+", " ", match.group(1)).strip() if match else ""
    try:
        from markitdown import MarkItDown

        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as handle:
            handle.write(html)
        try:
            text = MarkItDown(enable_plugins=False).convert(handle.name).text_content or ""
        finally:
            Path(handle.name).unlink(missing_ok=True)
    except Exception:  # markitdown missing or unable to parse: fall back to tag stripping
        text = _TAG_RE.sub(" ", _DROP_RE.sub(" ", html))
    text = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()
    return text, title


def register_source_routes(app: FastAPI) -> None:
    """Attach the source endpoints to ``app`` (uses ``app.state.config``)."""

    def project() -> Path:
        return Path(app.state.config.project_dir)

    @app.get("/api/sources")
    def sources(request: Request) -> dict[str, Any]:
        """Every evidence row, newest first, with type, quality tier and a snippet."""
        conn = connect(project() / "agora.db")
        try:
            store = EvidenceStore(conn)
            rows = store.recent(max(1, store.count()))
        finally:
            conn.close()
        return {
            "total": len(rows),
            "accepts": sorted(SUPPORTED_EXTENSIONS),
            "items": [
                {
                    "id": row.id,
                    "title": row.title or "Untitled",
                    "source_type": row.source_type,
                    "url": row.url,
                    "domain": domain_of(row.url) or None,
                    "tier": TIER_LABELS.get(evidence_tier(row), "unrated"),
                    "captured_at": row.captured_at,
                    "snippet": re.sub(r"\s+", " ", row.text or "")[:220],
                }
                for row in rows
            ],
        }

    @app.post("/api/sources/upload")
    async def upload(files: Annotated[list[UploadFile], File()]) -> dict[str, Any]:
        """Save uploaded files to the project and read them as evidence."""
        folder = project() / "uploads"
        folder.mkdir(parents=True, exist_ok=True)
        results = []
        conn = connect(project() / "agora.db")
        try:
            store = EvidenceStore(conn)
            for upload in files:
                name = _safe_name(upload.filename or "upload")
                suffix = Path(name).suffix.lower()
                if suffix not in SUPPORTED_EXTENSIONS:
                    results.append(
                        {
                            "file": name,
                            "added": 0,
                            "error": f"{suffix or 'this type'} is not supported",
                        }
                    )
                    continue
                data = await upload.read(MAX_UPLOAD_BYTES + 1)
                if len(data) > MAX_UPLOAD_BYTES:
                    results.append({"file": name, "added": 0, "error": "larger than 25 MB"})
                    continue
                path = folder / name
                path.write_bytes(data)
                try:
                    items = ingest_paths([path])
                except (OSError, ValueError) as error:
                    results.append({"file": name, "added": 0, "error": str(error)})
                    continue
                results.append({"file": name, "added": store.add(items), "parsed": len(items)})
            total = store.count()
        finally:
            conn.close()
        return {"files": results, "total": total}

    @app.post("/api/sources/link")
    def add_link(body: LinkRequest) -> dict[str, Any]:
        """Fetch a public web page and store its text as evidence."""
        url = body.url.strip()
        if url and not url.startswith(("http://", "https://")):
            url = f"https://{url}"
        try:
            page = _get(url)
        except (BrandFetchError, requests.RequestException) as error:
            raise HTTPException(
                status_code=422, detail=f"could not open that page: {error}"
            ) from error
        if "html" not in page.headers.get("content-type", "html"):
            raise HTTPException(
                status_code=422, detail="that link is not a web page; upload the file instead"
            )
        text, title = page_text(page.text[:3_000_000])
        if len(text) < 80:
            raise HTTPException(status_code=422, detail="no readable text found on that page")
        chunks = chunk_text(text)[:40]
        items = [
            Evidence(
                id="",
                source_type="web",
                text=chunk,
                url=page.url,
                title=(title or domain_of(page.url) or "Web page")
                + ("" if len(chunks) == 1 else f" (part {i})"),
                author_kind="unknown",
                license_tier="yellow",
                meta={"added_by": "user"},
            )
            for i, chunk in enumerate(chunks, start=1)
        ]
        conn = connect(project() / "agora.db")
        try:
            store = EvidenceStore(conn)
            added = store.add(items)
            total = store.count()
        finally:
            conn.close()
        return {
            "url": page.url,
            "title": title,
            "added": added,
            "parts": len(items),
            "total": total,
        }
