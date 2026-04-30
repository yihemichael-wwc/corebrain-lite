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


def _write_cfg(tmp_path, workspace, *, entity_min_confidence: float = 0.6):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\ntask_import:\n  min_score: 2\nmessage_task_import:\n  min_score: 2\nentity_import:\n  min_confidence: {entity_min_confidence}\nimport_links:\n  mentions_weight: 0.6\n  mentions_confidence: 0.72\n",
        encoding="utf-8",
    )


def test_import_markdown_json_output(tmp_path, monkeypatch):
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

    result = runner.invoke(app, ["import", "markdown", "--path", str(docs), "--dry-run", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["dry_run"] is True
    assert payload["planned_sources"] == 1
    assert payload["planned_tasks"] == 1
    assert payload["planned_entities"] == 1
    assert payload["planned_links"] == 1
    assert len(payload["planned_paths"]) == 1
    assert len(payload["planned_link_paths"]) == 1

    conn = connect(cfg.sqlite_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0] == 0
    finally:
        conn.close()


def test_import_json_directory_dry_run(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "jsondocs"
    docs.mkdir()
    (docs / "conversation.json").write_text(
        json.dumps({
            "type": "conversation",
            "title": "Buyer Chat",
            "timestamp": "2026-04-28T00:09:00Z",
            "body": "We need to follow up with ACME Seafood tomorrow.",
            "related_entities": ["ACME Seafood"],
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["import", "json", "--path", str(docs), "--dry-run", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["dry_run"] is True
    assert payload["planned_sources"] == 1
    assert payload["planned_tasks"] == 1
    assert payload["planned_entities"] == 1
    assert payload["planned_links"] == 1

    conn = connect(cfg.sqlite_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0
    finally:
        conn.close()


def test_import_json_directory_apply(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "jsondocs"
    docs.mkdir()
    (docs / "conversation.json").write_text(
        json.dumps({
            "type": "conversation",
            "title": "Buyer Chat",
            "chat_id": "telegram:7071591483",
            "message_id": "3695",
            "sender": {"id": "7071591483", "name": "Wang Weichao", "label": "Wang Weichao (7071591483)"},
            "participants": ["Wang Weichao", "ACME Seafood"],
            "messages": [
                {"id": "m1", "sender": "Wang Weichao", "text": "We need to follow up with ACME Seafood tomorrow.", "timestamp": "2026-04-28T00:09:00Z"},
                {"id": "m2", "sender": "ACME Seafood", "text": "Please send the quote in the morning.", "timestamp": "2026-04-28T00:10:00Z", "links": ["https://example.com/thread/3695"]},
            ],
            "timestamp": "2026-04-28T00:09:00Z",
            "related_entities": ["ACME Seafood"],
            "links": ["https://example.com/thread/3695"],
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["import", "json", "--path", str(docs), "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["dry_run"] is False
    assert payload["imported_sources"] == 1
    assert payload["planned_conversations"] == 1
    assert payload["imported_conversations"] == 1
    assert payload["planned_note_tasks"] == 1
    assert payload["planned_tasks"] >= 2

    conn = connect(cfg.sqlite_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] >= 3
        assert conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0] >= 2
        entity_meta = conn.execute("SELECT metadata_json FROM entities WHERE canonical_name='ACME Seafood' LIMIT 1").fetchone()[0]
        assert 'candidate_source' in entity_meta
        assert 'candidate_confidence' in entity_meta
        source = conn.execute("SELECT metadata_json FROM sources LIMIT 1").fetchone()[0]
        assert 'telegram:7071591483' in source
        assert 'Wang Weichao' in source
        assert 'messages' in source
        assert 'planned_message_excerpts' not in source
        message_task = conn.execute("SELECT id FROM tasks WHERE metadata_json LIKE '%\"candidate_type\": \"message_task\"%' ORDER BY id LIMIT 1").fetchone()
        assert message_task is not None
        page = conn.execute("SELECT path FROM pages WHERE id=?", (f'pag_{message_task[0]}',)).fetchone()
        assert page is not None
        content = Path(page[0]).read_text(encoding='utf-8')
        assert '## Message Candidate' in content
        assert 'message_id:' in content
        assert 'chat_id:' in content
        assert 'original_message_ref:' in content
    finally:
        conn.close()


def test_import_json_directory_dry_run_with_messages(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "jsondocs"
    docs.mkdir()
    (docs / "conversation.json").write_text(
        json.dumps({
            "type": "conversation",
            "title": "Buyer Chat",
            "chat_id": "telegram:7071591483",
            "message_id": "3695",
            "sender": {"id": "7071591483", "name": "Wang Weichao", "label": "Wang Weichao (7071591483)"},
            "participants": ["Wang Weichao", "ACME Seafood"],
            "messages": [
                {"id": "m1", "sender": "Wang Weichao", "text": "We need to follow up with ACME Seafood tomorrow.", "timestamp": "2026-04-28T00:09:00Z"},
                {"id": "m2", "sender": "ACME Seafood", "text": "Please send the quote in the morning.", "timestamp": "2026-04-28T00:10:00Z", "links": ["https://example.com/thread/3695"]},
            ],
            "timestamp": "2026-04-28T00:09:00Z",
            "related_entities": ["ACME Seafood"],
            "links": ["https://example.com/thread/3695"],
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["import", "json", "--path", str(docs), "--dry-run", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["dry_run"] is True
    assert payload["planned_sources"] == 1
    assert payload["planned_tasks"] == 3
    assert payload["planned_entities"] >= 1
    assert payload["planned_links"] >= 1
    assert payload["planned_conversations"] == 1
    assert payload["planned_note_tasks"] == 1
    assert payload["planned_tasks"] >= 2
    assert payload["planned_source_pages"][0]["title"] == "Buyer Chat"
    assert payload["planned_source_pages"][0]["source_id"]
    assert len(payload["planned_message_excerpts"]) == 2
    assert len(payload["message_task_candidates"]) == 2
    assert payload["message_task_min_score"] == 2
    assert payload["task_import_min_score"] == 2
    assert payload["message_task_candidates"][0]["reason"]
    assert payload["message_task_candidates"][0]["matched_signals"]
    assert payload["message_task_signal_summary"][0]["matched_signals"]
    assert payload["entity_candidate_summary"][0]["promoted"] is True
    assert payload["entity_promotion_min_confidence"] == 0.6
    assert payload["entity_import_min_confidence"] == 0.6
    assert payload["planned_entity_candidates"]["min_confidence"] == 0.6
    assert len(payload["planned_entity_candidates"]["all"]) == 3
    assert len(payload["planned_entity_candidates"]["promoted"]) == 3
    assert payload["planned_entity_candidates"]["filtered"] == []

    conn = connect(cfg.sqlite_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0
    finally:
        conn.close()


def test_import_json_filters_low_confidence_entities(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace, entity_min_confidence=0.7)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "jsondocs"
    docs.mkdir()
    (docs / "conversation.json").write_text(
        json.dumps({
            "type": "conversation",
            "title": "Buyer Chat",
            "timestamp": "2026-04-28T00:09:00Z",
            "body": "We need to follow up with ACME Seafood tomorrow.",
            "related_entities": ["ACME Seafood"],
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    dry_run = runner.invoke(app, ["import", "json", "--path", str(docs), "--dry-run", "--json"])
    assert dry_run.exit_code == 0
    dry_payload = json.loads(dry_run.stdout)
    assert dry_payload["entity_import_min_confidence"] == 0.7
    assert len(dry_payload["planned_entity_candidates"]["all"]) == 1
    assert dry_payload["planned_entity_candidates"]["promoted"] == []
    assert len(dry_payload["planned_entity_candidates"]["filtered"]) == 1
    assert dry_payload["planned_entity_candidates"]["filtered"][0]["name"] == "ACME Seafood"
    assert dry_payload["planned_entity_candidates"]["filtered"][0]["promoted"] is False

    result = runner.invoke(app, ["import", "json", "--path", str(docs), "--json"])
    assert result.exit_code == 0

    conn = connect(cfg.sqlite_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM entities WHERE canonical_name='ACME Seafood'").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM entity_links").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM timeline_events").fetchone()[0] == 0
    finally:
        conn.close()
