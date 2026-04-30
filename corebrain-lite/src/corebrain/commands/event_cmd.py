from __future__ import annotations

import typer

from typing import Annotated, Optional

from corebrain.models import TimelineEvent
from corebrain.services.ingest import add_event
from corebrain.utils.time import now_iso


StrOpt = Annotated[Optional[str], typer.Option()]


def event_command(
    id: str = typer.Option(..., "--id"),
    entity_id: str = typer.Option(..., "--entity"),
    event_type: str = typer.Option(..., "--type"),
    event_time: StrOpt = None,
    title: StrOpt = None,
    description: StrOpt = None,
    source_id: StrOpt = None,
    related_entity_id: StrOpt = None,
    task_id: StrOpt = None,
    importance: int = typer.Option(3, "--importance"),
    confidence: float = typer.Option(0.7, "--confidence"),
):
    result = add_event(
        TimelineEvent(
            id=id,
            entity_id=entity_id,
            event_type=event_type,
            event_time=event_time or now_iso(),
            title=title,
            description=description,
            source_id=source_id,
            related_entity_id=related_entity_id,
            task_id=task_id,
            importance=importance,
            confidence=confidence,
            created_at=now_iso(),
        )
    )
    typer.echo(str(result))
