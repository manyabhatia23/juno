"""Project configuration: paths, model routing, Claude CLI settings.

A project is a directory holding ``agora.db`` plus an optional ``agora.json``
override file. Model routing maps a role name (``respondent``, ``moderator``,
``analyst``, ``writer``) to a Claude CLI model alias; unknown roles fall back
to ``default``. Environment overrides use ``AGORA_MODEL_<ROLE>``.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MODELS: dict[str, str] = {
    "default": "sonnet",
    "respondent": "sonnet",
    "moderator": "sonnet",
    "analyst": "sonnet",
    "writer": "sonnet",
}

# Pinned model ids for reproducibility: aliases resolve to a fixed model
# generation, not a floating "-latest" tag. Bump these deliberately.
DEFAULT_API_MODEL_IDS: dict[str, str] = {
    "haiku": "claude-haiku-4-5",
    "sonnet": "claude-sonnet-4-5",
    "opus": "claude-opus-4-1",
}

CONFIG_FILENAME = "agora.json"
DB_FILENAME = "agora.db"


@dataclass
class Config:
    """Resolved settings for one Agora project."""

    project_dir: Path
    models: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_MODELS))
    claude_bin: str = "claude"
    timeout: float = 600.0
    cache: bool = True
    api_models: dict[str, str] = field(default_factory=dict)

    @property
    def db_path(self) -> Path:
        """Path of the project SQLite database."""
        return self.project_dir / DB_FILENAME

    def model_for(self, role: str) -> str:
        """Return the model alias routed for ``role``, falling back to default."""
        return self.models.get(role) or self.models.get("default", "sonnet")

    def api_model_for(self, role: str) -> str:
        """Return the full Anthropic API model id routed for ``role``.

        The role is resolved to a CLI alias via :meth:`model_for`, then the
        alias is mapped to an API model id through
        ``DEFAULT_API_MODEL_IDS`` overlaid with any ``api_models`` override.
        An alias with no table entry (for example a full model id supplied
        directly in routing) is returned unchanged.

        Parameters
        ----------
        role : str
            Pipeline role name.

        Returns
        -------
        str
            The Anthropic API model id.
        """
        alias = self.model_for(role)
        table = {**DEFAULT_API_MODEL_IDS, **self.api_models}
        return table.get(alias, alias)

    @classmethod
    def load(cls, project_dir: str | Path) -> Config:
        """Load config for ``project_dir``, applying file and env overrides.

        Parameters
        ----------
        project_dir : str or Path
            Project directory; created lazily by callers, not here.

        Returns
        -------
        Config
            Settings merged from defaults, ``agora.json``, and environment.
        """
        project_dir = Path(project_dir).expanduser()
        cfg = cls(project_dir=project_dir)
        config_file = project_dir / CONFIG_FILENAME
        if config_file.exists():
            data = json.loads(config_file.read_text())
            cfg.models.update(data.get("models", {}))
            cfg.claude_bin = data.get("claude_bin", cfg.claude_bin)
            cfg.timeout = float(data.get("timeout", cfg.timeout))
            cfg.cache = bool(data.get("cache", cfg.cache))
            cfg.api_models.update(data.get("api_models", {}))
        for key, value in os.environ.items():
            if key.startswith("AGORA_MODEL_") and value:
                cfg.models[key.removeprefix("AGORA_MODEL_").lower()] = value
        if os.environ.get("AGORA_CLAUDE_BIN"):
            cfg.claude_bin = os.environ["AGORA_CLAUDE_BIN"]
        return cfg

    def save(self) -> None:
        """Write the current settings to ``agora.json`` in the project dir."""
        self.project_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "models": self.models,
            "claude_bin": self.claude_bin,
            "timeout": self.timeout,
            "cache": self.cache,
        }
        if self.api_models:
            payload["api_models"] = self.api_models
        (self.project_dir / CONFIG_FILENAME).write_text(json.dumps(payload, indent=2) + "\n")
