from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import json

from corebrain.repositories import EntityRepository, TaskRepository
from corebrain.runtime import open_brain_runtime
from corebrain.utils.time import now_iso


@dataclass
class DreamRemindReport:
    job_id: str
    reminders: list[str]
    report_path: str
    urgent: list[str]
    followup: list[str]
    compression: list[str]


class DreamRemindService:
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
            VALUES (?, 'dream_cycle_remind', 'done', ?, ?, 3, ?)
            """,
            (job_id, json.dumps(payload), json.dumps(result), now_iso()),
        )
        self.conn.commit()
        return job_id

    def remind(self) -> DreamRemindReport:
        entities = self.entities.list()
        tasks = self.tasks.list()

        urgent: list[str] = []
        followup: list[str] = []
        compression: list[str] = []

        pending_tasks = [t for t in tasks if t.get("status") == "pending"]
        if pending_tasks:
            followup.append(f"Pending tasks: {len(pending_tasks)}")
            for task in pending_tasks:
                followup.append(f"task {task.get('id')}: {task.get('title')}")
                if (task.get("priority") or 0) >= 4:
                    urgent.append(f"task {task.get('id')}: {task.get('title')}")

        if len(entities) >= 20:
            compression.append(f"Context compression suggested: {len(entities)} entities are in memory.")

        reminders: list[str] = []
        reminders.extend([f"[urgent] {item}" for item in urgent])
        reminders.extend([f"[followup] {item}" for item in followup])
        reminders.extend([f"[compression] {item}" for item in compression])

        report_dir = self.workspace / "brain" / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / f"dream-remind-{now_iso().replace(':', '').replace('-', '').replace('.', '')}.md"
        lines = [
            "# Dream Reminder",
            "",
            f"- scanned_entities: {len(entities)}",
            f"- scanned_tasks: {len(tasks)}",
            f"- pending_tasks: {len(pending_tasks)}",
            f"- generated_at: {now_iso()}",
            "",
            "## Urgent",
        ]
        if urgent:
            lines.extend([f"- {item}" for item in urgent])
        else:
            lines.append("- No urgent reminders.")
        lines.extend(["", "## Follow-up"])
        if followup:
            lines.extend([f"- {item}" for item in followup])
        else:
            lines.append("- No follow-up reminders.")
        lines.extend(["", "## Compression"])
        if compression:
            lines.extend([f"- {item}" for item in compression])
        else:
            lines.append("- No compression reminder.")
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        job_id = self._insert_job(
            {"workspace": str(self.workspace)},
            {
                "report_path": str(report_path),
                "reminders": reminders,
                "urgent": urgent,
                "followup": followup,
                "compression": compression,
            },
        )
        return DreamRemindReport(
            job_id=job_id,
            reminders=reminders,
            report_path=str(report_path),
            urgent=urgent,
            followup=followup,
            compression=compression,
        )


def run_dream_remind():
    with open_brain_runtime() as (cfg, conn):
        return DreamRemindService(conn, cfg.workspace).remind()
