from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.services.maintenance import init_db
from corebrain.utils.files import ensure_workspace


MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def test_init_and_workspace(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    db_path = workspace / "data" / "corebrain.db"
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    assert cfg.workspace.exists()
    assert cfg.sqlite_path.exists()
