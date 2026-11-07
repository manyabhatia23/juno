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


MENU_PAGE = """
<h2>Featured Favorites</h2>
<a href="/p/big"><figure><img src="https://cdn.example/big.png" alt=""></figure>
<div>Big Thing®</div></a>
<h2>Burgers</h2>
<a href="/p/big"><img src="https://cdn.example/big.png" alt="Big Thing"></a>
<a href="/p/small"><img src="/img/small.png" alt="Small Thing"></a>
<a href="/"><img src="/icons/logo.png" alt="Home page"></a>
<h2>Drinks</h2>
<a href="/p/cola"><img src="https://cdn.example/cola.svg" alt="Cola"></a>
<a href="/p/tea"><img src="https://cdn.example/tea.jpg" alt="Tea"></a>
"""


def test_site_range_reads_lines_and_skips_logos_and_marks() -> None:
    lines = images.site_range(MENU_PAGE, "https://acme.example/menu")
    by_name = {line["name"]: [i["name"] for i in line["items"]] for line in lines}
    assert by_name["Featured Favorites"] == ["Big Thing"]
    assert by_name["Burgers"] == ["Big Thing", "Small Thing"]
    assert by_name["Drinks"] == ["Tea"]


def test_official_range_uses_the_archive_when_the_site_refuses(monkeypatch) -> None:
    monkeypatch.setattr(images, "store_feed_range", lambda site: {})
    calls: list[str] = []

    def refuse(url):
        calls.append(url)
        raise images.BrandFetchError("403")

    class Page:
        content = MENU_PAGE.encode()
        encoding = "utf-8"

        def raise_for_status(self) -> None:
            return None

    monkeypatch.setattr(images, "_check_public", lambda url: None)
    monkeypatch.setattr(images, "_get", refuse)
    monkeypatch.setattr(images.requests, "get", lambda url, **kw: Page())
    found = images.official_range("https://acme.example", ["Big Thing"])
    assert calls[0] == "https://acme.example"
    assert found["read_from"] == "archive"
    assert found["hero"]["name"] == "Big Thing"
    assert [line["name"] for line in found["lines"]] == ["Burgers", "Drinks"]


def test_market_moves_a_locale_link() -> None:
    link = "https://x.example/ca/en-ca/menu.html"
    assert images._in_market(link, None) == "https://x.example/us/en-us/menu.html"
    assert images._in_market(link, "India") == "https://x.example/in/en-in/menu.html"


def test_a_page_of_stories_is_not_a_product_range(monkeypatch) -> None:
    monkeypatch.setattr(images, "store_feed_range", lambda site: {})
    page = """<h2>About</h2>
    <a href="/a"><img src="https://x.example/a.jpg" alt="What Makes Us Who We Are"></a>
    <a href="/b"><img src="https://x.example/b.jpg" alt="Your Privacy Choices"></a>
    <a href="/c"><img src="https://x.example/c.jpg" alt="Big Thing"></a>"""
    monkeypatch.setattr(images, "_read_site_page", lambda url: (page, "site"))
    assert images.official_range("https://x.example") == {}


def test_one_heading_over_many_tiles_makes_the_tiles_the_lines(monkeypatch) -> None:
    monkeypatch.setattr(images, "store_feed_range", lambda site: {})
    tiles = "".join(
        f'<a href="/{n}"><img src="https://x.example/{n}.jpg" alt="{n}"></a>'
        for n in ["Vacuums", "Hair care", "Air purifiers", "Lighting"]
    )
    monkeypatch.setattr(images, "_read_site_page", lambda url: (f"<h2>Gifts</h2>{tiles}", "site"))
    found = images.official_range("https://x.example")
    assert [line["name"] for line in found["lines"]] == [
        "Vacuums",
        "Hair care",
        "Air purifiers",
        "Lighting",
    ]


def test_a_shops_own_feed_gives_real_lines(monkeypatch) -> None:
    def product(title: str, kind: str) -> dict:
        return {
            "title": title,
            "product_type": kind,
            "handle": title.replace(" ", "-"),
            "images": [{"src": f"https://cdn.example/{title}.png"}],
        }

    class Feed:
        def json(self) -> dict:
            names = [("tint a", "Lip"), ("tint b", "Lip"), ("balm", "Lip"), ("glow", "Skin")]
            return {"products": [product(*n) for n in names] + [product("tee", "Merch")]}

    monkeypatch.setattr(images, "_check_public", lambda url: None)
    monkeypatch.setattr(images.requests, "get", lambda url, **kw: Feed())
    found = images.official_range("https://shop.example")
    assert [line["name"] for line in found["lines"]] == ["Lip", "Skin"]
    assert found["hero"]["name"] == "tint a" and found["read_from"] == "store"


def test_finds_the_real_wordmark_and_skips_product_shots() -> None:
    page = (
        '<img src="//x.example/files/eye-prep-rhode-logo-product-card_320x.jpg">'
        '<img src="//x.example/files/rhode-footer-logo_320x.png?v=1">'
        '<img src="//x.example/files/afterpay-logo.svg">'
    )
    found = images.wordmark_in_page(page, "rhode", "https://x.example/")
    assert found == "https://x.example/files/rhode-footer-logo_320x.png?v=1"
    assert images.wordmark_in_page(page, "kosas", "https://x.example/") is None
