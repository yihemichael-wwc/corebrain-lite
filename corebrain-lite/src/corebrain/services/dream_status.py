from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json

from corebrain.runtime import open_brain_runtime


@dataclass
class DreamJobStatus:
    job_type: str
    status: str
    created_at: str | None
    finished_at: str | None
    report_path: str | None
    pushed: bool | None
    push_destination: str | None
    proposal_task_id: str | None
    duplicate_groups: int


@dataclass
class DreamStatusReport:
    jobs: list[DreamJobStatus]
    pending_merge_proposals: int

    def summary_line(self) -> str:
        total = len(self.jobs)
        ok = sum(1 for job in self.jobs if job.status == "done")
        failed = sum(1 for job in self.jobs if job.status not in {"done", "pending"})
        pushed = sum(1 for job in self.jobs if job.push_destination)
        parts = [f"total={total}", f"done={ok}", f"failed={failed}", f"pushed={pushed}"]
        if self.pending_merge_proposals > 0:
            parts.append(f"merge_proposals={self.pending_merge_proposals}")
        return "Dream status: " + " ".join(parts)


class DreamStatusService:
    def __init__(self, conn):
        self.conn = conn

    def _latest_job(self, job_type: str) -> DreamJobStatus | None:
        row = self.conn.execute(
            """
            SELECT job_type, status, created_at, finished_at, result_json
            FROM jobs
            WHERE job_type=?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (job_type,),
        ).fetchone()
        if not row:
            return None
        result = {}
        try:
            result = json.loads(row[4] or "{}")
        except Exception:
            result = {}
        return DreamJobStatus(
            job_type=row[0],
            status=row[1],
            created_at=row[2],
            finished_at=row[3],
            report_path=result.get("report_path"),
            pushed=result.get("pushed"),
            push_destination=result.get("push_destination"),
            proposal_task_id=result.get("proposal_task_id"),
            duplicate_groups=len(result.get("duplicate_groups", [])),
        )

    def status(self) -> DreamStatusReport:
        job_types = [
            "dream_cycle_scan",
            "dream_cycle_dedupe",
            "dream_cycle_repair",
            "dream_cycle_remind",
            "dream_cycle_notify",
        ]
        jobs = [job for job_type in job_types if (job := self._latest_job(job_type))]
        pending_proposals = 0
        if jobs:
            latest_dedupe = next((j for j in jobs if j.job_type == "dream_cycle_dedupe"), None)
            if latest_dedupe and latest_dedupe.proposal_task_id:
                rows = self.conn.execute(
                    "SELECT COUNT(*) FROM tasks WHERE id=? AND status='pending'",
                    (latest_dedupe.proposal_task_id,),
                ).fetchone()
                if rows and rows[0] > 0:
                    pending_proposals = rows[0]
        return DreamStatusReport(jobs=jobs, pending_merge_proposals=pending_proposals)


def run_dream_status() -> DreamStatusReport:
    with open_brain_runtime() as (_cfg, conn):
        return DreamStatusService(conn).status()
