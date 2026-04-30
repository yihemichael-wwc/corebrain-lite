from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Entity, EntityLink, TimelineEvent, Task, Source
from corebrain.services.ingest import upsert_entity, create_task, add_source
from corebrain.services.maintenance import init_db
from corebrain.utils.files import ensure_workspace
from corebrain.utils.time import now_iso
from corebrain.commands.link_cmd import link_command
from corebrain.commands.event_cmd import event_command
from corebrain.commands.task_cmd import task_complete
from corebrain.cli import app
from typer.testing import CliRunner

MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")
runner = CliRunner()


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\ntask_import:\n  min_score: 2\n",
        encoding="utf-8",
    )


def test_link_command_persists_relation(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_a", canonical_name="Alpha", entity_type="organization", summary="A"))
    upsert_entity(Entity(id="ent_b", canonical_name="Beta", entity_type="organization", summary="B"))

    link_command(id="lnk_1", from_entity_id="ent_a", relation_type="related_to", to_entity_id="ent_b", confidence=0.9)

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT from_entity_id, relation_type, to_entity_id, confidence FROM entity_links WHERE id='lnk_1'").fetchone()
        assert row[0] == "ent_a"
        assert row[1] == "related_to"
        assert row[2] == "ent_b"
        assert row[3] == 0.9
    finally:
        conn.close()


def test_event_command_persists_timeline_event(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_a", canonical_name="Alpha", entity_type="organization", summary="A"))
    event_command(id="evt_1", entity_id="ent_a", event_type="created", title="Created", description="created entity", importance=4, confidence=0.8)

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT entity_id, event_type, title, description, importance, confidence FROM timeline_events WHERE id='evt_1'").fetchone()
        assert row[0] == "ent_a"
        assert row[1] == "created"
        assert row[2] == "Created"
        assert row[3] == "created entity"
        assert row[4] == 4
        assert row[5] == 0.8
    finally:
        conn.close()


def test_import_markdown_dry_run_command(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "dry.md").write_text("""---
title: Dry Run Note
related_entities:
  - ACME Seafood
---

# Dry Run Note

TODO: call importer and confirm delivery.
""", encoding="utf-8")

    result = runner.invoke(app, ["import", "markdown", "--path", str(docs), "--dry-run"])
    assert result.exit_code == 0
    assert "dry_run: True" in result.stdout
    assert "planned_sources: 1" in result.stdout
    assert "planned_tasks: 1" in result.stdout
    assert "planned_entities: 1" in result.stdout
    assert "planned_link_paths" not in result.stdout

    json_result = runner.invoke(app, ["import", "markdown", "--path", str(docs), "--dry-run", "--json"])
    assert json_result.exit_code == 0
    payload = __import__("json").loads(json_result.stdout)
    assert payload["planned_entity_candidates"]["min_confidence"] == 0.6
    assert payload["planned_entity_candidates"]["promoted"][0]["name"] == "ACME Seafood"
    assert payload["planned_entity_candidates"]["filtered"] == []

    apply_result = runner.invoke(app, ["import", "markdown", "--path", str(docs), "--json"])
    assert apply_result.exit_code == 0
    applied = __import__("json").loads(apply_result.stdout)
    assert applied["imported_sources"] == 1
    assert applied["imported_entities"] >= 1
    assert applied["applied_entity_candidates_summary"]["promoted"]

    conn = connect(cfg.sqlite_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0] >= 1
    finally:
        conn.close()


def test_source_get_command_renders_readable_source(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    add_source(Source(
        id="src_1",
        source_type="note",
        title="Source Note",
        url="https://example.com/note",
        platform="web",
        author="Alice",
        external_ref="note.md",
        metadata_json={"body_preview": "## Snapshot\nA short excerpt for reading."},
    ))

    result = runner.invoke(app, ["source", "get", "--id", "src_1"])
    assert result.exit_code == 0
    assert "Source Note [source:src_1]" in result.stdout
    assert "Type: note" in result.stdout
    assert "URL: https://example.com/note" in result.stdout


def test_jobs_list_and_status_expose_runtime_history(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))
    create_task(Task(id="tsk_1", title="Follow up Acme", description="Send intro", related_entity_id="ent_1", created_at=now_iso(), updated_at=now_iso()))

    from corebrain.services.dream_cycle import run_dream_cycle
    report = run_dream_cycle()
    assert report.job_id

    result = runner.invoke(app, ["jobs", "list"])
    assert result.exit_code == 0
    assert "dream_cycle_scan" in result.stdout
    assert "status=done" in result.stdout
    assert "report_path:" in result.stdout

    result_json = runner.invoke(app, ["jobs", "list", "--json"])
    assert result_json.exit_code == 0
    payload = __import__("json").loads(result_json.stdout)
    assert payload["count"] >= 1
    assert any(job["job_type"] == "dream_cycle_scan" for job in payload["jobs"])

    status_result = runner.invoke(app, ["jobs", "status"])
    assert status_result.exit_code == 0
    assert "Dream status:" in status_result.stdout
    assert "dream_cycle_scan" in status_result.stdout


def test_backup_create_command_writes_manifest_and_db_copy(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))
    create_task(Task(id="tsk_1", title="Follow up Acme", description="Send intro", related_entity_id="ent_1", created_at=now_iso(), updated_at=now_iso()))
    add_source(Source(id="src_1", source_type="note", title="Source Note", platform="web", author="Alice", external_ref="note.md", imported_at=now_iso()))

    result = runner.invoke(app, ["backup", "create", "--json"])
    assert result.exit_code == 0
    payload = __import__("json").loads(result.stdout)
    backup_dir = Path(payload["backup_dir"])
    assert backup_dir.exists()
    assert (backup_dir / "corebrain.db").exists()
    manifest = __import__("json").loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["counts"]["entities"] == 1
    assert manifest["counts"]["tasks"] == 1
    assert manifest["counts"]["sources"] == 1
    assert manifest["database_copy"].endswith("corebrain.db")


def test_merge_commands_expose_proposals_diff_and_decision(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_a", canonical_name="Vima Foods", entity_type="organization", summary="A"))
    upsert_entity(Entity(id="ent_b", canonical_name="Vima Food", entity_type="organization", summary="B"))

    from corebrain.services.dream_dedupe import run_dream_dedupe
    report = run_dream_dedupe()
    assert report.proposal_task_id is not None

    proposals_result = runner.invoke(app, ["merge", "proposals"])
    assert proposals_result.exit_code == 0
    assert "pending_merge_proposals:" in proposals_result.stdout
    assert report.proposal_task_id in proposals_result.stdout
    assert "suggested_canonical=" in proposals_result.stdout
    assert "confidence=" in proposals_result.stdout
    assert "why=" in proposals_result.stdout

    proposals_json = runner.invoke(app, ["merge", "proposals", "--json"])
    assert proposals_json.exit_code == 0
    proposals_payload = __import__("json").loads(proposals_json.stdout)
    assert proposals_payload["pending_merge_proposals"] >= 1
    assert proposals_payload["proposals"][0]["group_count"] >= 1
    assert proposals_payload["proposals"][0]["groups"][0]["suggested_canonical"] == "ent_a"
    assert proposals_payload["proposals"][0]["groups"][0]["confidence"] >= 0.75
    assert proposals_payload["proposals"][0]["groups"][0]["why_matched"]

    diff_result = runner.invoke(app, ["merge", "diff", "--task", report.proposal_task_id])
    assert diff_result.exit_code == 0
    assert "task_id:" in diff_result.stdout
    assert "suggested_canonical:" in diff_result.stdout
    assert "merge_count:" in diff_result.stdout

    diff_json = runner.invoke(app, ["merge", "diff", "--task", report.proposal_task_id, "--json"])
    assert diff_json.exit_code == 0
    diff_payload = __import__("json").loads(diff_json.stdout)
    assert diff_payload["task_id"] == report.proposal_task_id
    assert diff_payload["merge_diff_preview"]["merge_count"] >= 1
    assert diff_payload["suggested_canonical"] == "ent_a"
    assert diff_payload["confidence"] >= 0.75
    assert diff_payload["why_matched"]

    proposals_all = runner.invoke(app, ["merge", "proposals", "--all", "--json"])
    assert proposals_all.exit_code == 0

    approve_result = runner.invoke(app, ["merge", "approve", "--task", report.proposal_task_id, "--note", "merge approved", "--json"])
    assert approve_result.exit_code == 0
    approve_payload = __import__("json").loads(approve_result.stdout)
    assert approve_payload["status"] == "done"
    assert "merged_into=" in (approve_payload.get("result_summary") or "")

    proposals_after = runner.invoke(app, ["merge", "proposals", "--json"])
    assert proposals_after.exit_code == 0
    proposals_after_payload = __import__("json").loads(proposals_after.stdout)
    assert proposals_after_payload["pending_merge_proposals"] == 0

    proposals_all_after = runner.invoke(app, ["merge", "proposals", "--all", "--json"])
    assert proposals_all_after.exit_code == 0
    proposals_all_after_payload = __import__("json").loads(proposals_all_after.stdout)
    assert proposals_all_after_payload["proposals"][0]["status"] == "done"


def test_merge_reject_command_records_group_note(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_a", canonical_name="Vima Foods", entity_type="organization", summary="A"))
    upsert_entity(Entity(id="ent_b", canonical_name="Vima Food", entity_type="organization", summary="B"))

    from corebrain.services.dream_dedupe import run_dream_dedupe
    report = run_dream_dedupe()
    assert report.proposal_task_id is not None

    reject_result = runner.invoke(app, ["merge", "reject", "--task", report.proposal_task_id, "--group-index", "1", "--note", "skip for now", "--json"])
    assert reject_result.exit_code == 0
    reject_payload = __import__("json").loads(reject_result.stdout)
    assert reject_payload["status"] == "done"
    assert "rejected_group=1" in (reject_payload.get("result_summary") or "")


def test_merge_audit_command_shows_decision_ledger(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_a", canonical_name="Vima Foods", entity_type="organization", summary="A"))
    upsert_entity(Entity(id="ent_b", canonical_name="Vima Food", entity_type="organization", summary="B"))

    from corebrain.services.dream_dedupe import run_dream_dedupe
    report = run_dream_dedupe()
    assert report.proposal_task_id is not None

    # Approve the proposal
    approve_result = runner.invoke(app, ["merge", "approve", "--task", report.proposal_task_id, "--note", "looks good"])
    assert approve_result.exit_code == 0

    # Check audit ledger
    audit_result = runner.invoke(app, ["merge", "audit", "--json"])
    assert audit_result.exit_code == 0
    audit_payload = __import__("json").loads(audit_result.stdout)
    assert audit_payload["total_decisions"] >= 1
    row = audit_payload["ledger"][0]
    assert row["task_id"] == report.proposal_task_id
    assert row["decision"] == "approved"
    assert row["merged_into"] == "ent_a"
    assert row["confidence"] is not None
    assert isinstance(row["why_matched"], list)

    # Filter by decision type
    approved_only = runner.invoke(app, ["merge", "audit", "--decision", "approved", "--json"])
    assert approved_only.exit_code == 0
    approved_payload = __import__("json").loads(approved_only.stdout)
    for r in approved_payload["ledger"]:
        assert r["decision"] == "approved"


def test_task_complete_command_marks_done(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))
    create_task(Task(id="tsk_1", title="Follow up Acme", description="Send intro", related_entity_id="ent_1", created_at=now_iso(), updated_at=now_iso()))
    task_complete(task_id="tsk_1", result_summary="done")

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT status, result_summary FROM tasks WHERE id='tsk_1'").fetchone()
        assert row[0] == "done"
        assert row[1] == "done"
    finally:
        conn.close()
