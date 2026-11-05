"""Tests for the voice-call routes in :mod:`agora.voice_api`.

The LLM is a scripted :class:`~agora.llm.base.FakeLLM` and ElevenLabs is a
mocked ``requests.post``, so nothing here calls a paid service.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import requests
from fastapi.testclient import TestClient

import agora.server as server
import agora.voice_api as voice_api
from agora.llm.base import FakeLLM
from agora.server import create_app
from agora.voice_api import SPOKEN_STYLE, spoken_text, voice_id
from test_server import _seed


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    project = tmp_path / "proj"
    project.mkdir()
    _seed(project)
    return TestClient(create_app(project))


def test_call_replies_in_spoken_style_and_saves_to_chat(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    llm = FakeLLM(["Honestly? **Price** matters most [E:evi_1].", "Yeah, monthly is fine."])
    monkeypatch.setattr(server, "build_llm", lambda config, conn: llm)

    first = client.post("/api/personas/per_active/call", json={"message": "What matters?"})
    assert first.status_code == 200
    body = first.json()
    assert body["reply"] == "Honestly? **Price** matters most [E:evi_1]."
    assert body["spoken"] == "Honestly? Price matters most."
    assert "evi_1" in body["evidence_ids"]
    assert SPOKEN_STYLE in llm.calls[0]["system"]
    assert llm.calls[0]["role"] == "respondent"

    second = client.post(
        "/api/personas/per_active/call",
        json={"message": "Monthly or upfront?", "chat_id": body["chat_id"]},
    ).json()
    assert second["chat_id"] == body["chat_id"]
    assert len(second["turns"]) == 4

    saved = client.get("/api/personas/per_active/chat").json()
    assert [t["text"] for t in saved["turns"]][-1] == "Yeah, monthly is fine."


def test_written_chat_does_not_get_the_spoken_style(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    llm = FakeLLM(["A considered answer."])
    monkeypatch.setattr(server, "build_llm", lambda config, conn: llm)
    client.post("/api/personas/per_active/chat", json={"message": "Hi", "turns": []})
    assert SPOKEN_STYLE not in (llm.calls[0]["system"] or "")


def test_call_unknown_persona_and_foreign_chat(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "build_llm", lambda config, conn: FakeLLM(["Hi.", "Hi."]))
    assert client.post("/api/personas/ghost/call", json={"message": "hi"}).status_code == 404
    chat_id = client.post("/api/personas/per_active/call", json={"message": "hi"}).json()["chat_id"]
    other = client.post("/api/personas/per_draft/call", json={"message": "hi", "chat_id": chat_id})
    assert other.status_code == 400


def test_spoken_text_strips_tags_markdown_and_stage_directions() -> None:
    assert spoken_text("- *sighs* It broke [E:x] (laughs) twice [2].") == "It broke twice."
    assert spoken_text("## Heading\n`code` and __bold__") == "Heading code and bold"


def test_tts_status_and_missing_key(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    assert client.get("/api/tts/status").json()["available"] is False
    assert client.post("/api/tts", json={"text": "Hello"}).status_code == 503


def test_tts_proxies_to_elevenlabs_without_leaking_the_key(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ELEVENLABS_API_KEY", "sk-secret")
    monkeypatch.setenv("ELEVENLABS_VOICE_UK_MALE_OLDER", "custom123")
    seen: dict[str, Any] = {}

    class Upstream:
        status_code = 200
        content = b"ID3fake-mp3"

    def fake_post(url: str, **kwargs: Any) -> Upstream:
        seen["url"] = url
        seen.update(kwargs)
        return Upstream()

    monkeypatch.setattr(voice_api.requests, "post", fake_post)
    assert client.get("/api/tts/status").json() == {
        "available": True,
        "provider": "elevenlabs",
        "slots": sorted(voice_api.VOICE_SLOTS),
    }
    res = client.post("/api/tts", json={"text": "Hi there [E:x]", "voice": "uk_male_older"})
    assert res.status_code == 200
    assert res.headers["content-type"] == "audio/mpeg"
    assert res.content == b"ID3fake-mp3"
    assert seen["url"].endswith("/text-to-speech/custom123")
    assert seen["headers"]["xi-api-key"] == "sk-secret"
    assert seen["json"]["text"] == "Hi there"
    assert seen["json"]["model_id"] == "eleven_turbo_v2_5"


def test_tts_upstream_failure_hides_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ELEVENLABS_API_KEY", "sk-secret")

    class Upstream:
        status_code = 401
        content = b"bad key sk-secret"

    monkeypatch.setattr(voice_api.requests, "post", lambda url, **kw: Upstream())
    res = client.post("/api/tts", json={"text": "Hi"})
    assert res.status_code == 502
    assert "sk-secret" not in res.text

    def boom(url: str, **kw: Any) -> None:
        raise requests.ConnectionError("down sk-secret")

    monkeypatch.setattr(voice_api.requests, "post", boom)
    res = client.post("/api/tts", json={"text": "Hi"})
    assert res.status_code == 502 and "sk-secret" not in res.text


def test_tts_rejects_empty_and_long_text(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ELEVENLABS_API_KEY", "sk-secret")
    assert client.post("/api/tts", json={"text": "  [E:x] "}).status_code == 400
    assert client.post("/api/tts", json={"text": "word " * 400}).status_code == 400


def test_voice_id_falls_back_to_default_slot() -> None:
    assert voice_id("nonsense") == voice_api.VOICE_SLOTS[voice_api.DEFAULT_SLOT]
