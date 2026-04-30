#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
MIGRATIONS = ROOT / "migrations"


def run_cli(*args: str, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-m", "corebrain.cli", *args]
    result = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True)
    if result.returncode != 0:
        raise SystemExit(
            "\n".join(
                [
                    f"[FAIL] {' '.join(command)}",
                    f"exit_code={result.returncode}",
                    "--- stdout ---",
                    result.stdout,
                    "--- stderr ---",
                    result.stderr,
                ]
            )
        )
    return result


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"[FAIL] {message}")


def write_config(base: Path, workspace: Path) -> None:
    config_dir = base / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    # load_config resolves these relative paths from base (=tmp_path).
    config_dir.joinpath("default.yaml").write_text(
        "\n".join(
            [
                f"workspace: {workspace.name}",
                f"sqlite_path: {workspace.name}/data/corebrain.db",
                f"pages_dir: {workspace.name}/brain/pages",
                f"artifacts_dir: {workspace.name}/data/artifacts",
                f"logs_dir: {workspace.name}/logs",
                f"jobs_dir: {workspace.name}/jobs",
                "search:",
                "  enable_fts: true",
                "  enable_embeddings: false",
                "  max_results: 20",
                "task_import:",
                "  min_score: 2",
                "message_task_import:",
                "  min_score: 2",
                "entity_import:",
                "  min_confidence: 0.6",
                "import_links:",
                "  mentions_weight: 0.6",
                "  mentions_confidence: 0.72",
                "",
            ]
        ),
        encoding="utf-8",
    )


SAMPLE_MARKDOWN = """---
title: Dry Run Note
related_entities:
  - ACME Seafood
---

# Dry Run Note

TODO: call importer and confirm delivery.
"""


SAMPLE_JSON = {
    "messages": [
        {
            "id": "msg-1",
            "role": "user",
            "text": "Please follow up with ACME Seafood next week.",
        }
    ],
    "source": {
        "id": "json-import-1",
        "title": "Conversation Import",
        "type": "conversation",
    },
}


