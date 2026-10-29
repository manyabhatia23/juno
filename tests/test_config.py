"""Tests for agora.config: default model routing."""

from __future__ import annotations

from agora.config import DEFAULT_API_MODEL_IDS, Config


def test_default_routing_puts_conversation_roles_on_haiku(tmp_path) -> None:
    """Respondent and moderator default to haiku; analyst and writer stay on sonnet."""
    cfg = Config(project_dir=tmp_path)
    assert cfg.model_for("respondent") == "haiku"
    assert cfg.model_for("moderator") == "haiku"
    assert cfg.model_for("analyst") == "sonnet"
    assert cfg.model_for("writer") == "sonnet"
    assert cfg.api_model_for("respondent") == DEFAULT_API_MODEL_IDS["haiku"]
