"""Tests for checking Instagram creators (:mod:`agora.creators`); network is faked."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agora import creators

PAGE = """<html><head>
<meta property="og:image" content="https://cdn.example/pic.jpg?a=1&amp;b=2" />
<meta property="og:title" content="Jo Bakes (&#064;jobakes) &#x2022; Instagram profile" />
<meta property="og:description" content="120K Followers, 80 Following, 900 Posts - See photos" />
<meta content="120K Followers - Jo Bakes (&#064;jobakes) on Instagram: &quot;Bread, daily.&quot;"
 name="description" />
</head></html>"""


class _Response:
    def __init__(
        self, status: int = 200, text: str = "", content: bytes = b"", kind: str = "text/html"
    ) -> None:
        self.status_code = status
        self.ok = status < 400
        self.text = text
        self.content = content
        self.headers = {"content-type": kind}


def test_clean_handle() -> None:
    assert creators.clean_handle("@JoBakes") == "jobakes"
    assert creators.clean_handle("https://www.instagram.com/jo.bakes/") == "jo.bakes"
    assert creators.clean_handle("not a handle!") is None
    assert creators.clean_handle("https://instagram.com/p/xyz") is None


def test_parse_profile_requires_the_same_handle() -> None:
    profile = creators.parse_profile(PAGE, "jobakes")
    assert profile is not None
    assert profile["name"] == "Jo Bakes" and profile["followers"] == "120K"
    assert profile["bio"] == "Bread, daily."
    assert profile["photo_source"] == "https://cdn.example/pic.jpg?a=1&b=2"
    assert creators.parse_profile(PAGE, "someoneelse") is None
    assert creators.parse_profile("<html><title>Instagram</title></html>", "jobakes") is None


def test_verify_saves_photo_and_rejects_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_get(url: str, **kwargs: Any) -> _Response:
        if url.startswith("https://cdn.example/"):
            return _Response(content=b"\xff\xd8jpeg", kind="image/jpeg")
        if url.endswith("/jobakes/"):
            assert kwargs["headers"]["User-Agent"] == creators.PREVIEW_AGENT
            return _Response(text=PAGE)
        return _Response(text="<html><title>Instagram</title></html>")

    monkeypatch.setattr(creators.requests, "get", fake_get)
    found = creators.verify_instagram("@jobakes", tmp_path)
    assert found is not None and found["photo"] is True
    assert found["url"] == "https://www.instagram.com/jobakes/"
    assert creators.photo_path(tmp_path, "jobakes") == tmp_path / "creators" / "jobakes.jpg"
    assert creators.verify_instagram("ghost_account", tmp_path) is None
    assert creators.photo_path(tmp_path, "ghost_account") is None
