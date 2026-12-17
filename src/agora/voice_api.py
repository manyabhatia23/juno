"""Routes for live voice calls with personas (registered by :func:`create_app`).

``POST /api/personas/{id}/call`` is the chat endpoint tuned for speech: the
persona answers as they would on the phone (short, contractions, plain words),
grounded in the same evidence, and the exchange is saved to the same chat
history as the written interview. ``spoken`` is the reply with citation tags
and formatting removed, ready to read aloud.

``POST /api/tts`` turns text into natural speech through ElevenLabs when
``ELEVENLABS_API_KEY`` is set; without a key the browser's own voices are used
and ``GET /api/tts/status`` says so. The key is only ever sent to ElevenLabs.
"""

import os
import re
from typing import Any

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

SPOKEN_STYLE = """## This is a live phone call
You are on a voice call, so talk the way you actually speak out loud:
- Keep it short: one to three sentences, under about 60 words, unless asked for detail.
- Use contractions and everyday words. Start naturally ("Yeah," "Honestly," "Hmm, so")
  only now and then, never every time.
- No lists, headings, bullet points, markdown, emoji or stage directions.
- Do not cite evidence ids or say "according to"; just speak from your experience.
- React to what was just said before answering, like a real person would.
- Stay fully in character and stick to what you know; if unsure, say so plainly."""

ELEVENLABS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
ELEVENLABS_MODEL = "eleven_turbo_v2_5"
MAX_TTS_CHARS = 1200

# ElevenLabs premade voices by accent, gender and age band. Each can be
# overridden with ELEVENLABS_VOICE_<SLOT> (for example ELEVENLABS_VOICE_UK_FEMALE_YOUNGER).
VOICE_SLOTS: dict[str, str] = {
    "uk_female_younger": "Xb7hH8MSUJpSbSDYk0k2",  # Alice
    "uk_female_older": "pFZP5JQG7iQjIQuC4Bku",  # Lily
    "uk_male_younger": "onwK4e9ZLuTAKqWW03F9",  # Daniel
    "uk_male_older": "JBFqnCBsd6RMkjVDRZzb",  # George
    "us_female_younger": "cgSgspJ2msm6clMCkdW9",  # Jessica
    "us_female_older": "EXAVITQu4vr4xnSDxMaL",  # Sarah
    "us_male_younger": "cjVigY5qzO86Huf0OWal",  # Eric
    "us_male_older": "nPczCjzI2devNBz1zQrb",  # Brian
    "au_male_younger": "IKne3meq5aSn9XLyUdCD",  # Charlie
}
DEFAULT_SLOT = "us_female_younger"

_CITE_RE = re.compile(r"\s*\[(?:E:[^\]]*|\d+)\]")
_STAGE_RE = re.compile(r"\*[^*\n]{1,60}\*|\((?:laughs|sighs|pauses|smiles)[^)]*\)", re.IGNORECASE)


class CallRequest(BaseModel):
    """One spoken turn: same shape as the chat request."""

    message: str
    turns: list[dict[str, Any]] = []
    chat_id: str | None = None


class TTSRequest(BaseModel):
    """Text to speak and the voice slot (see :data:`VOICE_SLOTS`)."""

    text: str
    voice: str = DEFAULT_SLOT


def spoken_text(reply: str) -> str:
    """The reply as it should be said: no citation tags, markdown or stage directions."""
    text = reply.replace("**", "").replace("__", "").replace("`", "")
    text = _STAGE_RE.sub("", _CITE_RE.sub("", text))
    text = re.sub(r"^\s*[-*#>]+\s*", "", text, flags=re.MULTILINE)
    return re.sub(r"\s+", " ", text).strip()


def voice_id(slot: str) -> str:
    """The ElevenLabs voice id for a slot, honouring env overrides."""
    key = slot if slot in VOICE_SLOTS else DEFAULT_SLOT
    return os.environ.get(f"ELEVENLABS_VOICE_{key.upper()}") or VOICE_SLOTS[key]


