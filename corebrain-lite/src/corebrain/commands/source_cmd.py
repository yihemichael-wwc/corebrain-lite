from __future__ import annotations

import typer

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Source
from corebrain.services.ingest import add_source
from corebrain.repositories import SourceRepository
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
