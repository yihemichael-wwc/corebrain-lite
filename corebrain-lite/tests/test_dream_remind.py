from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Entity, Task
from corebrain.services.ingest import upsert_entity, create_task
from corebrain.services.maintenance import init_db
from corebrain.services.dream_remind import run_dream_remind
from corebrain.utils.files import ensure_workspace
from corebrain.utils.time import now_iso

MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n",
        encoding="utf-8",
    )


def test_dream_remind_reports_pending_tasks_and_context_compression(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    for i in range(20):
        upsert_entity(Entity(id=f"ent_{i}", canonical_name=f"Entity {i}", entity_type="organization", summary="ok"))
    create_task(Task(id="tsk_1", title="Follow up", description="call back", status="pending", priority=4, created_at=now_iso(), updated_at=now_iso()))

    report = run_dream_remind()
    text = Path(report.report_path).read_text(encoding="utf-8")

    assert any(item.startswith("[urgent]") for item in report.reminders)
    assert any(item.startswith("[followup]") for item in report.reminders)
    assert any(item.startswith("[compression]") for item in report.reminders)
    assert report.urgent == ["task tsk_1: Follow up"]
    assert report.followup[0] == "Pending tasks: 1"
    assert report.compression and "Context compression suggested" in report.compression[0]
    assert "## Urgent" in text
    assert "## Follow-up" in text
    assert "## Compression" in text

    conn = connect(cfg.sqlite_path)
    try:
        job_row = conn.execute("SELECT job_type, status FROM jobs WHERE id=?", (report.job_id,)).fetchone()
        assert job_row[0] == "dream_cycle_remind"
        assert job_row[1] == "done"
    finally:
        conn.close()
