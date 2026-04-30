from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.services.maintenance import init_db
from corebrain.services.dream_runner import run_dream_once
from corebrain.services.ingest import upsert_entity
from corebrain.models import Entity
from corebrain.utils.files import ensure_workspace

MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n",
        encoding="utf-8",
    )


def test_run_dream_once_executes_all_jobs(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id='ent_a', canonical_name='Vima Foods', entity_type='organization', summary='A'))
    upsert_entity(Entity(id='ent_b', canonical_name='Vima Food', entity_type='organization', summary='B'))

    report = run_dream_once()

    conn = connect(cfg.sqlite_path)
    try:
        rows = conn.execute("SELECT job_type, status FROM jobs ORDER BY created_at").fetchall()
        assert [r[0] for r in rows] == ["dream_cycle_scan", "dream_cycle_dedupe", "dream_cycle_repair", "dream_cycle_remind"]
        assert all(r[1] == "done" for r in rows)
        assert report.scan_job_id
        assert report.dedupe_job_id
        assert report.repair_job_id
        assert report.remind_job_id
        assert report.proposal_task_id is not None
    finally:
        conn.close()
