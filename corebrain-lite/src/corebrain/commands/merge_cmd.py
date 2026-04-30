from __future__ import annotations

import json

import typer
from typer.models import OptionInfo

from corebrain.repositories import TaskRepository
from corebrain.runtime import open_runtime, pages_dir
from corebrain.services.entity_service import TaskService
from corebrain.utils.jsonx import loads

merge_app = typer.Typer(add_completion=False, help="Merge proposal review commands")


def _normalize_option(value):
    return None if isinstance(value, OptionInfo) else value


def _load_metadata(row: dict) -> dict:
    metadata = row.get("metadata_json") or {}
    if isinstance(metadata, str):
        metadata = loads(metadata, default={}) or {}
    return metadata if isinstance(metadata, dict) else {}


def _proposal_rows(conn, *, include_done: bool = False):
    repo = TaskRepository(conn)
    rows = [row for row in repo.list() if row.get("task_type") == "review"]
    if include_done:
        return rows
    result = []
    for row in rows:
        if row.get("status") == "done":
            continue
        result.append(row)
    return result


@merge_app.command("proposals")
def merge_proposals(
    json_output: bool = typer.Option(False, "--json"),
    all_statuses: bool = typer.Option(False, "--all"),
):
    with open_runtime() as (_cfg, conn):
        rows = _proposal_rows(conn, include_done=all_statuses)
        payload_rows = []
        for row in rows:
            metadata = _load_metadata(row)
            groups = metadata.get("candidate_groups") or []
            group_statuses: dict = metadata.get("group_statuses") or {}
            decisions: list = metadata.get("decisions") or []
            decisions_by_group = {d["group_index"]: d for d in decisions}

            pending_count = 0
            if isinstance(groups, list):
                for g in groups:
                    if isinstance(g, dict) and group_statuses.get(g.get("group_index"), "pending") == "pending":
                        pending_count += 1

            task_status = row.get("status", "pending")
            if task_status == "done":
                status_label = "fully_resolved"
            elif pending_count == 0:
                status_label = "all_reviewed"
            else:
                status_label = f"{pending_count}_pending"

            payload_rows.append(
                {
                    "task_id": row["id"],
                    "title": row.get("title"),
                    "status": task_status,
                    "status_label": status_label,
                    "pending_groups": pending_count,
                    "updated_at": row.get("updated_at"),
                    "result_summary": row.get("result_summary") or "pending review",
                    "dedupe_report_page_id": metadata.get("dedupe_report_page_id"),
                    "group_count": len(groups) if isinstance(groups, list) else 0,
                    "groups": groups if isinstance(groups, list) else [],
                    "group_statuses": group_statuses,
                    "decisions": decisions,
                }
            )
        if json_output:
            typer.echo(json.dumps({"pending_merge_proposals": len(rows), "proposals": payload_rows}, ensure_ascii=False, indent=2))
            return
        typer.echo(f"pending_merge_proposals: {len(rows)}")
        for row in payload_rows:
            typer.echo(
                f"{row['task_id']} | groups={row['group_count']} | pending={row['pending_groups']} | "
                f"status_label={row['status_label']} | updated_at={row.get('updated_at') or ''} | "
                f"result={str(row['result_summary'])[:60]}"
            )
            for group in row["groups"]:
                if isinstance(group, dict):
                    gi = group.get("group_index")
                    gstatus = row["group_statuses"].get(gi, "pending")
                    decision = decisions_by_group.get(gi, {})
                    labels = group.get("entity_labels") or group.get("entity_ids") or []
                    why_matched = group.get("why_matched") or []
                    decision_str = ""
                    if decision:
                        merged_into = decision.get("merged_into", "")
                        decision_str = f" [{decision.get('decision')}]" + (f" → {merged_into}" if merged_into else "")
                    typer.echo(
                        f"  - group_index={gi} [{gstatus}]{decision_str} | "
                        f"suggested_canonical={group.get('suggested_canonical') or (group.get('entity_ids') or [None])[0]} | "
                        f"confidence={group.get('confidence')} | "
                        f"why={','.join(why_matched) if why_matched else '-'} | "
                        f"members={', '.join(labels)}"
                    )
                else:
                    typer.echo(f"  - members={', '.join(group)}")


