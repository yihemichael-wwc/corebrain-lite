from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.services.maintenance import init_db
from corebrain.services.dream_runner import run_dream_once
from corebrain.services.dream_status import run_dream_status
from corebrain.utils.files import ensure_workspace

MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n",
        encoding="utf-8",
    )


def test_dream_status_reports_latest_jobs(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    run_dream_once()
    report = run_dream_status()

    assert report.summary_line().startswith("Dream status: total=")
    types = [job.job_type for job in report.jobs]
    assert "dream_cycle_scan" in types
    assert "dream_cycle_dedupe" in types
    assert "dream_cycle_repair" in types
    assert "dream_cycle_remind" in types
