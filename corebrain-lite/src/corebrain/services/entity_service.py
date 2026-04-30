from __future__ import annotations

import json
import os
from pathlib import Path

from corebrain.models import Entity, TimelineEvent, Page, Task, EntityLink
from corebrain.repositories import EntityRepository, LinkRepository, TimelineRepository, PageRepository, TaskRepository, SearchRepository
from corebrain.utils.slug import slugify
from corebrain.utils.time import now_iso
from corebrain.utils.markdown import build_summary_preview, render_book_section_links, read_text_file
from corebrain.utils.jsonx import dumps, loads


def _entity_dict(entity) -> dict:
    if isinstance(entity, dict):
        return entity
    if hasattr(entity, "model_dump"):
        return entity.model_dump()
    if hasattr(entity, "__dict__"):
        return dict(entity.__dict__)
    return dict(entity)


def _render_profile(entity: dict) -> str:
    entity = _entity_dict(entity)
    metadata = entity.get("metadata_json") or {}
    if isinstance(metadata, str):
        metadata = loads(metadata, default={}) or {}
    profile = metadata.get("render_profile") or metadata.get("layout")
    if profile:
        return str(profile)
    if entity.get("entity_type") == "book":
        return "book"
    if metadata.get("chapters") or metadata.get("toc") or metadata.get("sections"):
        return "book"
    return "entity"


def _source_page_link(source: dict) -> str:
    source = _entity_dict(source)
    slug = slugify(source.get("title") or source.get("id") or "source")
    label = source.get("title") or source.get("url") or source.get("id") or "source"
    return f"- [{label}](../sources/{slug}.md) [{source.get('id')}]"


def _extract_ledger_field(content: str, field: str) -> str:
    prefix = f"- {field}: "
    for line in content.splitlines():
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return ""


def _governance_ledger_link(entity_page_path: str | None, ledger_page: dict) -> tuple[str, str]:
    """Build a single ledger entry block. Returns (normalized_decision, rendered_block).
    normalized_decision is 'approved', 'rejected', or '' (unknown)."""
    ledger_label = ledger_page.get("title") or ledger_page.get("id") or "ledger"
    ledger_path = ledger_page.get("path") or ""
    page_summary = (ledger_page.get("summary") or "").strip()
    decision = merged_into = why_matched = note = ""
    if ledger_path:
        try:
            content = read_text_file(ledger_path)
        except Exception:
            content = ""
        if content:
            decision = _extract_ledger_field(content, "decision")
            merged_into = _extract_ledger_field(content, "merged_into")
            why_matched = _extract_ledger_field(content, "why_matched")
            note = _extract_ledger_field(content, "note")
    # Normalize decision to approved / rejected / ''
    decision_lower = decision.lower()
    if "approv" in decision_lower:
        normalized = "approved"
    elif "reject" in decision_lower:
        normalized = "rejected"
    else:
        normalized = ""
    if entity_page_path and ledger_path:
        rel_path = os.path.relpath(ledger_path, start=str(Path(entity_page_path).parent))
    else:
        rel_path = ledger_path or ""
    lines = [f"- [{ledger_label}]({rel_path}) [{ledger_page.get('id')}]"]
    if decision:
        lines.append(f"  - decision: {decision}")
    if merged_into:
        lines.append(f"  - merged_into: {merged_into}")
    if why_matched:
        lines.append(f"  - why_matched: {why_matched}")
    if note:
        lines.append(f"  - note: {note}")
    if not (decision or merged_into or why_matched or note) and page_summary:
        summary = page_summary.replace("\n", " ")
        if len(summary) > 180:
            summary = summary[:177].rstrip() + "..."
        lines[0] = f"{lines[0]} — {summary}"
    return normalized, "\n".join(lines)


def _merge_governance_slug(task_id: str, group_index: int) -> str:
    return slugify(f"merge-governance-{task_id}-{group_index}")


