from __future__ import annotations

import json

import typer
from typer.models import OptionInfo

from corebrain.repositories import PageRepository
from corebrain.runtime import open_runtime, pages_dir
from corebrain.services.entity_service import EntityService
from corebrain.utils.markdown import read_markdown_text, render_page_result

page_app = typer.Typer(add_completion=False, help="Page commands")


def _normalize_option(value):
    return None if isinstance(value, OptionInfo) else value


@page_app.command("render")
def page_render(entity_id: str = typer.Option(..., "--entity")):
    with open_runtime() as (cfg, conn):
        service = EntityService(conn, pages_dir(cfg))
        path = service.render_entity_page(entity_id)
        typer.echo(str(path))


@page_app.command("get")
def page_get(
    page_id: str = typer.Option(None, "--id"),
    entity_id: str = typer.Option(None, "--entity"),
    json_output: bool = typer.Option(False, "--json"),
):
    with open_runtime() as (cfg, conn):
        page_id = _normalize_option(page_id)
        entity_id = _normalize_option(entity_id)
        repo = PageRepository(conn)
        result = repo.get_by_id(page_id) if page_id else repo.get_by_entity(entity_id)
        if not result:
            typer.echo("None")
            return

        page_path = result.get("path")
        markdown_text = read_markdown_text(page_path)

        rendered = render_page_result(page=result, markdown_text=markdown_text)
        if json_output:
            typer.echo(json.dumps({
                "id": result.get("id"),
                "page_type": result.get("page_type"),
                "entity_id": result.get("entity_id"),
                "title": result.get("title"),
                "summary": result.get("summary") or "",
                "path": page_path,
                "content": markdown_text,
                "rendered": rendered,
            }, ensure_ascii=False, indent=2))
            return

        typer.echo(rendered)
