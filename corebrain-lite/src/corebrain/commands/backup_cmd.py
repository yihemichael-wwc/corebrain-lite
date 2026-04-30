from __future__ import annotations

from pathlib import Path
from shutil import copy2
import json

import typer

from corebrain.runtime import open_runtime
from corebrain.utils.time import now_iso

backup_app = typer.Typer(add_completion=False, help="Backup commands")


def _safe_backup_stamp(value: str) -> str:
    return value.replace(":", "").replace("-", "").replace("T", "_").replace("Z", "")


@backup_app.command("create")
def backup_create(
    output_dir: Path = typer.Option(None, "--output-dir", help="Backup directory. Defaults to workspace/backups/<timestamp>"),
    json_output: bool = typer.Option(False, "--json"),
):
    with open_runtime() as (cfg, conn):
        created_at = now_iso()
        backup_root = output_dir or (cfg.workspace / "backups" / _safe_backup_stamp(created_at))
        backup_root.mkdir(parents=True, exist_ok=True)

        db_target = backup_root / cfg.sqlite_path.name
        copy2(cfg.sqlite_path, db_target)

        manifest = {
            "created_at": created_at,
            "workspace": str(cfg.workspace),
            "sqlite_path": str(cfg.sqlite_path),
            "backup_dir": str(backup_root),
            "database_copy": str(db_target),
            "counts": {
                "entities": conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0],
                "pages": conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0],
                "tasks": conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
                "sources": conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0],
                "timeline_events": conn.execute("SELECT COUNT(*) FROM timeline_events").fetchone()[0],
            },
            "pages": [dict(r) for r in conn.execute("SELECT id, page_type, title, entity_id, path, updated_at FROM pages ORDER BY updated_at DESC, id DESC").fetchall()],
            "sources": [dict(r) for r in conn.execute("SELECT id, source_type, title, platform, author, external_ref, imported_at FROM sources ORDER BY COALESCE(imported_at, captured_at) DESC, id DESC").fetchall()],
            "tasks": [dict(r) for r in conn.execute("SELECT id, title, status, task_type, priority, owner_entity_id, related_entity_id, source_id, conversation_id, updated_at FROM tasks ORDER BY updated_at DESC, id DESC").fetchall()],
            "entities": [dict(r) for r in conn.execute("SELECT id, canonical_name, entity_type, domain, status, updated_at FROM entities ORDER BY updated_at DESC, id DESC").fetchall()],
        }

    manifest_path = backup_root / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if json_output:
        typer.echo(json.dumps(manifest, ensure_ascii=False, indent=2))
        return
    typer.echo(f"backup_dir: {backup_root}")
    typer.echo(f"database_copy: {db_target}")
    typer.echo(f"manifest: {manifest_path}")
    typer.echo(f"counts: {manifest['counts']}")
