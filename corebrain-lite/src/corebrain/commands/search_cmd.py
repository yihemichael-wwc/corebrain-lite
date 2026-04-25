from __future__ import annotations

import typer

from corebrain.services.indexing import search


def search_command(query: str = typer.Argument(...), limit: int = typer.Option(20, "--limit", "-l")):
    results = search(query, limit=limit)
    for row in results:
        typer.echo(f"{row['target_type']} {row['target_id']}: {row['title']} :: {row.get('summary','')}")
