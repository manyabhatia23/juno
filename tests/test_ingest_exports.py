"""Tests for client export recognition in ``ingest file`` (BRIEF_SOURCES task 3.1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from agora.connectors.files import ingest_paths

FIXTURES = Path(__file__).parent / "fixtures" / "exports"
PII = (
    "ana@example.com",
    "jo@example.com",
    "Ana Ruiz",
    "Jo Bloggs",
    "Sam Lee",
    "+4477",
    "1 High St",
)


def _one(name: str):  # noqa: ANN202
    items = ingest_paths([FIXTURES / name])
    blob = "\n".join(item.text + repr(item.meta) for item in items)
    for value in PII:
        assert value not in blob, f"{value!r} leaked from {name}"
    return items


def test_amazon_reviews() -> None:
    items = _one("amazon_reviews.csv")
    assert [item.source_type for item in items] == ["amazon_review", "amazon_review"]
    assert items[0].text.startswith("Died fast\n\nMy Airwrap stopped at 10 months.")
    assert "[email removed]" in items[0].text
    assert items[0].meta["rating"] == "1"
    assert items[0].meta["asin"] == "B0ABC"
    assert items[0].meta["export_format"] == "amazon_reviews"
    assert items[0].title == "amazon_reviews.csv#row0"


def test_meta_business_suite_posts() -> None:
    (item,) = _one("meta_posts.csv")
    assert item.source_type == "meta_post"
    assert item.text == "Our new Airwrap colourway is here"
    assert item.meta["reach"] == "52000"
    assert item.meta["permalink"] == "https://facebook.com/p/111"


def test_shopify_customers_and_orders_drop_personal_data() -> None:
    (customer,) = _one("customers_export.csv")
    assert customer.source_type == "shopify_customer"
    assert "City: Leeds" in customer.text
    assert "Note: Asked about battery replacement" in customer.text
    (order,) = _one("orders_export.csv")
    assert order.source_type == "shopify_order"
    assert "Lineitem name: Airwrap Multi-styler" in order.text
    assert "Notes: Gift wrap please" in order.text


def test_support_tickets() -> None:
    (ticket,) = _one("zendesk_tickets.csv")
    assert ticket.source_type == "support_ticket"
    assert ticket.text.startswith("Battery not charging\n\nBought in March")
    assert ticket.meta["satisfaction"] == "bad"


def test_typeform_and_google_forms() -> None:
    (typeform,) = _one("typeform.csv")
    assert typeform.source_type == "survey_response"
    assert typeform.text == (
        "What made you choose us?: The design\nWhat almost stopped you?: The price"
    )
    (forms,) = _one("google_forms.csv")
    assert forms.source_type == "survey_response"
    assert "How did you hear about us?: Instagram" in forms.text
    assert "Timestamp" not in forms.text


def test_unknown_csv_falls_back_to_per_row_upload() -> None:
    (item,) = ingest_paths([FIXTURES / "products.csv"])
    assert item.source_type == "upload"
    assert item.text == "id: 1\ndescription: Widget A\nstatus: active"


def test_instagram_download_files() -> None:
    folder = FIXTURES / "instagram"
    (comment,) = _one("instagram/comments.json")
    assert comment.source_type == "instagram_comment"
    assert comment.text == "Obsessed with this colour \U0001f60d"  # Instagram's encoding undone
    (post,) = ingest_paths([folder / "posts_1.json"])
    assert post.source_type == "instagram_post"
    assert post.text == "Meet the new Airwrap"
    messages = _one("instagram/messages/inbox/glossy_123/message_1.json")
    assert [m.text for m in messages] == ["Does the Airwrap work on fine hair?"]
    assert messages[0].source_type == "instagram_message"


def test_other_json_is_refused_with_a_plain_message() -> None:
    with pytest.raises(ValueError, match="Instagram data download"):
        ingest_paths([FIXTURES / "instagram" / "settings.json"])
