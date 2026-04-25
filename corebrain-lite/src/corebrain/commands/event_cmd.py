from __future__ import annotations

import typer

from corebrain.models import TimelineEvent
from corebrain.services.ingest import add_event
from corebrain.utils.time import now_iso


def event_command(
    id: str = typer.Option(..., "--id"),
    entity_id: str = typer.Option(..., "--entity"),
    event_type: str = typer.Option(..., "--type"),
    event_time: str = typer.Option(None, "--time"),
    title: str = typer.Option(None, "--title"),
    description: str = typer.Option(None, "--description"),
    source_id: str = typer.Option(None, "--source"),
    related_entity_id: str = typer.Option(None, "--related-entity"),
    task_id: str = typer.Option(None, "--task"),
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
