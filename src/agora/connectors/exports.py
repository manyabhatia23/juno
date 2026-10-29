"""Recognise common client export files and tag each row with what it is.

``ingest file`` hands every ``.csv`` and ``.json`` file here first. A file is
recognised by its name and header row (CSV) or its structure (Instagram JSON);
each row or item becomes one evidence item whose ``source_type`` says what it
is (``instagram_comment``, ``amazon_review``, ``support_ticket``,
``survey_response``, ...). An unrecognised CSV returns ``None`` so the caller
falls back to plain per-row ingestion.

Privacy: columns that identify a person (names, emails, phone numbers, street
addresses, postcodes, IP addresses) are dropped before anything is stored, and
email addresses inside free text are replaced with ``[email removed]``. All of
this runs locally; nothing is sent anywhere.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agora.types import Evidence

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# Column-name fragments that identify a person; matched case-insensitively.
_PII_FRAGMENTS = (
    "email",
    "e-mail",
    "phone",
    "first name",
    "last name",
    "full name",
    "customer name",
    "reviewer",
    "requester",
    "author",
    "address",
    "street",
    "zip",
    "postal",
    "postcode",
    "ip address",
    "network id",
    "billing name",
    "shipping name",
    "user name",
    "username",
)


def scrub(text: str) -> str:
    """Replace email addresses in free text."""
    return _EMAIL_RE.sub("[email removed]", text)


def is_pii_column(name: str) -> bool:
    """True when a column header names personal data (see module docstring)."""
    lowered = name.strip().lower()
    return any(fragment in lowered for fragment in _PII_FRAGMENTS)


def _norm(headers: list[str]) -> set[str]:
    return {header.strip().lower() for header in headers if header}


def _first(row: dict[str, str], *names: str) -> str:
    """Return the first non-empty value among case-insensitive column ``names``."""
    lowered = {key.strip().lower(): value for key, value in row.items() if key}
    for name in names:
        value = (lowered.get(name) or "").strip()
        if value:
            return value
    return ""


def _kept_fields(row: dict[str, str], skip: set[str]) -> dict[str, str]:
    """Row values minus PII columns, ``skip`` columns and empty cells."""
    return {
        key.strip(): value.strip()
        for key, value in row.items()
        if key
        and value
        and value.strip()
        and not is_pii_column(key)
        and key.strip().lower() not in skip
    }


@dataclass(frozen=True)
class CsvFormat:
    """One recognised CSV export: how to spot it and how to turn a row into evidence."""

    name: str
    label: str
    source_type: str
    # (lower-cased filename, lower-cased header set, lower-cased first header)
    matches: Callable[[str, set[str], str], bool]
    text_of: Callable[[dict[str, str]], str]
    meta_columns: tuple[str, ...] = ()


def _text_with_title(title_cols: tuple[str, ...], body_cols: tuple[str, ...]):  # noqa: ANN202
    def text_of(row: dict[str, str]) -> str:
        title, body = _first(row, *title_cols), _first(row, *body_cols)
        return f"{title}\n\n{body}".strip() if title and title != body else body or title

    return text_of


def _all_fields(skip: tuple[str, ...]):  # noqa: ANN202
    skip_set = {name.lower() for name in skip}

    def text_of(row: dict[str, str]) -> str:
        return "\n".join(f"{k}: {v}" for k, v in _kept_fields(row, skip_set).items())

    return text_of


_FORMATS: tuple[CsvFormat, ...] = (
    CsvFormat(
        name="amazon_reviews",
        label="Amazon Seller Central reviews",
        source_type="amazon_review",
        matches=lambda fn, h, first: (
            bool(h & {"review text", "review body", "body", "content", "review"})
            and bool(h & {"rating", "star rating", "stars", "review rating"})
            and ("asin" in h or "amazon" in fn)
        ),
        text_of=_text_with_title(
            ("review title", "title", "headline"),
            ("review text", "review body", "body", "content", "review"),
        ),
        meta_columns=("asin", "rating", "star rating", "stars", "review date", "date"),
    ),
    CsvFormat(
        name="meta_business_suite",
        label="Meta Business Suite posts",
        source_type="meta_post",
        matches=lambda fn, h, first: (
            ("post id" in h or "permalink" in h)
            and bool(h & {"description", "title", "message"})
            and bool(h & {"reach", "reactions", "impressions", "likes", "publish time"})
        ),
        text_of=_text_with_title((), ("description", "message", "title")),
        meta_columns=(
            "permalink",
            "post type",
            "publish time",
            "reach",
            "impressions",
            "reactions",
            "likes",
            "comments",
            "shares",
            "saves",
        ),
    ),
    CsvFormat(
        name="shopify_orders",
        label="Shopify orders",
        source_type="shopify_order",
        matches=lambda fn, h, first: (
            "financial status" in h and bool(h & {"lineitem name", "total"})
        ),
        text_of=_all_fields(("id", "name")),
        meta_columns=("created at", "total", "financial status"),
    ),
    CsvFormat(
        name="shopify_customers",
        label="Shopify customers",
        source_type="shopify_customer",
        matches=lambda fn, h, first: (
            ("accepts email marketing" in h or "accepts marketing" in h)
            and bool(h & {"total spent", "total orders", "tags"})
        ),
        text_of=_all_fields(("customer id", "id", "accepts email marketing", "accepts marketing")),
        meta_columns=("total spent", "total orders", "country", "tags"),
    ),
    CsvFormat(
        name="support_tickets",
        label="Zendesk / Intercom tickets",
        source_type="support_ticket",
        matches=lambda fn, h, first: (
            (
                bool(h & {"ticket id", "conversation id"})
                or (
                    "id" in h
                    and any(hint in fn for hint in ("ticket", "zendesk", "intercom", "support"))
                )
            )
            and bool(
                h
                & {
                    "description",
                    "first message",
                    "body",
                    "conversation body",
                    "initial message",
                    "first contact reply",
                }
            )
            and bool(h & {"subject", "conversation title", "status", "priority", "satisfaction"})
        ),
        text_of=_text_with_title(
            ("subject", "conversation title", "title"),
            ("description", "first message", "body", "conversation body", "initial message"),
        ),
        meta_columns=("status", "priority", "satisfaction", "tags", "created at", "channel"),
    ),
    CsvFormat(
        name="survey",
        label="Typeform / Google Forms responses",
        source_type="survey_response",
        matches=lambda fn, h, first: (
            "submit date (utc)" in h
            or ("network id" in h and "#" in h)
            or (first == "timestamp" and len(h) >= 2)
        ),
        text_of=_all_fields(
            (
                "#",
                "timestamp",
                "submit date (utc)",
                "start date (utc)",
                "stage date (utc)",
                "network id",
                "response type",
                "tags",
            )
        ),
        meta_columns=("timestamp", "submit date (utc)"),
    ),
)


def detect_csv_format(path: Path, headers: list[str]) -> CsvFormat | None:
    """Return the export format a CSV matches, or ``None`` for an unknown CSV."""
    filename = path.name.lower()
    normalized = _norm(headers)
    first = headers[0].strip().lower() if headers else ""
    for fmt in _FORMATS:
        if fmt.matches(filename, normalized, first):
            return fmt
    return None


def csv_rows_to_evidence(path: Path, fmt: CsvFormat, rows: list[dict[str, str]]) -> list[Evidence]:
    """Turn the rows of a recognised CSV export into tagged evidence items."""
    items: list[Evidence] = []
    for index, row in enumerate(rows):
        text = scrub(fmt.text_of(row)).strip()
        if not text:
            continue
        lowered = {key.strip().lower(): value for key, value in row.items() if key}
        meta: dict[str, Any] = {
            column: lowered[column].strip()
            for column in fmt.meta_columns
            if (lowered.get(column) or "").strip() and not is_pii_column(column)
        }
        meta.update({"export_format": fmt.name, "file": path.name})
        items.append(_evidence(fmt.source_type, text, f"{path.name}#row{index}", meta))
    return items


def _evidence(source_type: str, text: str, title: str, meta: dict[str, Any]) -> Evidence:
    return Evidence(
        id="",
        source_type=source_type,
        text=text,
        url=None,
        title=title,
        author_kind="first_party",
        license_tier="green",
        meta=meta,
    )


# --------------------------------------------------------------------- Instagram


def _fix_mojibake(text: str) -> str:
    """Instagram exports UTF-8 text as Latin-1 escapes; undo that when it applies."""
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def _instagram_comments(data: Any) -> list[tuple[str, dict[str, Any]]]:
    """Comments from ``comments.json`` / ``post_comments_1.json`` in either layout."""
    entries = data.get("comments_media_comments", []) if isinstance(data, dict) else data
    found: list[tuple[str, dict[str, Any]]] = []
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        smd = entry.get("string_map_data") or {}
        if isinstance(smd.get("Comment"), dict):
            text = smd["Comment"].get("value") or ""
            stamp = (smd.get("Time") or {}).get("timestamp")
            found.append((text, {"timestamp": stamp}))
        for item in entry.get("string_list_data") or []:
            if isinstance(item, dict) and item.get("value"):
                found.append((item["value"], {"timestamp": item.get("timestamp")}))
    return found


def _instagram_posts(data: Any) -> list[tuple[str, dict[str, Any]]]:
    """Captions from ``posts_1.json``."""
    found: list[tuple[str, dict[str, Any]]] = []
    for post in data if isinstance(data, list) else []:
        if not isinstance(post, dict):
            continue
        media = post.get("media") or [{}]
        caption = post.get("title") or (media[0].get("title") if media else "") or ""
        stamp = post.get("creation_timestamp") or (
            media[0].get("creation_timestamp") if media else None
        )
        found.append((caption, {"timestamp": stamp}))
    return found


def _instagram_messages(data: Any) -> list[tuple[str, dict[str, Any]]]:
    """Message text from ``messages/inbox/<thread>/message_1.json`` (no sender names)."""
    found: list[tuple[str, dict[str, Any]]] = []
    for message in data.get("messages", []) if isinstance(data, dict) else []:
        if isinstance(message, dict) and message.get("content"):
            found.append((message["content"], {"timestamp_ms": message.get("timestamp_ms")}))
    return found


def ingest_instagram_json(path: Path) -> list[Evidence] | None:
    """Ingest a file from an Instagram data download, or ``None`` if it is not one.

    Recognised: ``comments.json`` and ``post_comments_*.json`` (comments),
    ``posts_*.json`` (post captions), and ``message_*.json`` inside a
    ``messages`` folder (direct messages; sender names are not kept).
    """
    name = path.name.lower()
    if name in {"comments.json"} or name.startswith("post_comments_"):
        kind, source_type, reader = "comments", "instagram_comment", _instagram_comments
    elif name.startswith("posts_"):
        kind, source_type, reader = "posts", "instagram_post", _instagram_posts
    elif name.startswith("message_") and "messages" in {part.lower() for part in path.parts}:
        kind, source_type, reader = "messages", "instagram_message", _instagram_messages
    else:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"could not read {path.name}: not valid JSON ({error})") from error
    items: list[Evidence] = []
    for index, (raw, extra) in enumerate(reader(data)):
        text = scrub(_fix_mojibake(str(raw))).strip()
        if not text:
            continue
        meta = {"export_format": f"instagram_{kind}", "file": path.name, **extra}
        items.append(_evidence(source_type, text, f"{path.name}#{kind[:-1]}{index}", meta))
    return items
