from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import json

from corebrain.repositories import EntityRepository, TaskRepository
from corebrain.runtime import open_brain_runtime
from corebrain.utils.time import now_iso


@dataclass
class DreamRepairReport:
    job_id: str
    repaired_entities: int
    repaired_tasks: int
    report_path: str
    repairs: list[str]
    stale_task_refs: list[str]


class DreamRepairService:
    def __init__(self, conn, workspace: Path):
        self.conn = conn
        self.workspace = workspace
        self.entities = EntityRepository(conn)
        self.tasks = TaskRepository(conn)

    def _insert_job(self, payload: dict[str, Any], result: dict[str, Any]) -> str:
        job_id = f"job-{now_iso().replace(':', '').replace('-', '').replace('.', '')}"
        self.conn.execute(
            """
            INSERT INTO jobs (id, job_type, status, payload_json, result_json, priority, created_at)
            VALUES (?, 'dream_cycle_repair', 'done', ?, ?, 3, ?)
            """,
            (job_id, json.dumps(payload), json.dumps(result), now_iso()),
        )
        self.conn.commit()
        return job_id

    def repair(self) -> DreamRepairReport:
        entities = self.entities.list()
        entity_ids = {entity.get("id") for entity in entities if entity.get("id")}
        repairs: list[str] = []
        stale_task_refs: list[str] = []
        repaired_entities = 0
        repaired_tasks = 0

        for entity in entities:
            entity_id = entity.get("id")
            summary = entity.get("summary") or entity.get("description")
            if summary:
                continue
            fallback = entity.get("canonical_name") or entity_id
            self.conn.execute(
                "UPDATE entities SET summary=?, updated_at=? WHERE id=?",
                (f"Auto-generated placeholder summary for {fallback}", now_iso(), entity_id),
            )
            repairs.append(f"filled summary for {entity_id}")
            repaired_entities += 1

        tasks = self.tasks.list()
        for task in tasks:
            task_id = task.get("id")
            updates = []
            values = []
            owner_entity_id = task.get("owner_entity_id")
            related_entity_id = task.get("related_entity_id")
            if owner_entity_id and owner_entity_id not in entity_ids:
                updates.append("owner_entity_id=NULL")
                stale_task_refs.append(f"{task_id}: owner_entity_id -> {owner_entity_id}")
            if related_entity_id and related_entity_id not in entity_ids:
                updates.append("related_entity_id=NULL")
                stale_task_refs.append(f"{task_id}: related_entity_id -> {related_entity_id}")
            if updates and task_id:
                updates.append("updated_at=?")
                values.append(now_iso())
                self.conn.execute(f"UPDATE tasks SET {', '.join(updates)} WHERE id=?", (*values, task_id))
                repairs.append(f"cleared stale task refs for {task_id}")
                repaired_tasks += 1

        self.conn.commit()

        report_dir = self.workspace / "brain" / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / f"dream-repair-{now_iso().replace(':', '').replace('-', '').replace('.', '')}.md"
        lines = [
            "# Dream Repair Report",
            "",
            f"- repaired_entities: {repaired_entities}",
            f"- repaired_tasks: {repaired_tasks}",
            f"- stale_task_refs: {len(stale_task_refs)}",
            f"- generated_at: {now_iso()}",
            "",
            "## Repairs",
        ]
        if repairs:
            lines.extend([f"- {item}" for item in repairs])
        else:
            lines.append("- No repairs needed.")
        if stale_task_refs:
            lines.extend(["", "## Stale Task References"])
            lines.extend([f"- {item}" for item in stale_task_refs])
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        job_id = self._insert_job(
            {"workspace": str(self.workspace)},
            {"report_path": str(report_path), "repairs": repairs, "stale_task_refs": stale_task_refs},
        )
        return DreamRepairReport(job_id=job_id, repaired_entities=repaired_entities, repaired_tasks=repaired_tasks, report_path=str(report_path), repairs=repairs, stale_task_refs=stale_task_refs)


def run_dream_repair():
    with open_brain_runtime() as (cfg, conn):
        return DreamRepairService(conn, cfg.workspace).repair()
