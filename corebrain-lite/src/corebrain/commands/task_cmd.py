from __future__ import annotations

import typer

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Task
from corebrain.services.ingest import create_task
from corebrain.repositories import TaskRepository
from corebrain.utils.time import now_iso

task_app = typer.Typer(add_completion=False, help="Task commands")


@task_app.command("create")
def task_create(
    id: str = typer.Option(..., "--id"),
    title: str = typer.Option(..., "--title"),
    task_type: str = typer.Option("followup", "--type"),
    priority: int = typer.Option(3, "--priority"),
    description: str = typer.Option(None, "--description"),
    related_entity_id: str = typer.Option(None, "--entity"),
):
    result = create_task(Task(id=id, title=title, task_type=task_type, priority=priority, description=description, related_entity_id=related_entity_id, created_at=now_iso(), updated_at=now_iso()))
    typer.echo(str(result))


@task_app.command("list")
def task_list(status: str = typer.Option(None, "--status")):
    cfg = load_config()
    conn = connect(cfg.sqlite_path)
    try:
        repo = TaskRepository(conn)
        for row in repo.list(status=status):
            typer.echo(str(row))
    finally:
        conn.close()


@task_app.command("complete")
def task_complete(task_id: str = typer.Option(..., "--id")):
    cfg = load_config()
    conn = connect(cfg.sqlite_path)
    try:
        conn.execute("UPDATE tasks SET status='done', completed_at=?, updated_at=? WHERE id=?", (now_iso(), now_iso(), task_id))
        conn.commit()
        typer.echo(f"completed {task_id}")
    finally:
        conn.close()
