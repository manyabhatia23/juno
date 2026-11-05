"""Tests for reading a company's look from its website (:mod:`agora.brand`)."""

from __future__ import annotations

from agora.brand import candidate_sites, extract_brand, readable_on_white

_HTML = """
<html><head>
<title>Acme | Home</title>
<meta name="theme-color" content="#ffffff">
<meta property="og:site_name" content="Acme">
<link rel="icon" href="/favicon.ico">
<link rel="apple-touch-icon" href="/touch.png">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Playfair+Display:wght@400&family=Inter">
<style>
  body { font-family: "Acme Sans", Helvetica, Arial, sans-serif; color: #111111; }
  .btn { background: #e4002b; } .link { color: #e4002b; } .tag { color: rgb(0, 102, 204); }
</style>
</head><body></body></html>
"""


def test_extract_brand_picks_accent_fonts_and_logo() -> None:
    brand = extract_brand(_HTML, "https://acme.example/", ["h1 { font-family: 'Acme Serif'; }"])
    assert brand["accent"] == "#e4002b"  # white theme-color is ignored, most-used colour wins
    assert brand["fonts"][0] == "Acme Sans"
    assert "Acme Serif" in brand["fonts"]
    assert brand["google_fonts"] == ["Playfair Display", "Inter"]
    assert brand["logo"] == "https://acme.example/touch.png"
    assert brand["name"] == "Acme"


def test_readable_on_white_darkens_light_colours() -> None:
    assert readable_on_white("#1f1f1f") == "#1f1f1f"
    light = readable_on_white("#ffcc00")
    assert light != "#ffcc00"


def test_candidate_sites_prefers_evidence_domains() -> None:
    sites = candidate_sites("Dyson", ["https://www.trustpilot.com/x", "https://www.dyson.co.uk/p"])
    assert sites[0] == "https://www.dyson.co.uk/"
    assert "https://www.dyson.com/" in sites


def test_lookalike_fonts() -> None:
    from agora.brand import lookalike

    assert lookalike(["DysonFutura"], []) == "Jost"
    assert lookalike(["Apercu"], ["Playfair Display"]) == "Playfair Display"
    assert lookalike(["Mystery Grotesk"], []) == "Inter"
    assert lookalike([], []) is None