@merge_app.command("diff")
def merge_diff(
    task_id: str = typer.Option(..., "--task"),
    group_index: int = None,
    json_output: bool = typer.Option(False, "--json"),
):
    group_index = _normalize_option(group_index)
    with open_runtime() as (_cfg, conn):
        repo = TaskRepository(conn)
        row = repo.get_by_id(task_id)
        if not row:
            raise typer.BadParameter(f"Unknown task: {task_id}")
        metadata = _load_metadata(row)
        groups = metadata.get("candidate_groups") or []
        group_statuses: dict = metadata.get("group_statuses") or {}
        decisions: list = metadata.get("decisions") or []
        decisions_by_group = {d["group_index"]: d for d in decisions}

        selected = None
        if group_index is None:
            for g in groups:
                if isinstance(g, dict):
                    gi = g.get("group_index")
                    if group_statuses.get(gi, "pending") == "pending":
                        selected = g
                        break
            if selected is None:
                selected = groups[0] if groups else None
        else:
            for g in groups:
                if isinstance(g, dict) and g.get("group_index") == group_index:
                    selected = g
                    break

        if selected is None:
            raise typer.BadParameter(f"No candidate group found for task={task_id} group_index={group_index}")

        gi = selected.get("group_index") if isinstance(selected, dict) else group_index or 1
        gstatus = group_statuses.get(gi, "pending")
        decision = decisions_by_group.get(gi, {})
        entity_ids = selected.get("entity_ids") if isinstance(selected, dict) else list(selected)
        entity_labels = selected.get("entity_labels") if isinstance(selected, dict) else list(selected)

        payload = {
            "task_id": task_id,
            "task_status": row.get("status"),
            "result_summary": row.get("result_summary") or "pending review",
            "group_index": gi,
            "group_status": gstatus,
            "group_decision": decision,
            "why_matched": selected.get("why_matched") if isinstance(selected, dict) else None,
            "confidence": selected.get("confidence") if isinstance(selected, dict) else None,
            "suggested_canonical": selected.get("suggested_canonical") if isinstance(selected, dict) else (entity_ids[0] if entity_ids else None),
            "members": entity_labels,
            "entity_ids": entity_ids,
            "merge_diff_preview": {
                "source_entities": entity_ids[1:],
                "target_entity": entity_ids[0] if entity_ids else None,
                "merge_count": max(len(entity_ids) - 1, 0),
            },
        }
        if json_output:
            typer.echo(json.dumps(payload, ensure_ascii=False, indent=2))
            return
        typer.echo(f"task_id: {payload['task_id']}")
        typer.echo(f"task_status: {payload['task_status']}")
        typer.echo(f"result_summary: {payload['result_summary']}")
        typer.echo(f"group_index: {payload['group_index']}")
        typer.echo(f"group_status: {payload['group_status']}")
        if payload["group_decision"]:
            d = payload["group_decision"]
            merged = d.get("merged_into", "")
            decision_repr = f"{d.get('decision')}" + (f" → {merged}" if merged else "")
            typer.echo(f"group_decision: {decision_repr}")
        if payload["why_matched"]:
            typer.echo(f"why_matched: {payload['why_matched']}")
        if payload["confidence"] is not None:
            typer.echo(f"confidence: {payload['confidence']}")
        typer.echo(f"suggested_canonical: {payload['suggested_canonical']}")
        typer.echo(f"members: {', '.join(payload['members'])}")
        typer.echo(f"merge_count: {payload['merge_diff_preview']['merge_count']}")
        typer.echo(f"target_entity: {payload['merge_diff_preview']['target_entity']}")
        if payload["merge_diff_preview"]["source_entities"]:
            typer.echo(f"source_entities: {', '.join(payload['merge_diff_preview']['source_entities'])}")


