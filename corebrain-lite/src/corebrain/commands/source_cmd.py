from __future__ import annotations

import typer

from corebrain.models import Source
from corebrain.repositories import SourceRepository
from corebrain.runtime import open_runtime
from corebrain.services.ingest import add_source
from corebrain.utils.markdown import render_source_result
from corebrain.utils.time import now_iso

source_app = typer.Typer(add_completion=False, help="Source commands")


@source_app.command("add")
def source_add(
    id: str = typer.Option(..., "--id"),
    source_type: str = typer.Option(..., "--type"),
    title: str = typer.Option(None, "--title"),
    url: str = typer.Option(None, "--url"),
    platform: str = typer.Option(None, "--platform"),
    author: str = typer.Option(None, "--author"),
    external_ref: str = typer.Option(None, "--ref"),
):
    result = add_source(Source(id=id, source_type=source_type, title=title, url=url, platform=platform, author=author, external_ref=external_ref, imported_at=now_iso()))
    typer.echo(str(result))


@source_app.command("list")
def source_list(source_type: str = typer.Option(None, "--type"), platform: str = typer.Option(None, "--platform")):
    with open_runtime() as (_cfg, conn):
        repo = SourceRepository(conn)
        for row in repo.list(source_type=source_type, platform=platform):
            typer.echo(str(row))


@source_app.command("get")
def source_get(source_id: str = typer.Option(..., "--id")):
    with open_runtime() as (_cfg, conn):
        repo = SourceRepository(conn)
        row = repo.get_by_id(source_id)
        if not row:
            typer.echo("None")
            return
        typer.echo(render_source_result(source=row))
