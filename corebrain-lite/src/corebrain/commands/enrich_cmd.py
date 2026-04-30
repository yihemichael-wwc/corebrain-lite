from __future__ import annotations

import json
from pathlib import Path

import typer

from corebrain.services.imports import import_markdown_directory

enrich_app = typer.Typer(add_completion=False, help="Batch enrichment commands")


@enrich_app.command("import")
def enrich_import(
    path: Path = typer.Option(..., "--path", exists=True, file_okay=False, dir_okay=True, readable=True),
    platform: str = typer.Option("import", "--platform"),
    author: str = typer.Option("CoreBrain Import", "--author"),
    apply: bool = typer.Option(False, "--apply"),
    json_output: bool = typer.Option(True, "--json/--no-json"),
):
    report = import_markdown_directory(path, platform=platform, author=author, dry_run=not apply)
    payload = {
        "apply": apply,
        "scanned_files": report.scanned_files,
        "planned_sources": report.planned_sources,
        "planned_tasks": report.planned_tasks,
        "planned_entities": report.planned_entities,
        "planned_links": report.planned_links,
        "imported_sources": report.imported_sources,
        "deduped_sources": report.deduped_sources,
        "skipped_sources": report.skipped_sources,
        "planned_paths": report.planned_paths,
        "planned_source_pages": report.planned_source_pages,
        "planned_link_paths": report.planned_link_paths,
        "imported_paths": report.imported_paths,
        "imported_source_pages": report.imported_source_pages,
        "deduped_paths": report.deduped_paths,
        "skipped_paths": report.skipped_paths,
    }
    if json_output:
        typer.echo(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    typer.echo(f"apply: {apply}")
    typer.echo(f"scanned_files: {report.scanned_files}")
    typer.echo(f"planned_sources: {report.planned_sources}")
    typer.echo(f"planned_tasks: {report.planned_tasks}")
    typer.echo(f"planned_entities: {report.planned_entities}")
    typer.echo(f"planned_links: {report.planned_links}")
    typer.echo(f"imported_sources: {report.imported_sources}")
    typer.echo(f"deduped_sources: {report.deduped_sources}")
    typer.echo(f"skipped_sources: {report.skipped_sources}")
    for item in report.planned_source_pages:
        typer.echo(f"planned_source_page: {item['page_path']}")
    for item in report.imported_source_pages:
        typer.echo(f"imported_source_page: {item['page_path']}")
