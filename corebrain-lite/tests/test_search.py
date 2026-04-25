from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.models import Entity
from corebrain.services.maintenance import init_db
from corebrain.services.ingest import upsert_entity
from corebrain.services.indexing import search
from corebrain.utils.files import ensure_workspace


MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n",
        encoding="utf-8",
    )


def test_search_after_entity_upsert(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))
    results = search("Acme")
    assert len(results) >= 1
    assert results[0]["target_id"] == "ent_1"
