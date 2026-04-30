from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.services.maintenance import init_db
from corebrain.services.dream_cycle import run_dream_cycle
from corebrain.utils.files import ensure_workspace

MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n",
        encoding="utf-8",
    )


def test_dream_cycle_scan_creates_report_and_job(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    report = run_dream_cycle()

    assert report.scanned_entities == 0
    assert report.scanned_tasks == 0
    assert report.scanned_sources == 0
    assert Path(report.report_path).exists()

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT id, job_type, status FROM jobs WHERE id=?", (report.job_id,)).fetchone()
        assert row[1] == "dream_cycle_scan"
        assert row[2] == "done"
    finally:
        conn.close()


def test_dream_cycle_scan_reports_duplicates_and_missing_summaries(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    from corebrain.models import Entity, Task
    from corebrain.services.ingest import upsert_entity, create_task
    from corebrain.utils.time import now_iso

    upsert_entity(Entity(id="ent_a", canonical_name="Acme Seafoods", entity_type="organization"))
    upsert_entity(Entity(id="ent_b", canonical_name="Acme Seafoods", entity_type="organization", summary="duplicate"))
    create_task(Task(id="tsk_1", title="Follow up", description="call back", status="pending", created_at=now_iso(), updated_at=now_iso()))
    conn = connect(cfg.sqlite_path)
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("UPDATE tasks SET owner_entity_id=? WHERE id=?", ("ent_missing", "tsk_1"))
        conn.commit()
    finally:
        conn.close()

    report = run_dream_cycle()
    text = Path(report.report_path).read_text(encoding="utf-8")

    assert "duplicate entity groups: 1" in text.lower()
    assert "missing summaries" in text.lower()
    assert "pending tasks" in text.lower()
    assert "stale entity references" in text.lower()
    assert report.scanned_entities == 2
    assert report.scanned_tasks == 1
