from __future__ import annotations

import typer

from typing import Annotated, Optional

from corebrain.models import EntityLink
from corebrain.services.ingest import add_link
from corebrain.utils.time import now_iso


SourceIdOpt = Annotated[Optional[str], typer.Option("--source")]


def link_command(
    id: str = typer.Option(..., "--id"),
    from_entity_id: str = typer.Option(..., "--from"),
    relation_type: str = typer.Option(..., "--type"),
    to_entity_id: str = typer.Option(..., "--to"),
    source_id: SourceIdOpt = None,
    confidence: float = typer.Option(0.7, "--confidence"),
):
    result = add_link(
        EntityLink(
            id=id,
            from_entity_id=from_entity_id,
            relation_type=relation_type,
            to_entity_id=to_entity_id,
            source_id=source_id,
            confidence=confidence,
            created_at=now_iso(),
            updated_at=now_iso(),
        )
    )
    typer.echo(str(result))
