from __future__ import annotations

from pathlib import Path
import typer

from corebrain.runtime import open_runtime
from corebrain.services.indexing import search
from corebrain.services.maintenance import init_db


PROJECT_ROOT = Path(__file__).resolve().parents[2].parent


def init_command():
    with open_runtime() as (cfg, _conn):
        init_db(cfg.sqlite_path, PROJECT_ROOT / "migrations")
        typer.echo(f"Initialized workspace at {cfg.workspace}")


def search_command(query: str = typer.Argument(...), limit: int = typer.Option(20, "--limit", "-l")):
    results = search(query, limit=limit)
    for row in results:
        typer.echo(f"{row['target_type']} {row['target_id']}: {row['title']} :: {row.get('summary','')}")


def link_command():
    typer.echo("Use `corebrain link --help` for the relation command")


def event_command():
    typer.echo("Use `corebrain event --help` for the timeline command")


def doctor_command():
    with open_runtime() as (cfg, conn):
        counts = {
            "entities": conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0],
            "pages": conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0],
            "tasks": conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
            "sources": conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0],
        }
        typer.echo(f"workspace: {cfg.workspace}")
        typer.echo(f"database: {cfg.sqlite_path}")
        typer.echo(f"counts: {counts}")
