"""Tests for adding your own sources through the API (:mod:`agora.sources_api`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import agora.sources_api as sources_api
from agora.server import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    project = tmp_path / "proj"
    project.mkdir()
    return TestClient(create_app(project, workspace=tmp_path / "ws"))


def test_upload_reads_files_and_rejects_unknown_types(client: TestClient, tmp_path: Path) -> None:
    response = client.post(
        "/api/sources/upload",
        files=[
            ("files", ("notes.txt", b"Customers say the battery dies after a year.", "text/plain")),
            ("files", ("../../evil.exe", b"MZ", "application/octet-stream")),
        ],
    )
    body = response.json()
    assert response.status_code == 200
    by_file = {f["file"]: f for f in body["files"]}
    assert by_file["notes.txt"]["added"] == 1
    assert "not supported" in by_file["evil.exe"]["error"]
    assert body["total"] == 1
    assert (tmp_path / "proj" / "uploads" / "notes.txt").is_file()
    assert not (tmp_path / "evil.exe").exists()

    listed = client.get("/api/sources").json()
    assert listed["total"] == 1
    assert listed["items"][0]["source_type"] == "upload"
    assert ".pdf" in listed["accepts"]


def test_add_link_stores_page_text(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    class Page:
        url = "https://news.example/story"
        headers = {"content-type": "text/html; charset=utf-8"}
        text = (
            "<html><head><title>Why people switch brands</title></head><body>"
            "<p>" + "Shoppers told us they switch when repairs cost too much. " * 4 + "</p>"
            "</body></html>"
        )

    monkeypatch.setattr(sources_api, "_get", lambda url: Page())
    body = client.post("/api/sources/link", json={"url": "news.example/story"}).json()
    assert body["title"] == "Why people switch brands"
    assert body["added"] == 1
    item = client.get("/api/sources").json()["items"][0]
    assert item["source_type"] == "web" and item["url"] == "https://news.example/story"


def test_add_link_refuses_pages_without_text(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Page:
        url = "https://empty.example/"
        headers = {"content-type": "text/html"}
        text = "<html><title>x</title><body></body></html>"

    monkeypatch.setattr(sources_api, "_get", lambda url: Page())
    response = client.post("/api/sources/link", json={"url": "https://empty.example/"})
    assert response.status_code == 422


def test_add_link_reports_unreachable_pages(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(url: str) -> None:
        raise sources_api.BrandFetchError("localhost is not a public website")

    monkeypatch.setattr(sources_api, "_get", refuse)
    response = client.post("/api/sources/link", json={"url": "http://localhost:8787"})
    assert response.status_code == 422 and "not a public website" in response.json()["detail"]
