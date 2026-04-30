from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import json
import re

from corebrain.repositories import EntityRepository, TaskRepository, SourceRepository
from corebrain.runtime import open_brain_runtime
from corebrain.utils.time import now_iso


@dataclass
class DreamCycleReport:
    job_id: str
    scanned_entities: int
    scanned_tasks: int
    scanned_sources: int
    notes: list[str]
    report_path: str


class DreamCycleService:
    def __init__(self, conn, workspace: Path):
        self.conn = conn
        self.workspace = workspace
        self.entities = EntityRepository(conn)
        self.tasks = TaskRepository(conn)
        self.sources = SourceRepository(conn)

    def _insert_job(self, job_type: str, payload: dict[str, Any], result: dict[str, Any] | None = None) -> str:
        job_id = f"job-{now_iso().replace(':', '').replace('-', '').replace('.', '')}"
        self.conn.execute(
            """
            INSERT INTO jobs (id, job_type, status, payload_json, result_json, priority, created_at)
            VALUES (?, ?, 'done', ?, ?, 3, ?)
            """,
            (job_id, job_type, json.dumps(payload), json.dumps(result or {}), now_iso()),
        )
        self.conn.commit()
        return job_id

    @staticmethod
    def _normalize_name(name: str) -> str:
        return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

    def _find_duplicate_entities(self, entities: list[dict[str, Any]]) -> list[list[str]]:
        buckets: dict[str, list[str]] = {}
        for entity in entities:
            key = self._normalize_name(entity.get("canonical_name") or "")
            if not key:
                continue
            buckets.setdefault(key, []).append(entity.get("id"))
        return [ids for ids in buckets.values() if len(ids) > 1]

    def _find_missing_summaries(self, entities: list[dict[str, Any]]) -> list[str]:
        missing = []
        for entity in entities:
            if not (entity.get("summary") or entity.get("description")):
                missing.append(entity.get("id"))
        return missing

    def _pending_reminders(self, tasks: list[dict[str, Any]]) -> list[str]:
        reminders = []
        for task in tasks:
            if task.get("status") == "pending":
                reminders.append(task.get("id"))
        return reminders

    def scan(self) -> DreamCycleReport:
        entities = self.entities.list()
        tasks = self.tasks.list()
        sources = self.sources.list()

        duplicate_entities = self._find_duplicate_entities(entities)
        missing_summaries = self._find_missing_summaries(entities)
        pending_tasks = self._pending_reminders(tasks)
        entity_ids = {e.get("id") for e in entities if e.get("id")}
        stale_task_refs = [
            task.get("id")
            for task in tasks
            if (task.get("owner_entity_id") and task.get("owner_entity_id") not in entity_ids)
            or (task.get("related_entity_id") and task.get("related_entity_id") not in entity_ids)
        ]

        notes: list[str] = []
        if len(entities) == 0:
            notes.append("No entities found; consider seeding the memory graph.")
        if pending_tasks:
            notes.append(f"Pending tasks exist ({len(pending_tasks)}); the system should surface follow-ups.")
        if len(sources) == 0:
            notes.append("No sources found; source-first ingestion is still empty.")
        if duplicate_entities:
            notes.append(f"Potential duplicate entity groups: {len(duplicate_entities)}")
        if missing_summaries:
            notes.append(f"Entities missing summary/description: {len(missing_summaries)}")
        if stale_task_refs:
            notes.append(f"Tasks with stale entity references: {len(stale_task_refs)}")

        report_dir = self.workspace / "brain" / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / f"dream-cycle-{now_iso().replace(':', '').replace('-', '').replace('.', '')}.md"
        content = [
            "# Dream Cycle Report",
            "",
            f"- scanned_entities: {len(entities)}",
            f"- scanned_tasks: {len(tasks)}",
            f"- scanned_sources: {len(sources)}",
            f"- duplicate_entity_groups: {len(duplicate_entities)}",
            f"- missing_summaries: {len(missing_summaries)}",
            f"- pending_tasks: {len(pending_tasks)}",
            f"- generated_at: {now_iso()}",
            "",
            "## Notes",
        ]
        if notes:
            content.extend([f"- {note}" for note in notes])
        else:
            content.append("- No obvious consolidation work found.")
        if duplicate_entities:
            content.extend(["", "## Duplicate entity groups"])
            for group in duplicate_entities:
                content.append(f"- {', '.join(group)}")
        if missing_summaries:
            content.extend(["", "## Missing summaries"])
            for entity_id in missing_summaries:
                content.append(f"- {entity_id}")
        if pending_tasks:
            content.extend(["", "## Pending tasks"])
            for task_id in pending_tasks:
                content.append(f"- {task_id}")
        report_path.write_text("\n".join(content) + "\n", encoding="utf-8")

        result_payload = {
            "report_path": str(report_path),
            "notes": notes,
            "duplicate_entities": duplicate_entities,
            "missing_summaries": missing_summaries,
            "pending_tasks": pending_tasks,
            "stale_task_refs": stale_task_refs,
        }
        job_id = self._insert_job("dream_cycle_scan", {"workspace": str(self.workspace)}, result_payload)
        return DreamCycleReport(
            job_id=job_id,
            scanned_entities=len(entities),
            scanned_tasks=len(tasks),
            scanned_sources=len(sources),
            notes=notes,
            report_path=str(report_path),
        )


def run_dream_cycle():
    with open_brain_runtime() as (cfg, conn):
        service = DreamCycleService(conn, cfg.workspace)
        return service.scan()
