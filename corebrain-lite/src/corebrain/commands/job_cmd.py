from __future__ import annotations

from pathlib import Path
import json

import typer

from corebrain.runtime import open_runtime
from corebrain.services.dream_status import run_dream_status
from corebrain.utils.jsonx import loads

job_app = typer.Typer(add_completion=False, help="Job commands")


@job_app.command("list")
def job_list(
    status: str = typer.Option(None, "--status", help="Filter by job status"),
    job_type: str = typer.Option(None, "--type", help="Filter by job type"),
    limit: int = typer.Option(20, "--limit", help="Maximum rows to show"),
    json_output: bool = typer.Option(False, "--json"),
):
    with open_runtime() as (_cfg, conn):
        q = "SELECT * FROM jobs WHERE 1=1"
        params: list[object] = []
        if status:
            q += " AND status=?"
            params.append(status)
        if job_type:
            q += " AND job_type=?"
            params.append(job_type)
        q += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(limit)
        rows = [dict(r) for r in conn.execute(q, params).fetchall()]
        if json_output:
            typer.echo(json.dumps({"count": len(rows), "jobs": rows}, ensure_ascii=False, indent=2))
            return
        for row in rows:
            result = row.get("result_json") or {}
            payload = row.get("payload_json") or {}
            if isinstance(result, str):
                result = loads(result, default={}) or {}
            if isinstance(payload, str):
                payload = loads(payload, default={}) or {}
            typer.echo(
                f"{row['id']} | {row['job_type']} | status={row['status']} | created_at={row.get('created_at') or ''} | finished_at={row.get('finished_at') or ''} | priority={row.get('priority')}"
            )
            if row.get("error_message"):
                typer.echo(f"  error: {row['error_message']}")
            if result.get("report_path"):
                typer.echo(f"  report_path: {result['report_path']}")
            if payload:
                typer.echo(f"  payload_keys: {', '.join(sorted(payload.keys()))}")


@job_app.command("status")
def job_status():
    report = run_dream_status()
    typer.echo(report.summary_line())
    for job in report.jobs:
        bits = [f"{job.job_type}", f"status={job.status}"]
        if job.created_at:
            bits.append(f"created_at={job.created_at}")
        if job.finished_at:
            bits.append(f"finished_at={job.finished_at}")
        if job.report_path:
            bits.append(f"report_path={job.report_path}")
        if job.proposal_task_id:
            bits.append(f"proposal_task={job.proposal_task_id}")
        typer.echo(" | ".join(bits))
