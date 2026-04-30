from __future__ import annotations

from dataclasses import dataclass

from corebrain.services.dream_cycle import run_dream_cycle
from corebrain.services.dream_dedupe import run_dream_dedupe
from corebrain.services.dream_repair import run_dream_repair
from corebrain.services.dream_remind import run_dream_remind


@dataclass
class DreamRunReport:
    scan_job_id: str
    dedupe_job_id: str
    repair_job_id: str
    remind_job_id: str
    proposal_task_id: str | None = None


def run_dream_once() -> DreamRunReport:
    scan_report = run_dream_cycle()
    dedupe_report = run_dream_dedupe()
    repair_report = run_dream_repair()
    remind_report = run_dream_remind()
    return DreamRunReport(
        scan_job_id=scan_report.job_id,
        dedupe_job_id=dedupe_report.job_id,
        repair_job_id=repair_report.job_id,
        remind_job_id=remind_report.job_id,
        proposal_task_id=dedupe_report.proposal_task_id,
    )
