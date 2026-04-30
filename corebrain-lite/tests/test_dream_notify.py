from __future__ import annotations

from pathlib import Path
from urllib import error as urlerror
import io
import json

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.services.maintenance import init_db
from corebrain.services.dream_notify import run_dream_notify, DreamNotifyService
from corebrain.utils.files import ensure_workspace

MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n",
        encoding="utf-8",
    )


def test_dream_notify_persists_notifications(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    report = run_dream_notify(["[urgent] task tsk_1: Follow up", "[followup] Pending tasks: 1"])
    text = Path(report.report_path).read_text(encoding="utf-8")

    assert report.notifications == ["[urgent] task tsk_1: Follow up", "[followup] Pending tasks: 1"]
    assert "notifications: 2" in text
    assert report.pushed is False
    assert report.push_destination is None

    conn = connect(cfg.sqlite_path)
    try:
        job_row = conn.execute("SELECT job_type, status FROM jobs WHERE id=?", (report.job_id,)).fetchone()
        assert job_row[0] == "dream_cycle_notify"
        assert job_row[1] == "done"
    finally:
        conn.close()


def test_dream_notify_retries_transient_push_failures(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    attempts = {"count": 0}

    class _Response:
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc, tb):
            return False
        def read(self):
            return json.dumps({"ok": True, "result": {"message_id": 1}}).encode("utf-8")

    def fake_urlopen(req, timeout=20):
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise urlerror.URLError("temporary network issue")
        return _Response()

    sleeps = []
    monkeypatch.setenv("COREBRAIN_TELEGRAM_BOT_TOKEN", "token-123")
    monkeypatch.setenv("COREBRAIN_TELEGRAM_CHAT_ID", "123456")
    monkeypatch.setattr("corebrain.services.dream_notify.request.urlopen", fake_urlopen)
    monkeypatch.setattr("corebrain.services.dream_notify.time.sleep", lambda seconds: sleeps.append(seconds))

    report = run_dream_notify(["[urgent] task tsk_1: Follow up"], push=True)

    assert report.pushed is True
    assert report.push_destination == "telegram:123456"
    assert attempts["count"] == 3
    assert sleeps == [1, 2]


def test_dream_notify_can_push_when_env_is_present(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    pushed = {}

    def fake_urlopen(req, timeout=20):
        from urllib.parse import parse_qs

        pushed["url"] = req.full_url
        pushed["body"] = parse_qs(req.data.decode("utf-8"))["text"][0]
        return io.BytesIO(json.dumps({"ok": True, "result": {"message_id": 1}}).encode("utf-8"))

    monkeypatch.setenv("COREBRAIN_TELEGRAM_BOT_TOKEN", "token-123")
    monkeypatch.setenv("COREBRAIN_TELEGRAM_CHAT_ID", "123456")
    monkeypatch.setattr("corebrain.services.dream_notify.request.urlopen", fake_urlopen)

    report = run_dream_notify(["[urgent] task tsk_1: Follow up", "[followup] Pending tasks: 1", "[compression] Context compression suggested: 20 entities are in memory."], push=True)

    assert report.pushed is True
    assert report.push_destination == "telegram:123456"
    assert "sendMessage" in pushed["url"]
    assert "Dream Cycle" in pushed["body"]
    assert "Urgent: 1 | Follow-up: 1 | Compression: 1" in pushed["body"]
    assert "Urgent" in pushed["body"]
    assert "Follow-up" in pushed["body"]
    assert "Compression" in pushed["body"]