def tts_available() -> bool:
    """True when an ElevenLabs key is configured."""
    return bool(os.environ.get("ELEVENLABS_API_KEY", "").strip())


def register_voice_routes(app: FastAPI) -> None:
    """Attach the voice-call endpoints to ``app``.

    Annotations here are evaluated eagerly (no ``from __future__ import
    annotations``) so FastAPI can resolve ``server.ConnDep`` from this scope.
    """
    # Imported here: agora.server imports this module while it is loading.
    from agora import server
    from agora.pipeline.interview import chat_reply
    from agora.store.chats import ChatStore, reply_evidence_ids
    from agora.store.personas import PersonaStore, interactive_block

    @app.post("/api/personas/{persona_id}/call")
    def persona_call(persona_id: str, body: CallRequest, conn: server.ConnDep) -> dict[str, Any]:
        """Advance a voice call by one exchange, answered in a natural spoken style.

        Saved to the same chat history as the written interview. Returns the
        chat payload plus ``spoken``: the reply cleaned for reading aloud.
        """
        persona = PersonaStore(conn).get(persona_id)
        if persona is None:
            raise HTTPException(status_code=404, detail=f"persona not found: {persona_id}")
        blocked = interactive_block(persona)
        if blocked:
            raise HTTPException(status_code=409, detail=blocked)
        chats = ChatStore(conn)
        if body.chat_id:
            owner = chats.persona_id(body.chat_id)
            if owner is not None and owner != persona_id:
                raise HTTPException(status_code=400, detail="chat belongs to another persona")
            chat_id = body.chat_id
            turns = [{"role": t["role"], "text": t["text"]} for t in chats.turns(chat_id)]
        else:
            chat_id = chats.new_chat_id()
            turns = list(body.turns)
        llm = server.build_llm(app.state.config, conn)
        reply, turns, basis = chat_reply(llm, persona, turns, body.message, style=SPOKEN_STYLE)
        evidence_ids = reply_evidence_ids(conn, basis)
        chats.append(chat_id, persona_id, "moderator", body.message)
        chats.append(chat_id, persona_id, "persona", reply, evidence_ids)
        return {
            "reply": reply,
            "spoken": spoken_text(reply),
            "turns": turns,
            "chat_id": chat_id,
            "evidence_ids": evidence_ids,
        }

    @app.get("/api/tts/status")
    def tts_status() -> dict[str, Any]:
        """Whether studio voices (ElevenLabs) are available, and the voice slots."""
        available = tts_available()
        return {
            "available": available,
            "provider": "elevenlabs" if available else None,
            "slots": sorted(VOICE_SLOTS),
        }

    @app.post("/api/tts")
    def tts(body: TTSRequest) -> Response:
        """Speak ``text`` with an ElevenLabs voice; 503 when no key is set."""
        text = spoken_text(body.text)
        if not text:
            raise HTTPException(status_code=400, detail="text is empty")
        if len(text) > MAX_TTS_CHARS:
            raise HTTPException(status_code=400, detail=f"text over {MAX_TTS_CHARS} characters")
        key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
        if not key:
            raise HTTPException(status_code=503, detail="no ELEVENLABS_API_KEY configured")
        try:
            upstream = requests.post(
                ELEVENLABS_URL.format(voice_id=voice_id(body.voice)),
                headers={"xi-api-key": key, "Accept": "audio/mpeg"},
                json={
                    "text": text,
                    "model_id": ELEVENLABS_MODEL,
                    "voice_settings": {"stability": 0.4, "similarity_boost": 0.8, "style": 0.3},
                },
                timeout=30,
            )
        except requests.RequestException as error:
            raise HTTPException(
                status_code=502, detail=f"voice service unreachable: {type(error).__name__}"
            ) from None
        if upstream.status_code != 200:
            raise HTTPException(
                status_code=502, detail=f"voice service returned status {upstream.status_code}"
            )
        return Response(upstream.content, media_type="audio/mpeg")
