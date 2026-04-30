from __future__ import annotations

from pathlib import Path
import json

from typer.testing import CliRunner

from corebrain.cli import app
from corebrain.config import load_config
from corebrain.db import connect
from corebrain.services.maintenance import init_db
from corebrain.utils.files import ensure_workspace

MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")
runner = CliRunner()


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\ntask_import:\n  min_score: 2\nimport_links:\n  mentions_weight: 0.6\n  mentions_confidence: 0.72\n",
        encoding="utf-8",
    )


def test_enrich_import_json_preview(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "plan.md").write_text("""---
title: Enrich Plan
related_entities:
  - ACME Seafood
---

# Enrich Plan

TODO: call importer and confirm delivery.
""", encoding="utf-8")

    result = runner.invoke(app, ["enrich", "import", "--path", str(docs), "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["apply"] is False
    assert payload["planned_sources"] == 1
    assert payload["planned_tasks"] == 1
    assert payload["planned_entities"] == 1
    assert payload["planned_links"] == 1

    conn = connect(cfg.sqlite_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0
    finally:
        conn.close()


def test_enrich_import_apply_executes(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "plan.md").write_text("""---
title: Enrich Plan
related_entities:
  - ACME Seafood
---

# Enrich Plan

TODO: call importer and confirm delivery.
""", encoding="utf-8")

    result = runner.invoke(app, ["enrich", "import", "--path", str(docs), "--apply", "--no-json"])
    assert result.exit_code == 0
    assert "apply: True" in result.stdout

    conn = connect(cfg.sqlite_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0] >= 1
    finally:
        conn.close()
