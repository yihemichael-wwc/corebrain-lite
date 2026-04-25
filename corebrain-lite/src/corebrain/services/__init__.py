from __future__ import annotations

from pathlib import Path


def ensure_workspace_tree(base: Path):
    (base / "brain" / "pages" / "entities").mkdir(parents=True, exist_ok=True)
    (base / "brain" / "pages" / "tasks").mkdir(parents=True, exist_ok=True)
    (base / "brain" / "pages" / "conversations").mkdir(parents=True, exist_ok=True)
    (base / "brain" / "pages" / "reports").mkdir(parents=True, exist_ok=True)
    (base / "brain" / "pages" / "notes").mkdir(parents=True, exist_ok=True)
    (base / "data").mkdir(parents=True, exist_ok=True)
    (base / "logs").mkdir(parents=True, exist_ok=True)
    (base / "jobs").mkdir(parents=True, exist_ok=True)