def main() -> int:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")

    with tempfile.TemporaryDirectory(prefix="corebrain-smoke-") as tmp:
        tmp_path = Path(tmp)
        workspace = tmp_path / "workspace"
        imports_md = tmp_path / "imports-md"
        imports_json = tmp_path / "imports-json"
        imports_md.mkdir(parents=True, exist_ok=True)
        imports_json.mkdir(parents=True, exist_ok=True)
        imports_md.joinpath("dry.md").write_text(SAMPLE_MARKDOWN, encoding="utf-8")
        imports_json.joinpath("conversation.json").write_text(json.dumps(SAMPLE_JSON, ensure_ascii=False, indent=2), encoding="utf-8")
        write_config(tmp_path, workspace)

        print(f"[smoke] repo={ROOT}")
        print(f"[smoke] temp={tmp_path}")
        print(f"[smoke] migrations={MIGRATIONS}")

        init = run_cli("init", cwd=tmp_path, env=env)
        expect("Initialized workspace" in init.stdout, "init should report initialized workspace")

        status = run_cli("status", cwd=tmp_path, env=env)
        expect("workspace:" in status.stdout, "status should print workspace")
        expect("sqlite:" in status.stdout, "status should print sqlite path")
        expect("pages_dir:" in status.stdout, "status should print pages_dir")

        doctor = run_cli("doctor", cwd=tmp_path, env=env)
        expect("counts:" in doctor.stdout, "doctor should print counts")

        run_cli(
            "source",
            "add",
            "--id",
            "source-001",
            "--type",
            "web",
            "--title",
            "ACME Source",
            "--url",
            "https://example.com/acme",
            "--platform",
            "web",
            "--author",
            "Smoke Test",
            cwd=tmp_path,
            env=env,
        )

        run_cli(
            "entity",
            "upsert",
            "--id",
            "ent-001",
            "--name",
            "ACME Seafood",
            "--type",
            "company",
            "--domain",
            "core",
            "--summary",
            "Seafood importer",
            cwd=tmp_path,
            env=env,
        )

        run_cli(
            "entity",
            "upsert",
            "--id",
            "ent-002",
            "--name",
            "ACME Seafoods",
            "--type",
            "company",
            "--domain",
            "core",
            "--summary",
            "Possible duplicate importer",
            cwd=tmp_path,
            env=env,
        )

        run_cli(
            "task",
            "create",
            "--id",
            "task-001",
            "--title",
            "Follow up with ACME",
            "--type",
            "followup",
            "--priority",
            "1",
            "--description",
            "Send intro message",
            "--entity",
            "ent-001",
            cwd=tmp_path,
            env=env,
        )

        page_render = run_cli("page", "render", "--entity", "ent-001", cwd=tmp_path, env=env)
        page_path = Path(page_render.stdout.strip())
        expect(page_path.exists(), "page render should create a markdown page")

        page_get = run_cli("page", "get", "--entity", "ent-001", "--json", cwd=tmp_path, env=env)
        page_payload = json.loads(page_get.stdout)
        expect(page_payload["entity_id"] == "ent-001", "page get should return rendered entity page")
        expect("ACME Seafood" in page_payload["content"], "page content should mention entity name")

        search = run_cli("search", "ACME", "--json", cwd=tmp_path, env=env)
        search_payload = json.loads(search.stdout)
        expect(search_payload["results"], "search should return at least one result")
        expect(any(item["target_id"] == "ent-001" for item in search_payload["results"]), "search should include the created entity")

        md_dry_run = run_cli("import", "markdown", "--path", str(imports_md), "--dry-run", "--json", cwd=tmp_path, env=env)
        md_payload = json.loads(md_dry_run.stdout)
        expect(md_payload["dry_run"] is True, "markdown import dry-run should report dry_run=true")
        expect(md_payload["planned_sources"] == 1, "markdown import dry-run should plan one source")

        json_dry_run = run_cli("import", "json", "--path", str(imports_json), "--dry-run", "--json", cwd=tmp_path, env=env)
        json_payload = json.loads(json_dry_run.stdout)
        expect(json_payload["dry_run"] is True, "json import dry-run should report dry_run=true")
        expect(json_payload["planned_sources"] >= 1, "json import dry-run should plan sources")

        dream_run = run_cli("dream", "run", cwd=tmp_path, env=env)
        expect("scan_job_id:" in dream_run.stdout, "dream run should emit scan_job_id")

        dream_status = run_cli("dream", "status", cwd=tmp_path, env=env)
        expect("Dream status:" in dream_status.stdout, "dream status should print summary")

        merge_proposals = run_cli("merge", "proposals", "--json", cwd=tmp_path, env=env)
        merge_proposals_payload = json.loads(merge_proposals.stdout)
        expect(merge_proposals_payload["pending_merge_proposals"] >= 1, "merge proposals should expose at least one pending proposal")
        proposal_task_id = merge_proposals_payload["proposals"][0]["task_id"]

        merge_diff = run_cli("merge", "diff", "--task", proposal_task_id, "--json", cwd=tmp_path, env=env)
        merge_diff_payload = json.loads(merge_diff.stdout)
        expect(merge_diff_payload["task_id"] == proposal_task_id, "merge diff should resolve the selected proposal task")
        expect(merge_diff_payload["merge_diff_preview"]["merge_count"] >= 1, "merge diff should preview at least one merge operation")

        jobs_list = run_cli("jobs", "list", "--json", cwd=tmp_path, env=env)
        jobs_payload = json.loads(jobs_list.stdout)
        expect(jobs_payload["count"] >= 1, "jobs list should include at least one job")

        jobs_status = run_cli("jobs", "status", cwd=tmp_path, env=env)
        expect("Dream status:" in jobs_status.stdout, "jobs status should print dream summary")

        backup = run_cli("backup", "create", "--json", cwd=tmp_path, env=env)
        backup_payload = json.loads(backup.stdout)
        backup_dir = Path(backup_payload["backup_dir"])
        expect(backup_dir.exists(), "backup create should create a backup directory")
        expect((backup_dir / "manifest.json").exists(), "backup create should write manifest.json")
        expect(Path(backup_payload["database_copy"]).exists(), "backup create should copy sqlite database")

        web_help = run_cli("web", "serve", "--help", cwd=tmp_path, env=env)
        expect("--host" in web_help.stdout and "--port" in web_help.stdout, "web serve --help should show host/port options")

        print("[PASS] CoreBrain CLI smoke test completed")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