def _fmt_decision_row(decision: dict, task_id: str, task_updated_at: str, groups: list, group_statuses: dict) -> dict:
    """Build a flat ledger row from a single group decision."""
    gi = decision.get("group_index")
    group_info = None
    if isinstance(groups, list):
        for g in groups:
            if isinstance(g, dict) and g.get("group_index") == gi:
                group_info = g
                break
    why_matched = group_info.get("why_matched") if group_info else []
    confidence = group_info.get("confidence") if group_info else None
    suggested = group_info.get("suggested_canonical") if group_info else None
    entity_labels = group_info.get("entity_labels") if group_info else []
    entity_ids = group_info.get("entity_ids") if group_info else []
    gstatus = (group_statuses or {}).get(gi, "pending")
    return {
        "task_id": task_id,
        "task_updated_at": task_updated_at or "",
        "group_index": gi,
        "group_status": gstatus,
        "decision": decision.get("decision"),
        "merged_into": decision.get("merged_into") or "",
        "merged_aliases": decision.get("merged_aliases") or "",
        "confidence": confidence,
        "suggested_canonical": suggested or decision.get("merged_into") or "",
        "why_matched": why_matched or [],
        "members": entity_labels or entity_ids,
        "note": decision.get("note") or "",
        "relinked_links": decision.get("relinked_links") or 0,
        "relinked_timeline_events": decision.get("relinked_timeline_events") or 0,
        "relinked_tasks": decision.get("relinked_tasks") or 0,
        "relinked_pages": decision.get("relinked_pages") or 0,
    }


@merge_app.command("audit")
def merge_audit(
    task_id: str = typer.Option(None, "--task"),
    decision: str = typer.Option(None, "--decision"),   # approved | rejected | all
    json_output: bool = typer.Option(False, "--json"),
    limit: int = typer.Option(50, "--limit"),
):
    """
    Decision ledger: shows all merge decisions with evidence and outcomes.

    Use --task to filter by specific proposal task.
    Use --decision approved|rejected to filter by decision type.
    Use --limit to cap results (default 50).
    """
    with open_runtime() as (_cfg, conn):
        task_repo = TaskRepository(conn)
        rows = [row for row in task_repo.list() if row.get("task_type") == "review"]

        ledger: list[dict] = []
        page_rows = conn.execute(
            "SELECT id, title, path FROM pages WHERE page_type='report' AND title LIKE 'Merge Decision Ledger — %'"
        ).fetchall()
        page_rows = [dict(r) for r in page_rows]

        for row in rows:
            metadata = _load_metadata(row)
            groups: list = metadata.get("candidate_groups") or []
            group_statuses: dict = metadata.get("group_statuses") or {}
            decisions: list = metadata.get("decisions") or []
            decision_rows = []

            # Authoritative source: ledger pages
            for page in page_rows:
                title = page.get("title") or ""
                if f"{row['id']} / group " not in title:
                    continue
                if task_id is not None and row["id"] != task_id:
                    continue

                page_path = page.get("path")
                page_text = ""
                try:
                    if page_path:
                        with open(page_path, "r", encoding="utf-8") as fh:
                            page_text = fh.read()
                except OSError:
                    page_text = ""

                decision_value = "approved" if "- decision: approved" in page_text else ("rejected" if "- decision: rejected" in page_text else "unknown")
                d_filter = decision.lower().strip() if decision else "all"
                if d_filter != "all" and decision_value != d_filter:
                    continue

                group_index = None
                for line in page_text.splitlines():
                    if line.startswith("- group_index:"):
                        try:
                            group_index = int(line.split(":", 1)[1].strip())
                        except ValueError:
                            group_index = None
                        break
                if group_index is None:
                    continue
                decision_entry = next((d for d in decisions if d.get("group_index") == group_index), {})
                decision_rows.append(_fmt_decision_row(decision_entry | {"decision": decision_value}, row["id"], row.get("updated_at") or "", groups, group_statuses))

            if not decision_rows:
                for decision_entry in decisions:
                    if task_id is not None and row["id"] != task_id:
                        continue
                    d_filter = decision.lower().strip() if decision else "all"
                    if d_filter != "all" and decision_entry.get("decision") != d_filter:
                        continue
                    decision_rows.append(_fmt_decision_row(decision_entry, row["id"], row.get("updated_at") or "", groups, group_statuses))

            ledger.extend(decision_rows)

        ledger.sort(key=lambda r: r["task_updated_at"] or "", reverse=True)
        ledger = ledger[:limit]

        if json_output:
            typer.echo(json.dumps({"total_decisions": len(ledger), "ledger": ledger}, ensure_ascii=False, indent=2))
            return

        if not ledger:
            typer.echo("No decisions found.")
            return

        typer.echo(f"total_decisions: {len(ledger)}")
        typer.echo("")
        for row in ledger:
            members_str = ", ".join(row["members"]) if row["members"] else "-"
            why_str = ",".join(row["why_matched"]) if row["why_matched"] else "-"
            note_str = f" | note={row['note']}" if row["note"] else ""
            relink_parts = []
            if row["relinked_links"]:
                relink_parts.append(f"links={row['relinked_links']}")
            if row["relinked_tasks"]:
                relink_parts.append(f"tasks={row['relinked_tasks']}")
            if row["relinked_pages"]:
                relink_parts.append(f"pages={row['relinked_pages']}")
            relink_str = f" | relink={' '.join(relink_parts)}" if relink_parts else ""
            merged_str = f" → {row['merged_into']}" if row["merged_into"] else " [rejected]"
            typer.echo(
                f"[{row['group_status']}] {row['task_id']} g={row['group_index']} "
                f"{row['decision']}{merged_str}"
                + (f" | confidence={row['confidence']}" if row["confidence"] is not None else "")
                + f" | why={why_str} | canonical={row['suggested_canonical']}"
                + f" | members={members_str[:60]}"
                + note_str
                + relink_str
            )


