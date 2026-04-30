from __future__ import annotations

import typer

from corebrain.repositories import TaskRepository
from corebrain.runtime import open_runtime
from corebrain.utils.jsonx import loads
from corebrain.services.dream_cycle import run_dream_cycle
from corebrain.services.dream_dedupe import run_dream_dedupe
from corebrain.services.dream_notify import run_dream_notify
from corebrain.services.dream_repair import run_dream_repair
from corebrain.services.dream_remind import run_dream_remind
from corebrain.services.dream_runner import run_dream_once
from corebrain.services.dream_status import run_dream_status


dream_app = typer.Typer(help="Dream Cycle maintenance commands")


@dream_app.command("scan")
def dream_scan():
    report = run_dream_cycle()
    typer.echo(f"job_id: {report.job_id}")
    typer.echo(f"scanned_entities: {report.scanned_entities}")
    typer.echo(f"scanned_tasks: {report.scanned_tasks}")
    typer.echo(f"scanned_sources: {report.scanned_sources}")
    typer.echo(f"report_path: {report.report_path}")
    for note in report.notes:
        typer.echo(f"note: {note}")


@dream_app.command("dedupe")
def dream_dedupe():
    report = run_dream_dedupe()
    typer.echo(f"job_id: {report.job_id}")
    typer.echo(f"duplicate_groups: {len(report.groups)}")
    typer.echo(f"report_path: {report.report_path}")
    for group in report.groups:
        typer.echo(f"group: {', '.join(group)}")
    if report.proposal_task_id:
        typer.echo(f"proposal_task_id: {report.proposal_task_id}")
        typer.echo("proposal_task: A merge-review task has been created — use 'corebrain task get <task_id>' to review.")


@dream_app.command("repair")
def dream_repair():
    report = run_dream_repair()
    typer.echo(f"job_id: {report.job_id}")
    typer.echo(f"repaired_entities: {report.repaired_entities}")
    typer.echo(f"report_path: {report.report_path}")
    for repair in report.repairs:
        typer.echo(f"repair: {repair}")


@dream_app.command("remind")
def dream_remind():
    report = run_dream_remind()
    typer.echo(f"job_id: {report.job_id}")
    typer.echo(f"report_path: {report.report_path}")
    typer.echo(f"urgent: {len(report.urgent)}")
    typer.echo(f"followup: {len(report.followup)}")
    typer.echo(f"compression: {len(report.compression)}")
    for reminder in report.reminders:
        typer.echo(f"reminder: {reminder}")


@dream_app.command("notify")
def dream_notify(push: bool = typer.Option(False, "--push", help="Push to Telegram when env vars are set; notifications are grouped into urgent / follow-up / compression")):
    remind_report = run_dream_remind()
    report = run_dream_notify(remind_report.reminders, push=push)
    typer.echo(f"job_id: {report.job_id}")
    typer.echo(f"report_path: {report.report_path}")
    typer.echo(f"pushed: {report.pushed}")
    if report.push_destination:
        typer.echo(f"push_destination: {report.push_destination}")
    for notification in report.notifications:
        typer.echo(f"notification: {notification}")


@dream_app.command("status")
def dream_status():
    report = run_dream_status()
    typer.echo(report.summary_line())
    for job in report.jobs:
        status_bits = [f"{job.job_type}", f"status={job.status}"]
        if job.pushed is not None:
            status_bits.append(f"pushed={job.pushed}")
        if job.push_destination:
            status_bits.append(f"push_destination={job.push_destination}")
        if job.report_path:
            status_bits.append(f"report_path={job.report_path}")
        if job.proposal_task_id:
            status_bits.append(f"proposal_task={job.proposal_task_id}")
        typer.echo(" | ".join(status_bits))
    if report.pending_merge_proposals > 0:
        typer.echo(f"pending_merge_proposals: {report.pending_merge_proposals}")


@dream_app.command("run")
def dream_run():
    report = run_dream_once()
    typer.echo(f"scan_job_id: {report.scan_job_id}")
    typer.echo(f"dedupe_job_id: {report.dedupe_job_id}")
    typer.echo(f"repair_job_id: {report.repair_job_id}")
    typer.echo(f"remind_job_id: {report.remind_job_id}")
    if report.proposal_task_id:
        typer.echo(f"proposal_task_id: {report.proposal_task_id}")


@dream_app.command("proposals")
def dream_proposals():
    with open_runtime() as (_cfg, conn):
        repo = TaskRepository(conn)
        rows = [row for row in repo.list(status="pending") if row.get("task_type") == "review"]
        typer.echo(f"pending_merge_proposals: {len(rows)}")
        for row in rows:
            metadata = row.get("metadata_json") or {}
            if isinstance(metadata, str):
                metadata = loads(metadata, default={}) or {}
            groups = metadata.get("candidate_groups") or []
            group_count = len(groups) if isinstance(groups, list) else 0
            updated_at = row.get("updated_at") or ""
            result_summary = row.get("result_summary") or "pending review"
            typer.echo(
                f"{row['id']} | groups={group_count} | updated_at={updated_at} | status={row['status']} | result={result_summary} | title={row['title']}"
            )
