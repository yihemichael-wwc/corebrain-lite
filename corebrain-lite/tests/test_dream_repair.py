from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Entity
from corebrain.services.ingest import upsert_entity
from corebrain.services.maintenance import init_db
from corebrain.services.dream_repair import run_dream_repair
from corebrain.utils.files import ensure_workspace

MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n",
        encoding="utf-8",
    )


def test_dream_repair_fills_missing_summaries(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_a", canonical_name="Acme Seafoods", entity_type="organization"))
    conn = connect(cfg.sqlite_path)
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("INSERT INTO tasks (id, title, description, task_type, status, priority, domain, owner_entity_id, related_entity_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))", ("task_a", "Follow up", "Check", "review", "pending", 2, "core", "ent_missing", "ent_a"))
        conn.commit()
    finally:
        conn.close()
    report = run_dream_repair()
    text = Path(report.report_path).read_text(encoding="utf-8")

    assert report.repaired_entities == 1
    assert report.repaired_tasks == 1
    assert "filled summary for ent_a" in text
    assert "cleared stale task refs for task_a" in text

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT summary FROM entities WHERE id='ent_a'").fetchone()
        assert row[0].startswith("Auto-generated placeholder summary")
        job_row = conn.execute("SELECT job_type, status FROM jobs WHERE id=?", (report.job_id,)).fetchone()
        assert job_row[0] == "dream_cycle_repair"
        assert job_row[1] == "done"
    finally:
        conn.close()
