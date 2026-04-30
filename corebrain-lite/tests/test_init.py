from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.models import Entity
from corebrain.services.maintenance import init_db
from corebrain.services.ingest import upsert_entity
from corebrain.utils.files import ensure_workspace
from corebrain.web import CoreBrainWebApp


MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n",
        encoding="utf-8",
    )


def test_init_and_workspace(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    assert cfg.workspace.exists()
    assert cfg.sqlite_path.exists()


def test_doctor_and_cli_page_get(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))

    from corebrain.commands.init_cmd import doctor_command
    from corebrain.commands.page_cmd import page_render, page_get

    doctor_command()
    page_render(entity_id="ent_1")
    page_get(entity_id="ent_1")
    page_get(entity_id="ent_1", json_output=True)


def test_web_app_uses_per_request_sqlite_connections(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))

    app = CoreBrainWebApp()
    assert app.index_body()
    assert app.list_body("entities")
    assert app.page_for_entity("ent_1") is not None


def test_web_app_blocks_page_paths_outside_workspace(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))

    app = CoreBrainWebApp()
    conn = None
    try:
        conn = __import__("corebrain.db", fromlist=["connect"]).connect(cfg.sqlite_path)
        conn.execute("UPDATE pages SET path=? WHERE entity_id=?", ("/etc/passwd", "ent_1"))
        conn.commit()
    finally:
        if conn is not None:
            conn.close()
    page = app.page_for_entity("ent_1")
    assert "Blocked" in app.render_page_markdown(page)


def test_config_respects_env_var_and_env_flag(tmp_path, monkeypatch):
    workspace_dev = tmp_path / "workspace_dev"
    workspace_prod = tmp_path / "workspace_prod"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace_dev}\nsqlite_path: {workspace_dev}/db/dev.db\n",
        encoding="utf-8",
    )
    (tmp_path / "config" / "production.yaml").write_text(
        f"workspace: {workspace_prod}\nsqlite_path: {workspace_prod}/db/prod.db\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    from corebrain.config import load_config, set_env

    cfg = load_config()
    assert "workspace_dev" in str(cfg.workspace)

    monkeypatch.setenv("COREBRAIN_ENV", "production")
    cfg = load_config()
    assert "workspace_prod" in str(cfg.workspace)

    monkeypatch.delenv("COREBRAIN_ENV", raising=False)
    set_env("production")
    cfg = load_config()
    assert "workspace_prod" in str(cfg.workspace)
    set_env(None)
