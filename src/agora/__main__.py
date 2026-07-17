"""Enable ``python -m agora`` to dispatch to the CLI entry point."""

from __future__ import annotations

from agora.cli import main

raise SystemExit(main())
