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


def _enable_dotenv(monkeypatch, repo_root) -> None:
    """Re-enable .env loading (conftest disables it) with a scratch repo root."""
    import agora.config as config_module

    monkeypatch.delenv("AGORA_NO_DOTENV", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(config_module, "REPO_ROOT", repo_root)


def test_project_env_file_activates_api_client(tmp_path, monkeypatch) -> None:
    """ANTHROPIC_API_KEY in the project .env makes make_llm pick AnthropicClient."""
    from tests.test_api_client import _install_fake, _make_fake_anthropic

    from agora.llm import AnthropicClient, make_llm

    project = tmp_path / "proj"
    project.mkdir()
    (project / ".env").write_text("ANTHROPIC_API_KEY=sk-from-dotenv\n")
    _enable_dotenv(monkeypatch, tmp_path / "repo")
    _install_fake(monkeypatch, _make_fake_anthropic())

    cfg = Config.load(project)
    assert isinstance(make_llm(cfg), AnthropicClient)


def test_repo_root_env_file_is_read_and_project_wins(tmp_path, monkeypatch) -> None:
    """The repo-root .env is read too; the project .env takes priority."""
    import os

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".env").write_text("ANTHROPIC_API_KEY=sk-root\nAGORA_TEST_ONLY_ROOT=yes\n")
    project = tmp_path / "proj"
    project.mkdir()
    (project / ".env").write_text("ANTHROPIC_API_KEY=sk-project\n")
    _enable_dotenv(monkeypatch, repo)
    monkeypatch.delenv("AGORA_TEST_ONLY_ROOT", raising=False)

    Config.load(project)
    assert os.environ["ANTHROPIC_API_KEY"] == "sk-project"
    assert os.environ["AGORA_TEST_ONLY_ROOT"] == "yes"


def test_shell_environment_beats_env_file(tmp_path, monkeypatch) -> None:
    """A variable already set in the shell is never overridden by .env."""
    import os

    project = tmp_path / "proj"
    project.mkdir()
    (project / ".env").write_text("ANTHROPIC_API_KEY=sk-file\n")
    _enable_dotenv(monkeypatch, tmp_path / "repo")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-shell")

    Config.load(project)
    assert os.environ["ANTHROPIC_API_KEY"] == "sk-shell"


def test_no_dotenv_switch_disables_loading(tmp_path, monkeypatch) -> None:
    """With AGORA_NO_DOTENV set (as in tests), .env files are ignored."""
    import os

    project = tmp_path / "proj"
    project.mkdir()
    (project / ".env").write_text("ANTHROPIC_API_KEY=sk-file\n")
    Config.load(project)
    assert "ANTHROPIC_API_KEY" not in os.environ
