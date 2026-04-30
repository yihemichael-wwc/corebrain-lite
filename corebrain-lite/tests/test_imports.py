from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Source
from corebrain.services.imports import import_markdown_directory
from corebrain.services.ingest import add_source
from corebrain.services.indexing import search
from corebrain.services.maintenance import init_db
from corebrain.utils.files import ensure_workspace

MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\ntask_import:\n  min_score: 2\nimport_links:\n  mentions_weight: 0.6\n  mentions_confidence: 0.72\n",
        encoding="utf-8",
    )


def test_source_add_is_upsertable(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    add_source(Source(id="src_1", source_type="document", title="First Title", external_ref="a.md"))
    add_source(Source(id="src_1", source_type="document", title="Updated Title", external_ref="a.md"))

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT title, external_ref FROM sources WHERE id='src_1'").fetchone()
        assert row[0] == "Updated Title"
        assert row[1] == "a.md"
    finally:
        conn.close()


def test_import_markdown_directory_scans_and_imports(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "one.md").write_text("# One\n\nHello world.", encoding="utf-8")
    (docs / "two.md").write_text("# Two\n\nAnother doc.", encoding="utf-8")

    report = import_markdown_directory(docs)
    assert report.scanned_files == 2
    assert report.imported_sources == 2
    assert report.deduped_sources == 0
    assert Path(cfg.sqlite_path).exists()

    conn = connect(cfg.sqlite_path)
    try:
        count = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        assert count == 2
    finally:
        conn.close()


def test_import_markdown_directory_dedupes_by_hash(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "docs"
    docs.mkdir()
    payload = "# Same Title\n\nShared content."
    (docs / "one.md").write_text(payload, encoding="utf-8")
    (docs / "nested").mkdir()
    (docs / "nested" / "two.md").write_text(payload, encoding="utf-8")

    report = import_markdown_directory(docs)
    assert report.scanned_files == 2
    assert report.imported_sources == 1
    assert report.deduped_sources == 1

    conn = connect(cfg.sqlite_path)
    try:
        count = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
        assert count == 1
    finally:
        conn.close()


def test_import_markdown_directory_reads_frontmatter(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "frontmatter.md").write_text(
        """---
title: Frontmatter Title
source_type: note
platform: linkedin
author: Alice
url: https://example.com/post
external_ref: ext-123
captured_at: 2026-04-27T08:00:00Z
---

# Fallback Title

Body text.
""",
        encoding="utf-8",
    )

    report = import_markdown_directory(docs)
    assert report.imported_sources == 1

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute(
            "SELECT title, source_type, platform, author, url, external_ref, metadata_json FROM sources LIMIT 1"
        ).fetchone()
        assert row[0] == "Frontmatter Title"
        assert row[1] == "note"
        assert row[2] == "linkedin"
        assert row[3] == "Alice"
        assert row[4] == "https://example.com/post"
        assert row[5] == "ext-123"
        assert "body_preview" in row[6]
    finally:
        conn.close()


def test_import_markdown_directory_creates_task_candidate(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "task.md").write_text("# Follow Up\n\nTODO: call importer and confirm delivery.\nDue tomorrow.", encoding="utf-8")

    report = import_markdown_directory(docs)
    assert report.imported_sources == 1

    conn = connect(cfg.sqlite_path)
    try:
        task_row = conn.execute("SELECT title, description, source_id FROM tasks LIMIT 1").fetchone()
        assert task_row is not None
        assert task_row[0] == "Follow Up"
        assert task_row[2].startswith("md-")
        page_row = conn.execute("SELECT path, summary FROM pages WHERE page_type='source' LIMIT 1").fetchone()
        assert page_row is not None
        assert Path(page_row[0]).exists()
        assert "Follow Up" in page_row[1]
    finally:
        conn.close()


def test_import_markdown_directory_ignores_weak_task_signals(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "note.md").write_text("# Short Note\n\nMaybe follow up later if useful.", encoding="utf-8")

    report = import_markdown_directory(docs)
    assert report.imported_sources == 1

    conn = connect(cfg.sqlite_path)
    try:
        task_count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        assert task_count == 0
    finally:
        conn.close()


def test_import_markdown_directory_creates_related_entities(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "entities.md").write_text(
        """---
title: Supplier Notes
related_entities:
  - ACME Seafood
  - Maria Lopez
entities: Vima Foods, John Smith
---

# Supplier Notes

TODO: contact ACME Seafood and Maria Lopez.
Shared note body.
""",
        encoding="utf-8",
    )

    report = import_markdown_directory(docs)
    assert report.imported_sources == 1
    assert report.imported_entities >= 2
    assert report.imported_links >= 2
    assert report.search_refreshed is True
    assert len(report.applied_entity_candidates) == 4
    assert any(item["promoted"] for item in report.applied_entity_candidates)
    assert len(report.imported_source_pages) == 1
    assert report.imported_source_pages[0]["page_path"].endswith("/brain/pages/sources/supplier-notes.md")

    expected_source_id = report.imported_source_pages[0]["source_id"]
    results = search("Supplier Notes")
    assert any(row["target_type"] == "source" and row["title"] == "Supplier Notes" for row in results)
    assert any(row["target_type"] == "entity" and row["target_id"] == f"ent-source-{expected_source_id}" for row in results)

    source_page = workspace / "brain" / "pages" / "sources" / "supplier-notes.md"
    assert source_page.exists()
    text = source_page.read_text(encoding="utf-8")
    assert "## Related Entities" in text
    assert "## Follow-up Task" in text

    entity_page = workspace / "brain" / "pages" / "entities" / "acme-seafood.md"
    assert entity_page.exists()
    entity_text = entity_page.read_text(encoding="utf-8")
    assert "## Sources" in entity_text
    assert "../sources/supplier-notes.md" in entity_text

    task_page = workspace / "brain" / "pages" / "tasks" / "supplier-notes.md"
    assert task_page.exists()
    task_text = task_page.read_text(encoding="utf-8")
    assert "## Source" in task_text
    assert "../sources/supplier-notes.md" in task_text

    conn = connect(cfg.sqlite_path)
    try:
        rows = conn.execute("SELECT canonical_name, entity_type, summary FROM entities ORDER BY canonical_name").fetchall()
        names = {row[0]: (row[1], row[2]) for row in rows}
        assert "ACME Seafood" in names
        assert "Maria Lopez" in names
        assert "Vima Foods" in names
        assert "John Smith" in names
        assert names["ACME Seafood"][0] == "organization"
        assert names["Maria Lopez"][0] == "person"
        assert names["Vima Foods"][0] == "organization"
        assert names["John Smith"][0] == "person"
        page_row = conn.execute("SELECT path FROM pages WHERE entity_id='ent-acme-seafood' LIMIT 1").fetchone()
        assert page_row is not None
        assert Path(page_row[0]).exists()
        link_row = conn.execute("SELECT relation_type, to_entity_id FROM entity_links WHERE from_entity_id LIKE 'ent-source-md-%' LIMIT 1").fetchone()
        assert link_row is not None
        assert link_row[0] == "mentions"
    finally:
        conn.close()


def test_import_markdown_directory_dry_run_only_plans(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "dry.md").write_text("""---
title: Dry Run Note
related_entities:
  - ACME Seafood
---

# Dry Run Note

TODO: call importer and confirm delivery.
""", encoding="utf-8")

    report = import_markdown_directory(docs, dry_run=True)
    assert report.scanned_files == 1
    assert report.planned_sources == 1
    assert report.planned_tasks == 1
    assert report.planned_entities == 1
    assert report.planned_links == 1
    assert len(report.planned_source_pages) == 1
    assert report.planned_source_pages[0]["page_path"].endswith("/brain/pages/sources/dry-run-note.md")
    assert report.imported_sources == 0

    conn = connect(cfg.sqlite_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0] == 0
    finally:
        conn.close()
