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

    @property
    def db_path(self) -> Path:
        """Path of the project SQLite database."""
        return self.project_dir / DB_FILENAME

    def model_for(self, role: str) -> str:
        """Return the model alias routed for ``role``, falling back to default."""
        return self.models.get(role) or self.models.get("default", "sonnet")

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
        (self.project_dir / CONFIG_FILENAME).write_text(json.dumps(payload, indent=2) + "\n")