class EntityService:
    def __init__(self, conn, pages_dir: Path):
        self.conn = conn
        self.pages_dir = pages_dir
        self.entities = EntityRepository(conn)
        self.pages = PageRepository(conn)
        self.timeline = TimelineRepository(conn)
        self.search = SearchRepository(conn)

    def upsert_entity(self, entity: Entity):
        record = self.entities.upsert(entity)
        page = self.pages.get_by_entity(entity.id)
        if page is None:
            profile = _render_profile(entity)
            page = Page(
                id=f"pag_{entity.id}",
                page_type="entity",
                title=entity.canonical_name,
                slug=slugify(entity.canonical_name),
                path=str(self.pages_dir / "entities" / f"{slugify(entity.canonical_name)}.md"),
                entity_id=entity.id,
                domain=entity.domain,
                template_name="book.md.j2" if profile == "book" else "entity.md.j2",
                status="active",
                summary=entity.summary,
                hash=None,
                created_at=now_iso(),
                updated_at=now_iso(),
                indexed_at=None,
            )
            self.pages.upsert(page)
        self.render_entity_page(entity.id)
        self.reindex_entity(entity.id)
        return record

    def add_event(self, event: TimelineEvent):
        record = self.timeline.add(event)
        self.render_entity_page(event.entity_id)
        self.reindex_entity(event.entity_id)
        return record

    def link(self, link: EntityLink):
        return LinkRepository(self.conn).add(link)

    def _render_book_page(self, entity: dict, page: dict, links: list[dict], sources: list[dict]):
        metadata = entity.get("metadata_json") or {}
        if isinstance(metadata, str):
            metadata = loads(metadata, default={}) or {}
        chapters = metadata.get("chapters") or metadata.get("toc") or metadata.get("sections") or []
        chapter_links = render_book_section_links(page.get("path"), chapters)

        body = [
            "---",
            "page_type: entity",
            f"page_id: {page['id']}",
            f"entity_id: {entity['id']}",
            f"entity_type: {entity['entity_type']}",
            f"domain: {entity['domain']}",
            f"status: {entity['status']}",
            f"confidence: {entity['confidence']}",
            "---",
            "",
            f"# {entity['canonical_name']}",
            "",
            "## Current Truth",
            entity.get("summary") or "",
            "",
            "## Contents",
            "\n".join(chapter_links) if chapter_links else "- none",
            "",
            "## Key Facts",
            f"- subtype: {entity.get('subtype') or ''}",
            f"- description: {entity.get('description') or ''}",
            "",
            "## Relationships",
            "\n".join([f"- {l['relation_type']}: {l['to_entity_id']}" for l in links]) or "- none",
            "",
            "## Sources",
            "\n".join([_source_page_link(s) for s in sources]) or "- none",
        ]
        path = Path(page["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(body), encoding="utf-8")
        updated_page = Page(**{**page, "summary": entity.get("summary"), "indexed_at": now_iso()})
        self.pages.upsert(updated_page)
        return path

    def render_entity_page(self, entity_id: str):
        entity = self.entities.get_by_id(entity_id)
        if not entity:
            return None
        page = self.pages.get_by_entity(entity_id)
        if not page:
            return None
        links = LinkRepository(self.conn).list_for_entity(entity_id)
        sources = self.conn.execute(
            "SELECT s.* FROM sources s JOIN timeline_events e ON e.source_id = s.id WHERE e.entity_id=? ORDER BY e.event_time DESC",
            (entity_id,),
        ).fetchall()
        source_links = []
        for s in sources:
            slug = slugify(s['title'] or s['id'])
            source_links.append((s, slug))
        if _render_profile(entity) == "book":
            return self._render_book_page(entity, page, links, sources)

        events = self.timeline.list_for_entity(entity_id)
        timeline_lines = [f"- {e['event_time']}: {e.get('title') or e['event_type']}" for e in events]
        governance_events = [e for e in events if str(e.get('event_type') or '').startswith('merge_')]
        governance_lines = []
        for e in governance_events:
            related = e.get('related_entity_id')
            related_text = f" -> {related}" if related else ""
            meta = e.get('metadata_json') or {}
            if isinstance(meta, str):
                try:
                    meta = loads(meta, default={}) or {}
                except Exception:
                    meta = {}
            task_ref = meta.get('task_id') or e.get('task_id') or ''
            group_ref = meta.get('group_index')
            task_text = f" task={task_ref}" if task_ref else ""
            group_text = f" group={group_ref}" if group_ref is not None else ""
            governance_lines.append(f"- {e['event_time']}: {e.get('title') or e['event_type']}{task_text}{group_text}{related_text}")
        ledger_rows = self.conn.execute(
            "SELECT id, title, path, summary, updated_at FROM pages WHERE page_type='report' AND entity_id=? AND title LIKE 'Merge Decision Ledger — %' ORDER BY updated_at DESC",
            (entity_id,),
        ).fetchall()
        governance_limit = 5
        governance_ledger_rows = [dict(r) for r in ledger_rows[:governance_limit]]
        approved_rows = []
        rejected_rows = []
        unknown_rows = []
        for row in governance_ledger_rows:
            normalized, block = _governance_ledger_link(page.get("path"), row)
            if normalized == "approved":
                approved_rows.append(block)
            elif normalized == "rejected":
                rejected_rows.append(block)
            else:
                unknown_rows.append(block)
        remaining_governance = max(len(ledger_rows) - governance_limit, 0)
        if remaining_governance:
            unknown_rows.append(f"- ... and {remaining_governance} more")
        governance_ledger_lines = []
        if approved_rows:
            governance_ledger_lines.append("### Approved\n" + "\n".join(approved_rows))
        if rejected_rows:
            governance_ledger_lines.append("### Rejected\n" + "\n".join(rejected_rows))
        if unknown_rows:
            governance_ledger_lines.append("### Unknown\n" + "\n".join(unknown_rows))
        relationship_lines = [f"- {l['relation_type']}: {l['to_entity_id']}" for l in links]
        body = [
            "---",
            "page_type: entity",
            f"page_id: {page['id']}",
            f"entity_id: {entity['id']}",
            f"entity_type: {entity['entity_type']}",
            f"domain: {entity['domain']}",
            f"status: {entity['status']}",
            f"confidence: {entity['confidence']}",
            "---",
            "",
            f"# {entity['canonical_name']}",
            "",
            "## Current Truth",
            entity.get("summary") or "",
            "",
            "## Key Facts",
            f"- subtype: {entity.get('subtype') or ''}",
            f"- description: {entity.get('description') or ''}",
            "",
            "## Relationships",
            "\n".join(relationship_lines) or "- none",
            "",
            "## Timeline",
            "\n".join(timeline_lines) or "- none",
            "",
            "## Governance Index",
            "\n".join(governance_ledger_lines) or "- none",
            "",
            "## Governance",
            "\n".join(governance_lines) or "- none",
            "",
            "## Sources",
            "\n".join([_source_page_link(s) for s in sources]) or "- none",
        ]
        path = Path(page["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(body), encoding="utf-8")
        updated_page = Page(**{**page, "summary": entity.get("summary"), "indexed_at": now_iso()})
        self.pages.upsert(updated_page)
        return path

    def reindex_entity(self, entity_id: str):
        entity = self.entities.get_by_id(entity_id)
        page = self.pages.get_by_entity(entity_id)
        if not entity or not page:
            return None
        body = read_text_file(page["path"])
        self.search.upsert("entity", entity_id, entity["canonical_name"], build_summary_preview(body), body, entity.get("domain") or "core")
        self.conn.commit()
        return True


class TaskService:
    def __init__(self, conn, pages_dir: Path | None = None):
        self.conn = conn
        self.pages_dir = pages_dir or Path("brain/pages")
        self.entities = EntityRepository(conn)
        self.tasks = TaskRepository(conn)
        self.pages = PageRepository(conn)
        self.timeline = TimelineRepository(conn)
        self.search = SearchRepository(conn)

    def create_task(self, task: Task):
        record = self.tasks.create(task)
        page = Page(
            id=f"pag_{task.id}",
            page_type="task",
            title=task.title,
            slug=slugify(task.title),
            path=str(self.pages_dir / "tasks" / f"{slugify(task.title)}.md"),
            entity_id=task.related_entity_id,
            domain=task.domain,
            template_name="task.md.j2",
            status="active",
            summary=task.description,
            hash=None,
            created_at=now_iso(),
            updated_at=now_iso(),
            indexed_at=None,
        )
        self.pages.upsert(page)
        self.render_task_page(task.id)
        self.reindex_task(task.id)
        self.conn.commit()
        return record

    def render_task_page(self, task_id: str):
        task = self.tasks.get_by_id(task_id)
        if not task:
            return None
        page = self.pages.get_by_id(f"pag_{task_id}")
        if not page:
            return None
        source = None
        if task.get("source_id"):
            source = self.conn.execute("SELECT * FROM sources WHERE id=?", (task.get("source_id"),)).fetchone()
        source_metadata = {}
        if source:
            source_metadata = source["metadata_json"] if "metadata_json" in source.keys() else None
            if source_metadata:
                if isinstance(source_metadata, str):
                    source_metadata = loads(source_metadata, default={}) or {}
                elif isinstance(source_metadata, dict):
                    source_metadata = source_metadata
                else:
                    source_metadata = dict(source_metadata) if hasattr(source_metadata, "keys") else {}
        metadata = task.get("metadata_json") or {}
        if isinstance(metadata, str):
            metadata = loads(metadata, default={}) or {}
        body = [
            "---",
            "page_type: task",
            f"page_id: {page['id']}",
            f"task_id: {task['id']}",
            f"task_type: {task['task_type']}",
            f"status: {task['status']}",
            f"priority: {task['priority']}",
            "---",
            "",
            f"# {task['title']}",
            "",
            "## Description",
            task.get("description") or "",
            "",
            "## Context",
            f"- domain: {task.get('domain') or 'core'}",
            f"- related_entity_id: {task.get('related_entity_id') or ''}",
            f"- due_at: {task.get('due_at') or ''}",
            "",
            "## Result",
            task.get("result_summary") or "",
        ]
        if metadata.get("candidate_type") == "message_task":
            conversation_ref = source_metadata.get("chat_id") or ""
            message_ref = metadata.get("message_id") or source_metadata.get("message_id") or ""
            body.extend([
                "",
                "## Message Candidate",
                f"- message_id: {metadata.get('message_id') or ''}",
                f"- sender: {metadata.get('sender') or ''}",
                f"- timestamp: {metadata.get('timestamp') or ''}",
                f"- score: {metadata.get('score') or ''}",
                f"- reason: {metadata.get('reason') or ''}",
                f"- chat_id: {conversation_ref}",
                f"- original_message_ref: {conversation_ref}/{message_ref}" if conversation_ref or message_ref else "- original_message_ref: ",
            ])
        if metadata.get("raw_payload"):
            body.extend([
                "",
                "## Import Payload",
                f"- candidate_type: {metadata.get('candidate_type') or ''}",
                f"- imported_via: {metadata.get('imported_via') or ''}",
            ])
        if source:
            body.extend(["", "## Source", _source_page_link(source)])
        path = Path(page["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(body), encoding="utf-8")
        updated_page = Page(**{**page, "summary": task.get("description"), "indexed_at": now_iso()})
        self.pages.upsert(updated_page)
        return path

    def reindex_task(self, task_id: str):
        task = self.tasks.get_by_id(task_id)
        page = self.pages.get_by_id(f"pag_{task_id}")
        if not task or not page:
            return None
        body = read_text_file(page["path"])
        self.search.upsert("task", task_id, task["title"], build_summary_preview(body), body, task.get("domain") or "core")
        return True

    def complete_task(self, task_id: str, result_summary: str | None = None):
        task = self.tasks.get_by_id(task_id)
        if not task:
            return None
        now = now_iso()
        self.conn.execute(
            "UPDATE tasks SET status='done', completed_at=?, result_summary=COALESCE(?, result_summary), updated_at=? WHERE id=?",
            (now, result_summary, now, task_id),
        )
        self.conn.commit()
        self.render_task_page(task_id)
        self.reindex_task(task_id)
        return self.tasks.get_by_id(task_id)

    def complete_merge_proposal(self, task_id: str, approve: bool, note: str | None = None, group_index: int | None = None):
        # Compatibility guard for direct calls and older Typer Optional values
        if hasattr(group_index, "value"):
            group_index = group_index.value
        if group_index is None or (isinstance(group_index, float) and not (group_index == group_index)):
            group_index = None
        if hasattr(note, "value"):
            note = note.value
        task = self.tasks.get_by_id(task_id)
        if not task:
            return None
        metadata = task.get("metadata_json") or {}
        if isinstance(metadata, str):
            metadata = loads(metadata, default={}) or {}
        groups = metadata.get("candidate_groups") or []
        report_page_id = metadata.get("dedupe_report_page_id")

        # ── Resolve target group (by index or default to first) ──
        target_group = None
        resolved_group_index = group_index
        if groups:
            if group_index is not None:
                for g in groups:
                    if isinstance(g, dict) and g.get("group_index") == group_index:
                        target_group = g
                        break
                if target_group is None:
                    return None   # group_index specified but not found
            else:
                target_group = groups[0]
                resolved_group_index = target_group.get("group_index") if isinstance(target_group, dict) else 1
        elif group_index is not None:
            return None   # group_index specified but proposal has no groups
        # else: no groups, no index → plain task completion below, skip group-level logic

        # ── Load or init per-group status tracker ──
        group_statuses_raw = metadata.get("group_statuses") or {}
        if isinstance(group_statuses_raw, dict):
            group_statuses: dict[int, str] = {int(k): str(v) for k, v in group_statuses_raw.items()}
        else:
            group_statuses = {}

        # ── No groups case: plain task completion ──
        if not groups:
            task_status = "done"
            result_summary = note or ("approved" if approve else "rejected")
            now = now_iso()
            self.conn.execute(
                "UPDATE tasks SET status=?, result_summary=COALESCE(?, result_summary), metadata_json=?, updated_at=? WHERE id=?",
                (task_status, result_summary, json.dumps(metadata), now, task_id),
            )
            self.conn.commit()
            self.render_task_page(task_id)
            self.reindex_task(task_id)
            return self.tasks.get_by_id(task_id)

        # Skip if this group already has a decision
        current_status = group_statuses.get(resolved_group_index, "pending")
        if current_status != "pending":
            return self.tasks.get_by_id(task_id)

        # ── Build result for this group ──
        group_decision = {
            "group_index": resolved_group_index,
            "decision": "approved" if approve else "rejected",
            "note": note,
        }
        merge_results: list[dict] = []

        if approve:
            target_entity_ids = target_group.get("entity_ids") if isinstance(target_group, dict) else target_group
            target_entity_id = target_entity_ids[0]
            for source_entity_id in target_entity_ids[1:]:
                merge_results.append(self.entities.merge_into(source_entity_id, target_entity_id))
            merged_aliases = ", ".join(item.get("alias") for item in merge_results if item and item.get("alias"))
            relinked_links = sum(int(item.get("relinked_links") or 0) for item in merge_results if item)
            relinked_timeline_events = sum(int(item.get("relinked_timeline_events") or 0) for item in merge_results if item)
            relinked_tasks = sum(int(item.get("relinked_tasks") or 0) for item in merge_results if item)
            relinked_pages = sum(int(item.get("relinked_pages") or 0) for item in merge_results if item)
            group_decision.update({
                "merged_into": target_entity_id,
                "merged_count": len(merge_results),
                "merged_aliases": merged_aliases,
                "relinked_links": relinked_links,
                "relinked_timeline_events": relinked_timeline_events,
                "relinked_tasks": relinked_tasks,
                "relinked_pages": relinked_pages,
            })
        else:
            group_decision["note"] = note or f"rejected_group={resolved_group_index}"

        # ── Persist group status ──
        group_statuses[resolved_group_index] = "approved" if approve else "rejected"
        metadata["group_statuses"] = group_statuses

        # ── Accumulate per-group decisions in metadata ──
        decisions: list[dict] = list(metadata.get("decisions") or [])
        decisions.append(group_decision)
        metadata["decisions"] = decisions

        # ── Build result summary for this action ──
        if approve:
            result_summary_parts = [f"approved_group={resolved_group_index}", f"merged_into={group_decision['merged_into']}", f"merged_count={len(merge_results)}"]
            if group_decision.get("merged_aliases"):
                result_summary_parts.append(f"merged_aliases={group_decision['merged_aliases']}")
            result_summary_parts.append(f"relinked_links={group_decision['relinked_links']}")
            # Reconstruct merge_diff line from merge_results
            for item in merge_results:
                if item:
                    result_summary_parts.append(f"merge_diff=before(source:{item.get('source_entity')})=>after(target:{item.get('target_entity')})")
            pending_count = sum(1 for idx, s in group_statuses.items() if s == "pending")
            if pending_count > 0:
                result_summary_parts.append(f"remaining_pending={pending_count}")
            result_summary = "; ".join(result_summary_parts)
        else:
            pending_count = sum(1 for idx, s in group_statuses.items() if s == "pending")
            result_summary = f"rejected_group={resolved_group_index}"
            if pending_count > 0:
                result_summary += f"; remaining_pending={pending_count}"

        # ── Determine task-level status: done only when no groups remain pending ──
        pending_gi = [idx for idx, s in group_statuses.items() if s == "pending"]
        all_resolved = len(pending_gi) == 0
        task_status = "done" if all_resolved else "pending"

        # ── Update task record ──
        now = now_iso()
        self.conn.execute(
            "UPDATE tasks SET status=?, result_summary=COALESCE(result_summary || ' | ', '') || ?, metadata_json=?, updated_at=? WHERE id=?",
            (task_status, result_summary, json.dumps(metadata), now, task_id),
        )
        self.conn.commit()
        self.render_task_page(task_id)
        self.reindex_task(task_id)

        # ── Write governance ledger page + timeline event ──
        ledger_slug = _merge_governance_slug(task_id, resolved_group_index)
        ledger_page_id = f"pag_{ledger_slug}"
        ledger_path = self.pages_dir / "reports" / f"{ledger_slug}.md"
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_members = []
        if isinstance(target_group, dict):
            ledger_members = target_group.get("entity_labels") or target_group.get("entity_ids") or []
        decision_payload = {
            "task_id": task_id,
            "group_index": resolved_group_index,
            "decision": "approved" if approve else "rejected",
            "task_status": task_status,
            "merged_into": group_decision.get("merged_into") or "",
            "merged_aliases": group_decision.get("merged_aliases") or "",
            "confidence": (target_group.get("confidence") if isinstance(target_group, dict) else None),
            "why_matched": (target_group.get("why_matched") if isinstance(target_group, dict) else []),
            "members": ledger_members,
            "note": note or group_decision.get("note") or "",
            "relinked_links": group_decision.get("relinked_links") or 0,
            "relinked_timeline_events": group_decision.get("relinked_timeline_events") or 0,
            "relinked_tasks": group_decision.get("relinked_tasks") or 0,
            "relinked_pages": group_decision.get("relinked_pages") or 0,
            "updated_at": now,
        }
        ledger_lines = [
            "---",
            "page_type: report",
            f"page_id: {ledger_page_id}",
            f"task_id: {task_id}",
            f"group_index: {resolved_group_index}",
            f"decision: {decision_payload['decision']}",
            "---",
            "",
            f"# Merge Decision Ledger — {task_id} / group {resolved_group_index}",
            "",
            "## Decision",
            f"- task_id: {task_id}",
            f"- group_index: {resolved_group_index}",
            f"- decision: {decision_payload['decision']}",
            f"- task_status: {task_status}",
            f"- merged_into: {decision_payload['merged_into']}",
            f"- merged_aliases: {decision_payload['merged_aliases']}",
            f"- confidence: {decision_payload['confidence']}",
            f"- why_matched: {', '.join(decision_payload['why_matched']) if decision_payload['why_matched'] else '-'}",
            f"- members: {', '.join(decision_payload['members']) if decision_payload['members'] else '-'}",
            f"- note: {decision_payload['note']}",
            f"- relinked_links: {decision_payload['relinked_links']}",
            f"- relinked_timeline_events: {decision_payload['relinked_timeline_events']}",
            f"- relinked_tasks: {decision_payload['relinked_tasks']}",
            f"- relinked_pages: {decision_payload['relinked_pages']}",
            f"- updated_at: {decision_payload['updated_at']}",
        ]
        ledger_path.write_text("\n".join(ledger_lines), encoding="utf-8")
        ledger_page = Page(
            id=ledger_page_id,
            page_type="report",
            title=f"Merge Decision Ledger — {task_id} / group {resolved_group_index}",
            slug=ledger_slug,
            path=str(ledger_path),
            entity_id=decision_payload["merged_into"] or None,
            domain="core",
            template_name="report.md.j2",
            status="active",
            summary=build_summary_preview("\n".join(ledger_lines)),
            hash=None,
            created_at=now,
            updated_at=now,
            indexed_at=now,
        )
        self.pages.upsert(ledger_page)
        self.search.upsert("report", ledger_page_id, ledger_page.title, ledger_page.summary or "", "\n".join(ledger_lines), "core")
        target_ids = []
        if isinstance(target_group, dict):
            target_ids = target_group.get("entity_ids") or []
        governance_entity_id = decision_payload["merged_into"] or (target_ids[0] if target_ids else None)
        if governance_entity_id:
            related_entity_id = None
            if approve and len(target_ids) > 1:
                related_entity_id = target_ids[1]
            event = TimelineEvent(
                id=f"event-{ledger_slug}",
                entity_id=governance_entity_id,
                event_type="merge_decision",
                event_time=now,
                title=f"Merge decision: {decision_payload['decision']} group {resolved_group_index}",
                description=f"task={task_id}; why={', '.join(decision_payload['why_matched']) if decision_payload['why_matched'] else '-'}; note={decision_payload['note']}",
                related_entity_id=related_entity_id,
                task_id=task_id,
                importance=2,
                confidence=float(decision_payload["confidence"] or 0.7),
                metadata_json={
                    "task_id": task_id,
                    "group_index": resolved_group_index,
                    "decision": decision_payload["decision"],
                    "ledger_page_id": ledger_page_id,
                    "merged_into": decision_payload["merged_into"],
                },
            )
            self.timeline.add(event)
            entity_service = EntityService(self.conn, self.pages_dir)
            entity_service.render_entity_page(governance_entity_id)
            entity_service.reindex_entity(governance_entity_id)

        # ── Update report page ──
        if report_page_id:
            report_page = self.conn.execute("SELECT * FROM pages WHERE id=?", (report_page_id,)).fetchone()
            if report_page:
                report_path = Path(report_page["path"])
                if report_path.exists():
                    report_content = read_text_file(report_path)
                    decision_label = "approved" if approve else "rejected"
                    report_content += f"\n\n## Decision\n- group_index: {resolved_group_index}\n- status: {decision_label}\n- candidate_groups: {json.dumps(groups, ensure_ascii=False)}\n- note: {result_summary}\n"
                    if not approve:
                        report_content += f"- rejected_group_note: rejected_group={resolved_group_index}\n"
                    if approve and merge_results:
                        report_content += "- merge_results:\n"
                        total_links = 0
                        total_timeline = 0
                        total_tasks = 0
                        total_pages = 0
                        for item in merge_results:
                            if not item:
                                continue
                            report_content += f"  - {item.get('source_entity')} -> {item.get('target_entity')} alias={item.get('alias')}\n"
                            total_links += int(item.get('relinked_links') or 0)
                            total_timeline += int(item.get('relinked_timeline_events') or 0)
                            total_tasks += int(item.get('relinked_tasks') or 0)
                            total_pages += int(item.get('relinked_pages') or 0)
                        report_content += f"- merge_diff_summary: links={total_links}, timeline_events={total_timeline}, tasks={total_tasks}, pages={total_pages}\n"
                    pending_gi = [idx for idx, s in group_statuses.items() if s == "pending"]
                    if pending_gi:
                        report_content += f"- remaining_pending_groups: {pending_gi}\n"
                    if all_resolved:
                        report_content += f"- proposal_status: fully_resolved\n"
                    report_path.write_text(report_content, encoding="utf-8")
                    self.pages.upsert(Page(**{**dict(report_page), "summary": build_summary_preview(report_content), "indexed_at": now_iso()}))
                    self.search.upsert("report", report_page_id, report_page["title"], build_summary_preview(report_content), report_content, report_page["domain"] or "core")
                    self.conn.commit()

        return self.tasks.get_by_id(task_id)