@merge_app.command("approve")
def merge_approve(
    task_id: str = typer.Option(..., "--task"),
    note: str = None,
    group_index: int = None,
    json_output: bool = typer.Option(False, "--json"),
):
    with open_runtime() as (cfg, conn):
        service = TaskService(conn, pages_dir(cfg))
        result = service.complete_merge_proposal(task_id, approve=True, note=note, group_index=group_index)
        if not result:
            raise typer.BadParameter(f"Unable to approve proposal task={task_id} group_index={group_index}")

        # Build readable summary instead of dumping raw dict
        metadata = _load_metadata(result)
        decisions: list = metadata.get("decisions") or []
        group_statuses: dict = metadata.get("group_statuses") or {}
        groups: list = metadata.get("candidate_groups") or []

        latest = decisions[-1] if decisions else {}
        pending = sum(1 for s in group_statuses.values() if s == "pending")
        task_status = result.get("status", "pending")

        if json_output:
            typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
            return

        decision_emoji = "✅" if latest.get("decision") == "approved" else "❌"
        typer.echo(f"{decision_emoji} Merge {latest.get('decision')} | group={latest.get('group_index')} | task={task_id}")
        if latest.get("merged_into"):
            typer.echo(f"   merged_into : {latest.get('merged_into')}")
            typer.echo(f"   merged_aliases : {latest.get('merged_aliases', '-')}")
            typer.echo(f"   merge_count : {latest.get('merged_count', 0)}")
            typer.echo(f"   relinked   : links={latest.get('relinked_links', 0)} tasks={latest.get('relinked_tasks', 0)} pages={latest.get('relinked_pages', 0)}")
        if latest.get("note"):
            typer.echo(f"   note       : {latest.get('note')}")
        typer.echo(f"   task_status: {task_status}" + (f" | {pending} groups still pending" if pending else " | fully resolved"))


@merge_app.command("reject")
def merge_reject(
    task_id: str = typer.Option(..., "--task"),
    note: str = None,
    group_index: int = None,
    json_output: bool = typer.Option(False, "--json"),
):
    with open_runtime() as (cfg, conn):
        service = TaskService(conn, pages_dir(cfg))
        result = service.complete_merge_proposal(task_id, approve=False, note=note, group_index=group_index)
        if not result:
            raise typer.BadParameter(f"Unable to reject proposal task={task_id} group_index={group_index}")

        if json_output:
            typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
            return

        metadata = _load_metadata(result)
        decisions: list = metadata.get("decisions") or []
        group_statuses: dict = metadata.get("group_statuses") or {}
        pending = sum(1 for s in group_statuses.values() if s == "pending")
        task_status = result.get("status", "pending")

        latest = decisions[-1] if decisions else {}
        typer.echo(f"❌ Merge rejected | group={latest.get('group_index')} | task={task_id}")
        if latest.get("note"):
            typer.echo(f"   note       : {latest.get('note')}")
        typer.echo(f"   task_status: {task_status}" + (f" | {pending} groups still pending" if pending else " | fully resolved"))
