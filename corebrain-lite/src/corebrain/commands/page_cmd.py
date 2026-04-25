from __future__ import annotations

import typer

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.repositories import PageRepository
from corebrain.services.entity_service import EntityService

page_app = typer.Typer(add_completion=False, help="Page commands")


@page_app.command("render")
def page_render(entity_id: str = typer.Option(..., "--entity")):
    cfg = load_config()
    conn = connect(cfg.sqlite_path)
    try:
        service = EntityService(conn, cfg.workspace / "brain" / "pages")
        path = service.render_entity_page(entity_id)
        typer.echo(str(path))
    finally:
        conn.close()


@page_app.command("get")
def page_get(page_id: str = typer.Option(None, "--id"), entity_id: str = typer.Option(None, "--entity")):
    cfg = load_config()
    conn = connect(cfg.sqlite_path)
    try:
        repo = PageRepository(conn)
        result = repo.get_by_id(page_id) if page_id else repo.get_by_entity(entity_id)
        typer.echo(str(result))
    finally:
        conn.close()
