from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from corebrain.config import Config, load_config
from corebrain.db import connect
from corebrain.services import ensure_workspace_tree
from corebrain.utils.files import ensure_workspace


@contextmanager
def open_runtime():
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    conn = connect(cfg.sqlite_path)
    try:
        yield cfg, conn
    finally:
        conn.close()


@contextmanager
def open_brain_runtime():
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    ensure_workspace_tree(cfg.workspace)
    conn = connect(cfg.sqlite_path)
    try:
        yield cfg, conn
    finally:
        conn.close()


def pages_dir(cfg: Config) -> Path:
    return cfg.workspace / "brain" / "pages"
