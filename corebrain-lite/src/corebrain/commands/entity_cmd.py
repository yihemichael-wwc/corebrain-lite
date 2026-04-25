from __future__ import annotations

import typer

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Entity
from corebrain.services.ingest import upsert_entity
from corebrain.repositories import EntityRepository
from corebrain.utils.slug import slugify

entity_app = typer.Typer(add_completion=False, help="Entity commands")


@entity_app.command("upsert")
def entity_upsert(
    id: str = typer.Option(..., "--id"),
    name: str = typer.Option(..., "--name"),
    entity_type: str = typer.Option(..., "--type"),
    domain: str = typer.Option("core", "--domain"),
    summary: str = typer.Option("", "--summary"),
):
    result = upsert_entity(Entity(id=id, canonical_name=name, entity_type=entity_type, domain=domain, summary=summary or None))
    typer.echo(str(result))


@entity_app.command("get")
def entity_get(id: str = typer.Option(None, "--id"), name: str = typer.Option(None, "--name")):
    cfg = load_config()
    conn = connect(cfg.sqlite_path)
    try:
        repo = EntityRepository(conn)
        result = repo.get_by_id(id) if id else repo.get_by_name(name)
        typer.echo(str(result))
    finally:
        conn.close()


@entity_app.command("list")
def entity_list(entity_type: str = typer.Option(None, "--type"), domain: str = typer.Option(None, "--domain"), status: str = typer.Option(None, "--status")):
    cfg = load_config()
    conn = connect(cfg.sqlite_path)
    try:
        repo = EntityRepository(conn)
        for row in repo.list(entity_type=entity_type, domain=domain, status=status):
            typer.echo(str(row))
    finally:
        conn.close()
