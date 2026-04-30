from __future__ import annotations

import typer
from typer.models import OptionInfo

from corebrain.models import Task
from corebrain.repositories import TaskRepository
from corebrain.runtime import open_runtime, pages_dir
from corebrain.services.entity_service import TaskService
from corebrain.services.ingest import create_task
from corebrain.utils.time import now_iso

task_app = typer.Typer(add_completion=False, help="Task commands")


def _normalize_option(value):
    return None if isinstance(value, OptionInfo) else value


@task_app.command("create")
def task_create(
    id: str = typer.Option(..., "--id"),
    title: str = typer.Option(..., "--title"),
    task_type: str = typer.Option("followup", "--type"),
    priority: int = typer.Option(3, "--priority"),
    description: str = None,
    related_entity_id: str = typer.Option(None, "--entity"),
):
    result = create_task(Task(id=id, title=title, task_type=task_type, priority=priority, description=description, related_entity_id=related_entity_id, created_at=now_iso(), updated_at=now_iso()))
    typer.echo(str(result))


@task_app.command("list")
def task_list(status: str = None):
    with open_runtime() as (_cfg, conn):
        repo = TaskRepository(conn)
        for row in repo.list(status=status):
            typer.echo(str(row))


@task_app.command("complete")
def task_complete(task_id: str = typer.Option(..., "--id"), result_summary: str = None):
    with open_runtime() as (cfg, conn):
        service = TaskService(conn, pages_dir(cfg))
        result_summary = _normalize_option(result_summary)
        result = service.complete_task(task_id, result_summary=result_summary)
        typer.echo(str(result) if result else "None")


@task_app.command("approve")
def task_approve(task_id: str = typer.Option(..., "--id"), note: str = None, group_index: int = None):
    with open_runtime() as (cfg, conn):
        service = TaskService(conn, pages_dir(cfg))
        result = service.complete_merge_proposal(task_id, approve=True, note=note, group_index=group_index)
        typer.echo(str(result) if result else "None")


@task_app.command("reject")
def task_reject(task_id: str = typer.Option(..., "--id"), note: str = None, group_index: int = None):
    with open_runtime() as (cfg, conn):
        service = TaskService(conn, pages_dir(cfg))
        result = service.complete_merge_proposal(task_id, approve=False, note=note, group_index=group_index)
        typer.echo(str(result) if result else "None")
