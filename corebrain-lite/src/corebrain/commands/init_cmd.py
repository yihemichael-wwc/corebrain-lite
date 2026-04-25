from __future__ import annotations

from pathlib import Path
import typer

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.services.maintenance import init_db
from corebrain.services.indexing import search
from corebrain.utils.files import ensure_workspace


PROJECT_ROOT = Path(__file__).resolve().parents[2].parent


def init_command():
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, PROJECT_ROOT / "migrations")
    typer.echo(f"Initialized workspace at {cfg.workspace}")


def search_command(query: str = typer.Argument(...), limit: int = typer.Option(20, "--limit", "-l")):
    results = search(query, limit=limit)
    for row in results:
        typer.echo(f"{row['target_type']} {row['target_id']}: {row['title']} :: {row.get('summary','')}")


def link_command():
    typer.echo("Use `corebrain entity link` for now")


def event_command():
    typer.echo("Use `corebrain entity event` for now")


def doctor_command():
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    conn = connect(cfg.sqlite_path)
    try:
        counts = {
            "entities": conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0],
            "pages": conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0],
            "tasks": conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
            "sources": conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0],
        }
        typer.echo(str(counts))
    finally:
        conn.close()
