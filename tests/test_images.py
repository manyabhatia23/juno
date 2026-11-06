"""The picture finder: share images, Wikidata portfolios (network mocked)."""

from __future__ import annotations

import pytest

from agora import images


def test_share_image_is_made_absolute() -> None:
    html = '<head><meta property="og:image" content="/pics/a.jpg"></head>'
    assert images.share_image(html, "https://shop.example/p/1") == "https://shop.example/pics/a.jpg"
    assert images.share_image("<head></head>", "https://shop.example/") is None


def test_brand_portfolio_reads_products_logo_and_site(monkeypatch: pytest.MonkeyPatch) -> None:
    """The company entity is picked by its description; products keep photos first."""

    def claim(value: object) -> dict[str, object]:
        return {"mainsnak": {"datavalue": {"value": value}}}

    def fake(params: dict[str, object]) -> dict[str, object]:
        if params["action"] == "wbsearchentities":
            return {
                "search": [
                    {"id": "Q2", "label": "Acme", "description": "given name"},
                    {"id": "Q1", "label": "Acme", "description": "American toy company"},
                ]
            }
        if params["ids"] == "Q1":
            return {
                "entities": {
                    "Q1": {
                        "claims": {
                            "P154": [claim("Acme wordmark.svg"), claim("Acme logo.svg")],
                            "P856": [claim("https://acme.example")],
                            "P1056": [claim({"id": "Q10"}), claim({"id": "Q11"})],
                        }
                    }
                }
            }
        return {
            "entities": {
                "Q10": {"labels": {"en": {"value": "Plain thing"}}, "claims": {}},
                "Q11": {
                    "labels": {"en": {"value": "Rocket"}},
                    "descriptions": {"en": {"value": "toy rocket"}},
                    "claims": {"P18": [claim("Rocket photo.jpg")]},
                },
            }
        }

    monkeypatch.setattr(images, "_wikidata", fake)
    found = images.brand_portfolio("Acme")
    assert found["name"] == "Acme" and found["website"] == "https://acme.example"
    assert found["logo"].endswith("Acme_logo.svg?width=400")
    assert [p["name"] for p in found["products"]] == ["Rocket", "Plain thing"]
    assert "Rocket_photo.jpg" in found["products"][0]["image"]
    assert found["products"][1]["image"] is None


def test_find_images_returns_nothing_on_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise images.requests.ConnectionError("offline")

    monkeypatch.setattr(images.requests, "get", boom)
    assert images.find_images("anything") == []
    assert images.brand_portfolio("anything") == {}
