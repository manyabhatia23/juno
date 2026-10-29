"""Credentials for the optional social sources, read from the environment.

``.env`` files are loaded into ``os.environ`` by ``Config.load``, so every
helper here reads ``os.environ`` only. Nothing in this module ever returns or
prints a key value to the user; ``source_key_status`` reports found / missing.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class SourceKeys:
    """One optional source and the environment variables it needs."""

    name: str
    label: str
    env_vars: tuple[str, ...]
    how_to: str


SOURCE_KEYS: tuple[SourceKeys, ...] = (
    SourceKeys(
        name="reddit",
        label="Reddit",
        env_vars=("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET"),
        how_to=(
            'reddit.com/prefs/apps -> "create app", type "script", redirect uri '
            "http://localhost; the id is under the app name, the secret is labelled secret"
        ),
    ),
    SourceKeys(
        name="youtube",
        label="YouTube",
        env_vars=("YOUTUBE_API_KEY",),
        how_to=(
            "console.cloud.google.com -> enable YouTube Data API v3 -> "
            "Credentials -> create an API key"
        ),
    ),
    SourceKeys(
        name="instagram",
        label="Instagram",
        env_vars=("INSTAGRAM_ACCESS_TOKEN", "INSTAGRAM_USER_ID"),
        how_to=(
            "your own Professional account only: developers.facebook.com -> create app -> "
            "add the Instagram product -> Graph API Explorer -> generate a token with "
            "instagram_basic, instagram_manage_comments, instagram_manage_insights -> "
            "exchange it for a long-lived token (see docs/WHAT_TO_UPLOAD.md)"
        ),
    ),
)

SOURCE_KEY_VARS: tuple[str, ...] = tuple(var for source in SOURCE_KEYS for var in source.env_vars)


def _env(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None


def missing_vars(source: SourceKeys) -> list[str]:
    """Return the environment variables ``source`` needs that are not set."""
    return [var for var in source.env_vars if _env(var) is None]


def source_key_status() -> list[tuple[SourceKeys, list[str]]]:
    """Return each source with its missing variables (empty when configured)."""
    return [(source, missing_vars(source)) for source in SOURCE_KEYS]


def reddit_credentials() -> tuple[str, str] | None:
    """Return ``(client_id, client_secret)`` when both are set, else ``None``."""
    client_id, secret = _env("REDDIT_CLIENT_ID"), _env("REDDIT_CLIENT_SECRET")
    return (client_id, secret) if client_id and secret else None


def youtube_api_key() -> str | None:
    """Return ``YOUTUBE_API_KEY`` when set, else ``None``."""
    return _env("YOUTUBE_API_KEY")



def instagram_credentials() -> tuple[str, str] | None:
    """Return ``(access_token, user_id)`` when both are set, else ``None``."""
    token, user_id = _env("INSTAGRAM_ACCESS_TOKEN"), _env("INSTAGRAM_USER_ID")
    return (token, user_id) if token and user_id else None
