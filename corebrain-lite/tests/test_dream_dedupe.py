from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Entity
from corebrain.services.ingest import upsert_entity
from corebrain.services.maintenance import init_db
from corebrain.services.dream_dedupe import run_dream_dedupe
from corebrain.utils.files import ensure_workspace

MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n",
        encoding="utf-8",
    )


def test_dream_dedupe_reports_duplicate_groups_without_merging(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_a", canonical_name="Acme Seafoods", entity_type="organization"))
    upsert_entity(Entity(id="ent_b", canonical_name="Acme Seafoods", entity_type="organization"))

    report = run_dream_dedupe()
    text = Path(report.report_path).read_text(encoding="utf-8")

    assert report.groups == [["ent_a", "ent_b"]]
    assert "duplicate_groups: 1" in text

    conn = connect(cfg.sqlite_path)
    try:
        task_row = conn.execute("SELECT metadata_json FROM tasks WHERE id=?", (report.proposal_task_id,)).fetchone()
        import json
        metadata = json.loads(task_row[0])
        group = metadata["candidate_groups"][0]
        assert group["suggested_canonical"] == "ent_a"
        assert group["confidence"] >= 0.75
        assert "high_name_similarity" in group["why_matched"] or "moderate_name_similarity" in group["why_matched"]
    finally:
        conn.close()

    conn = connect(cfg.sqlite_path)
    try:
        row_count = conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
        assert row_count == 2
        job_row = conn.execute("SELECT job_type, status FROM jobs WHERE id=?", (report.job_id,)).fetchone()
        assert job_row[0] == "dream_cycle_dedupe"
        assert job_row[1] == "done"
    finally:
        conn.close()

    conn = connect(cfg.sqlite_path)
    try:
        row_count = conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
        assert row_count == 2
        job_row = conn.execute("SELECT job_type, status FROM jobs WHERE id=?", (report.job_id,)).fetchone()
        assert job_row[0] == "dream_cycle_dedupe"
        assert job_row[1] == "done"
    finally:
        conn.close()
