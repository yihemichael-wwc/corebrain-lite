from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib import error as urlerror, parse, request
import json
import os
import time

from corebrain.runtime import open_brain_runtime
from corebrain.utils.time import now_iso


@dataclass
class DreamNotifyReport:
    job_id: str
    notifications: list[str]
    report_path: str
    pushed: bool = False
    push_destination: str | None = None


class DreamNotifyService:
    def __init__(self, conn, workspace: Path):
        self.conn = conn
        self.workspace = workspace

    def _insert_job(self, payload: dict[str, Any], result: dict[str, Any], *, status: str = "done", retry_count: int = 0, error_message: str | None = None) -> str:
        job_id = f"job-{now_iso().replace(':', '').replace('-', '').replace('.', '')}"
        self.conn.execute(
            """
            INSERT INTO jobs (id, job_type, status, payload_json, result_json, priority, retry_count, error_message, created_at)
            VALUES (?, 'dream_cycle_notify', ?, ?, ?, 3, ?, ?, ?)
            """,
            (job_id, status, json.dumps(payload), json.dumps(result), retry_count, error_message, now_iso()),
        )
        self.conn.commit()
        return job_id

    @staticmethod
    def _split_reminders(reminders: list[str]):
        urgent = [item.removeprefix("[urgent] ") for item in reminders if item.startswith("[urgent] ")]
        followup = [item.removeprefix("[followup] ") for item in reminders if item.startswith("[followup] ")]
        compression = [item.removeprefix("[compression] ") for item in reminders if item.startswith("[compression] ")]
        fallback = [item for item in reminders if not item.startswith("[urgent] ") and not item.startswith("[followup] ") and not item.startswith("[compression] ")]
        return urgent, followup, compression, fallback

    def _build_notification_body(self, urgent: list[str], followup: list[str], compression: list[str], fallback_notifications: list[str]) -> str:
        lines = [
            "Dream Cycle",
            f"Urgent: {len(urgent)} | Follow-up: {len(followup)} | Compression: {len(compression)}",
            "",
        ]
        if urgent:
            lines.append("Urgent")
            lines.extend([f"- {item}" for item in urgent[:3]])
            if len(urgent) > 3:
                lines.append(f"- ...and {len(urgent) - 3} more")
            lines.append("")
        if followup:
            lines.append("Follow-up")
            lines.extend([f"- {item}" for item in followup[:3]])
            if len(followup) > 3:
                lines.append(f"- ...and {len(followup) - 3} more")
            lines.append("")
        if compression:
            lines.append("Compression")
            lines.extend([f"- {item}" for item in compression[:2]])
            if len(compression) > 2:
                lines.append(f"- ...and {len(compression) - 2} more")
            lines.append("")
        if not (urgent or followup or compression):
            if fallback_notifications:
                lines.extend([f"- {item}" for item in fallback_notifications[:5]])
                if len(fallback_notifications) > 5:
                    lines.append(f"- ...and {len(fallback_notifications) - 5} more")
            else:
                lines.append("No notifications needed.")
        return "\n".join(lines).strip() + "\n"

    def _push_telegram(self, body: str, bot_token: str, chat_id: str) -> tuple[str, int]:
        payload = parse.urlencode({"chat_id": chat_id, "text": body}).encode("utf-8")
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        req = request.Request(url, data=payload, method="POST")
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            try:
                with request.urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                if not data.get("ok"):
                    raise RuntimeError(f"telegram push failed: {data}")
                return f"telegram:{chat_id}", attempt
            except urlerror.HTTPError as exc:
                if 500 <= getattr(exc, "code", 0) < 600 and attempt < max_attempts:
                    time.sleep(min(2 ** (attempt - 1), 4))
                    continue
                raise
            except (urlerror.URLError, TimeoutError, OSError) as exc:
                if attempt < max_attempts:
                    time.sleep(min(2 ** (attempt - 1), 4))
                    continue
                raise RuntimeError(f"telegram push failed after {max_attempts} attempts: {exc}") from exc
        raise RuntimeError(f"telegram push failed after {max_attempts} attempts")

    def notify(self, reminders: list[str], push: bool = False) -> DreamNotifyReport:
        notifications = list(reminders)
        report_dir = self.workspace / "brain" / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / f"dream-notify-{now_iso().replace(':', '').replace('-', '').replace('.', '')}.md"
        lines = [
            "# Dream Notifications",
            "",
            f"- generated_at: {now_iso()}",
            f"- notifications: {len(notifications)}",
            "",
            "## Notifications",
        ]
        if notifications:
            lines.extend([f"- {item}" for item in notifications])
        else:
            lines.append("- No notifications needed.")
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        pushed = False
        push_destination = None
        retry_count = 0
        error_message = None
        job_status = "done"
        result_payload: dict[str, Any] = {
            "report_path": str(report_path),
            "notifications": notifications,
            "pushed": pushed,
            "push_destination": push_destination,
            "retry_count": retry_count,
        }

        try:
            if push:
                bot_token = os.getenv("COREBRAIN_TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
                chat_id = os.getenv("COREBRAIN_TELEGRAM_CHAT_ID") or os.getenv("TELEGRAM_CHAT_ID")
                if bot_token and chat_id:
                    urgent, followup, compression, fallback = self._split_reminders(notifications)
                    body = self._build_notification_body(urgent=urgent, followup=followup, compression=compression, fallback_notifications=fallback)
                    push_destination, attempt_count = self._push_telegram(body, bot_token=bot_token, chat_id=chat_id)
                    pushed = True
                    retry_count = max(0, attempt_count - 1)
                    result_payload["pushed"] = True
                    result_payload["push_destination"] = push_destination
                    result_payload["retry_count"] = retry_count
        except Exception as exc:
            job_status = "failed"
            error_message = str(exc)
            result_payload["pushed"] = False
            result_payload["push_error"] = error_message
            result_payload["retry_count"] = retry_count
            job_id = self._insert_job(
                {"workspace": str(self.workspace), "push": push, "push_destination": push_destination},
                result_payload,
                status=job_status,
                retry_count=retry_count,
                error_message=error_message,
            )
            raise

        job_id = self._insert_job(
            {"workspace": str(self.workspace), "push": push, "push_destination": push_destination},
            result_payload,
            status=job_status,
            retry_count=retry_count,
            error_message=error_message,
        )
        return DreamNotifyReport(
            job_id=job_id,
            notifications=notifications,
            report_path=str(report_path),
            pushed=pushed,
            push_destination=push_destination,
        )


def run_dream_notify(reminders: list[str], push: bool = False):
    with open_brain_runtime() as (cfg, conn):
        return DreamNotifyService(conn, cfg.workspace).notify(reminders, push=push)
