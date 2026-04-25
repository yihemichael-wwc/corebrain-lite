from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Entity, EntityLink, TimelineEvent
from corebrain.services.maintenance import init_db
from corebrain.services.ingest import upsert_entity, add_link, add_event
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


def test_entity_model_smoke():
    e = Entity(id="ent_1", canonical_name="Acme", entity_type="organization")
    assert e.id == "ent_1"
    assert e.canonical_name == "Acme"


def test_entity_upsert_roundtrip(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT canonical_name, entity_type, summary FROM entities WHERE id='ent_1'").fetchone()
        assert row[0] == "Acme"
        assert row[1] == "organization"
        assert row[2] == "Test org"
        page = conn.execute("SELECT path FROM pages WHERE entity_id='ent_1'").fetchone()
        assert page is not None
        assert Path(page[0]).exists()
    finally:
        conn.close()


def test_link_and_event_roundtrip(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_a", canonical_name="Alpha", entity_type="organization", summary="A"))
    upsert_entity(Entity(id="ent_b", canonical_name="Beta", entity_type="organization", summary="B"))

    add_link(EntityLink(id="lnk_1", from_entity_id="ent_a", relation_type="related_to", to_entity_id="ent_b", created_at=now_iso(), updated_at=now_iso()))
    add_event(TimelineEvent(id="evt_1", entity_id="ent_a", event_type="created", event_time=now_iso(), title="Created", description="created entity", created_at=now_iso()))

    conn = connect(cfg.sqlite_path)
    try:
        link_row = conn.execute("SELECT from_entity_id, relation_type, to_entity_id FROM entity_links WHERE id='lnk_1'").fetchone()
        assert link_row[0] == "ent_a"
        assert link_row[1] == "related_to"
        assert link_row[2] == "ent_b"
        evt_row = conn.execute("SELECT entity_id, event_type, title FROM timeline_events WHERE id='evt_1'").fetchone()
        assert evt_row[0] == "ent_a"
        assert evt_row[1] == "created"
        assert evt_row[2] == "Created"
    finally:
        conn.close()
