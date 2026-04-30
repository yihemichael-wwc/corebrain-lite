from __future__ import annotations

from pathlib import Path
import json

import typer

from corebrain.runtime import open_runtime
from corebrain.services.imports import import_json_directory, import_markdown_directory

import_app = typer.Typer(add_completion=False, help="Import commands")


@import_app.command("json")
def import_json(
    path: Path = typer.Option(..., "--path", exists=True, file_okay=False, dir_okay=True, readable=True),
    dry_run: bool = typer.Option(False, "--dry-run"),
    json_output: bool = typer.Option(False, "--json"),
):
    with open_runtime() as (_cfg, _conn):
        report = import_json_directory(path, dry_run=dry_run)
        entity_candidates = getattr(report, "entity_candidate_summary", [])
        entity_min_confidence = getattr(report, "entity_promotion_min_confidence", None)
        payload = {
            "dry_run": dry_run,
            "scanned_files": report.scanned_files,
            "planned_conversations": getattr(report, "planned_conversations", 0),
            "imported_conversations": getattr(report, "imported_conversations", 0),
            "planned_note_tasks": getattr(report, "planned_note_tasks", 0),
            "message_task_min_score": getattr(report, "message_task_min_score", None),
            "task_import_min_score": getattr(report, "task_import_min_score", None),
            "entity_import_min_confidence": entity_min_confidence,
            "planned_sources": report.planned_sources,
            "planned_tasks": report.planned_tasks,
            "planned_entities": report.planned_entities,
            "planned_links": report.planned_links,
            "planned_message_excerpts": getattr(report, "planned_message_excerpts", []),
            "message_task_candidates": getattr(report, "message_task_candidates", []),
            "entity_promotion_min_confidence": entity_min_confidence,
            "entity_candidate_summary": entity_candidates,
            "planned_entity_candidates": {
                "min_confidence": entity_min_confidence,
                "all": entity_candidates,
                "promoted": [item for item in entity_candidates if item.get("promoted")],
                "filtered": [item for item in entity_candidates if not item.get("promoted")],
            },
            "message_task_signal_summary": [
                {
                    "message_id": item.get("message_id"),
                    "score": item.get("score"),
                    "reason": item.get("reason"),
                    "matched_signals": item.get("matched_signals", []),
                }
                for item in getattr(report, "message_task_candidates", [])
            ],
            "imported_sources": report.imported_sources,
            "search_refreshed": getattr(report, "search_refreshed", False),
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
        typer.echo(f"dry_run: {dry_run}")
        typer.echo(f"scanned_files: {report.scanned_files}")
        typer.echo(f"planned_sources: {report.planned_sources}")
        typer.echo(f"planned_tasks: {report.planned_tasks}")
        typer.echo(f"planned_entities: {report.planned_entities}")
        typer.echo(f"planned_links: {report.planned_links}")
        typer.echo(f"planned_message_excerpts: {len(getattr(report, 'planned_message_excerpts', []))}")
        typer.echo(f"message_task_candidates: {len(getattr(report, 'message_task_candidates', []))}")
        typer.echo(f"imported_sources: {report.imported_sources}")
        typer.echo(f"search_refreshed: {getattr(report, 'search_refreshed', False)}")
        typer.echo(f"deduped_sources: {report.deduped_sources}")
        typer.echo(f"skipped_sources: {report.skipped_sources}")
        for item in report.planned_paths:
            typer.echo(f"planned: {item}")
        for item in report.planned_source_pages:
            typer.echo(f"planned_source_page: {item['page_path']}")
        for item in report.planned_link_paths:
            typer.echo(f"planned_link: {item['source']} -> {item['to']}")
        for item in report.imported_paths:
            typer.echo(f"imported: {item}")
        for item in report.imported_source_pages:
            typer.echo(f"imported_source_page: {item['page_path']}")
        for item in report.deduped_paths:
            typer.echo(f"deduped: {item}")
        for item in report.skipped_paths:
            typer.echo(f"skipped: {item}")


@import_app.command("markdown")
def import_markdown(
    path: Path = typer.Option(..., "--path", exists=True, file_okay=False, dir_okay=True, readable=True),
    platform: str = typer.Option("import", "--platform"),
    author: str = typer.Option("CoreBrain Import", "--author"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    json_output: bool = typer.Option(False, "--json"),
):
    report = import_markdown_directory(path, platform=platform, author=author, dry_run=dry_run)
    applied_candidates = getattr(report, "applied_entity_candidates", [])
    payload = {
        "dry_run": dry_run,
        "scanned_files": report.scanned_files,
        "planned_sources": report.planned_sources,
        "planned_tasks": report.planned_tasks,
        "planned_entities": report.planned_entities,
        "planned_links": report.planned_links,
        "imported_tasks": getattr(report, "imported_tasks", 0),
        "imported_entities": getattr(report, "imported_entities", 0),
        "imported_links": getattr(report, "imported_links", 0),
        "entity_import_min_confidence": getattr(report, "entity_promotion_min_confidence", None),
        "entity_promotion_min_confidence": getattr(report, "entity_promotion_min_confidence", None),
        "entity_candidate_summary": getattr(report, "entity_candidate_summary", []),
        "applied_entity_candidates": applied_candidates,
        "applied_entity_candidates_summary": {
            "promoted": [item for item in applied_candidates if item.get("promoted")],
            "filtered": [item for item in applied_candidates if not item.get("promoted")],
        },
        "planned_entity_candidates": {
            "min_confidence": getattr(report, "entity_promotion_min_confidence", None),
            "all": getattr(report, "entity_candidate_summary", []),
            "promoted": [item for item in getattr(report, "entity_candidate_summary", []) if item.get("promoted")],
            "filtered": [item for item in getattr(report, "entity_candidate_summary", []) if not item.get("promoted")],
        },
        "imported_sources": report.imported_sources,
        "search_refreshed": getattr(report, "search_refreshed", False),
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
    typer.echo(f"dry_run: {dry_run}")
    typer.echo(f"scanned_files: {report.scanned_files}")
    typer.echo(f"planned_sources: {report.planned_sources}")
    typer.echo(f"planned_tasks: {report.planned_tasks}")
    typer.echo(f"planned_entities: {report.planned_entities}")
    typer.echo(f"planned_links: {report.planned_links}")
    typer.echo(f"planned_message_excerpts: {len(getattr(report, 'planned_message_excerpts', []))}")
    typer.echo(f"message_task_candidates: {len(getattr(report, 'message_task_candidates', []))}")
    typer.echo(f"imported_sources: {report.imported_sources}")
    typer.echo(f"deduped_sources: {report.deduped_sources}")
    typer.echo(f"skipped_sources: {report.skipped_sources}")
    for item in report.planned_paths:
        typer.echo(f"planned: {item}")
    for item in report.planned_source_pages:
        typer.echo(f"planned_source_page: {item['page_path']}")
    for item in report.planned_link_paths:
        typer.echo(f"planned_link: {item['source']} -> {item['to']}")
    for item in report.imported_paths:
        typer.echo(f"imported: {item}")
    for item in report.imported_source_pages:
        typer.echo(f"imported_source_page: {item['page_path']}")
    for item in report.deduped_paths:
        typer.echo(f"deduped: {item}")
    for item in report.skipped_paths:
        typer.echo(f"skipped: {item}")
