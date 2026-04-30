from __future__ import annotations

import json

import typer

from corebrain.repositories import SearchRepository
from corebrain.runtime import open_runtime
from corebrain.utils.markdown import read_markdown_text, render_page_result


def search_command(
    query: str = typer.Argument(...),
    limit: int = typer.Option(20, "--limit", "-l"),
    json_output: bool = typer.Option(False, "--json"),
):
    with open_runtime() as (cfg, conn):
        repo = SearchRepository(conn)
        results = repo.search(query, limit=limit, type_order=cfg.search_result_type_order)
        if json_output:
            payload = []
            for row in results:
                payload.append({
                    "target_type": row.get("target_type"),
                    "target_id": row.get("target_id"),
                    "title": row.get("title"),
                    "summary": row.get("summary") or "",
                    "page_path": row.get("page_path"),
                    "result_group": row.get("result_group"),
                    "search_score": row.get("search_score"),
                })
            typer.echo(json.dumps({"query": query, "limit": limit, "results": payload}, ensure_ascii=False, indent=2))
            return
        grouped_rows: dict[str, list[dict]] = {"knowledge": [], "evidence": [], "action": [], "other": []}
        for row in results:
            grouped_rows.setdefault(row.get("result_group") or "other", []).append(row)

        group_order = ["knowledge", "evidence", "action", "other"]
        printed_any = False
        for group_name in group_order:
            rows = grouped_rows.get(group_name) or []
            if not rows:
                continue
            if printed_any:
                typer.echo("")
            typer.echo(f"[{group_name.upper()}]")
            for index, row in enumerate(rows, start=1):
                page_path = row.get("page_path")
                markdown_text = read_markdown_text(page_path)
                rendered = render_page_result(page=row, markdown_text=markdown_text)
                typer.echo(f"{index}. {rendered}")
                score = row.get("search_score")
                if score is not None:
                    typer.echo(f"   Score: {score:.4f}")
                if index != len(rows):
                    typer.echo("")
            printed_any = True
