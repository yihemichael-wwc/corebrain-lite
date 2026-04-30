from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Entity, Source, Task
from corebrain.services.maintenance import init_db
from corebrain.services.ingest import upsert_entity, add_source
from corebrain.services.indexing import search
from corebrain.utils.files import ensure_workspace
from corebrain.utils.markdown import build_summary_preview, extract_heading_links, render_human_readable_result


MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace, *, result_type_order=None):
    db_path = workspace / "data" / "corebrain.db"
    search_block = "search:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n"
    if result_type_order:
        search_block += "  result_type_order:\n" + "".join(f"    - {item}\n" for item in result_type_order)
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\n{search_block}",
        encoding="utf-8",
    )


def test_search_after_entity_upsert(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))
    results = search("Acme")
    assert len(results) >= 1
    assert results[0]["target_id"] == "ent_1"
    assert results[0]["page_path"]
    assert "Current Truth" in results[0]["body"]


def test_search_after_source_add(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    add_source(
        Source(
            id="src_note_1",
            source_type="note",
            title="Supplier Notes",
            url="https://example.com/supplier",
            platform="web",
            author="Alice",
            external_ref="supplier-notes.md",
            metadata_json={
                "body_preview": "ACME Seafood pricing notes",
                "related_entities": ["ACME Seafood"],
                "followup_task_id": "task-src_note_1",
            },
        )
    )
    results = search("Supplier")
    assert len(results) >= 1
    row = results[0]
    assert row["target_type"] == "source"
    assert row["target_id"] == "src_note_1"
    assert row["page_path"].endswith("/brain/pages/sources/supplier-notes.md")
    assert row["result_group"] == "evidence"
    assert "## Related Entities" in row["body"]
    assert "## Timeline" in row["body"]
    assert "## Relationships" in row["body"]


def test_search_query_expansion_handles_partial_terms(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    add_source(
        Source(
            id="src_note_2",
            source_type="note",
            title="Barcelona Seafood Import Notes",
            platform="web",
            author="Alice",
            external_ref="barcelona-seafood.md",
            metadata_json={"body_preview": "Importer notes"},
        )
    )
    results = search("Barcelona Seafood")
    assert any(row["target_id"] == "src_note_2" for row in results)


def test_search_entity_result_uses_entity_page_when_task_shares_entity_id(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_vima", canonical_name="Vima Foods", entity_type="organization", summary="Seafood buyer"))

    conn = connect(cfg.sqlite_path)
    try:
        from corebrain.services.entity_service import TaskService

        task_service = TaskService(conn, cfg.workspace / "brain" / "pages")
        task_service.create_task(
            Task(
                id="task_vima_followup",
                title="Follow up with Vima Foods",
                description="Call the buyer next week",
                related_entity_id="ent_vima",
                domain="sales",
            )
        )
        conn.commit()
    finally:
        conn.close()

    results = search("Vima Foods")
    entity_row = next(row for row in results if row["target_type"] == "entity" and row["target_id"] == "ent_vima")
    assert entity_row["page_path"].endswith("/brain/pages/entities/vima-foods.md")
    assert entity_row["result_group"] == "knowledge"


def test_search_command_shows_group_and_score(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_1", canonical_name="Acme Seafood", entity_type="organization", summary="Seafood buyer"))

    from typer.testing import CliRunner
    from corebrain.cli import app

    result = CliRunner().invoke(app, ["search", "Acme"])
    assert result.exit_code == 0
    assert "[KNOWLEDGE]" in result.stdout
    assert "Score:" in result.stdout


def test_search_command_json_output(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_1", canonical_name="Acme Seafood", entity_type="organization", summary="Seafood buyer"))

    from typer.testing import CliRunner
    from corebrain.cli import app

    result = CliRunner().invoke(app, ["search", "Acme", "--json"])
    assert result.exit_code == 0
    payload = __import__("json").loads(result.stdout)
    assert payload["query"] == "Acme"
    assert payload["limit"] == 20
    assert payload["results"]
    assert payload["results"][0]["result_group"] == "knowledge"
    assert payload["results"][0]["search_score"] is not None


def test_search_prefers_recently_updated_pages(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_old", canonical_name="Old Buyer", entity_type="organization", summary="Older record"))
    upsert_entity(Entity(id="ent_new", canonical_name="New Buyer", entity_type="organization", summary="Newest record"))

    conn = connect(cfg.sqlite_path)
    try:
        conn.execute("UPDATE pages SET updated_at='2026-04-27T10:00:00Z' WHERE entity_id='ent_old'")
        conn.execute("UPDATE pages SET updated_at='2026-04-27T20:00:00Z' WHERE entity_id='ent_new'")
        conn.commit()
    finally:
        conn.close()

    results = search("Buyer")
    assert results[0]["target_id"] == "ent_new"


def test_search_result_type_order_is_configurable(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace, result_type_order=["source", "entity", "task", "other"])
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_same", canonical_name="Shared Term", entity_type="organization", summary="Entity hit"))
    add_source(
        Source(
            id="src_same",
            source_type="note",
            title="Shared Term Source",
            platform="web",
            author="Alice",
            external_ref="shared-term.md",
            metadata_json={"body_preview": "Shared Term", "related_entities": ["Shared Term"]},
        )
    )

    results = search("Shared Term")
    assert results[0]["target_type"] == "source"
    assert results[0]["result_group"] == "evidence"


def test_heading_links_are_human_readable():
    text = """# Title

## Current Truth
content

## Key Facts
more
"""
    headings = extract_heading_links(text)
    assert [h.text for h in headings] == ["Current Truth", "Key Facts"]
    assert headings[0].anchor == "current-truth"


def test_render_human_readable_result_includes_links():
    rendered = render_human_readable_result(
        title="Acme",
        target_type="entity",
        target_id="ent_1",
        summary="Test org",
        page_path="/tmp/pages/entities/acme.md",
        markdown_text="# Title\n\n## Current Truth\n\n## Sources\n",
    )
    assert "Acme [entity:ent_1]" in rendered
    assert "Summary: Test org" in rendered
    assert "[Current Truth](/tmp/pages/entities/acme.md#current-truth)" in rendered


def test_render_human_readable_result_shows_timeline_and_relationships():
    rendered = render_human_readable_result(
        title="Vima Foods",
        target_type="entity",
        target_id="ent_vima",
        summary="Seafood buyer",
        page_path="/tmp/pages/entities/vima-foods.md",
        markdown_text="""# Vima Foods

## Relationships
- supplier: ent_a
- buyer: ent_b

## Timeline
- 2026-04-27: Met buyer
- 2026-04-26: Follow-up call

## Related Entities
- Alpha Seafood
""",
    )
    assert "Relationships:" in rendered
    assert "- supplier: ent_a" in rendered
    assert "Timeline:" in rendered
    assert "- 2026-04-27: Met buyer" in rendered
    assert "Related Entities:" in rendered
    assert "- Alpha Seafood" in rendered


def test_build_summary_preview_prefers_timeline_relationships():
    preview = build_summary_preview("""# Vima Foods

## Current Truth
Seafood buyer in Spain

## Timeline
- 2026-04-27: Met buyer
- 2026-04-26: Follow-up call

## Relationships
- buyer: ent_market

## Related Entities
- Alpha Seafood
""")
    assert "2026-04-27: Met buyer" in preview
    assert "buyer: ent_market" in preview
    assert "Alpha Seafood" in preview


def test_build_summary_preview_surfaces_governance_sections():
    preview = build_summary_preview("""# Dream Dedupe Candidates

## Candidate Groups
- group 1: ent_a: Alpha Seafood, ent_b: Alpha Seafoods

## Decision
- status: approved
- note: merged_into=ent_a

## Merge Diff Summary
- links=2, timeline_events=1, tasks=1, pages=1

## Recommended Actions
- confirm whether each candidate group is the same real-world entity
""")
    assert "group 1: ent_a: Alpha Seafood" in preview
    assert "status: approved" in preview
    assert "links=2, timeline_events=1, tasks=1, pages=1" in preview


def test_render_human_readable_result_shows_governance_sections():
    rendered = render_human_readable_result(
        title="Dream Dedupe Candidates",
        target_type="report",
        target_id="rep_1",
        summary="group 1: ent_a: Alpha Seafood",
        page_path="/tmp/pages/reports/dream-dedupe.md",
        markdown_text="""# Dream Dedupe Candidates

## Candidate Groups
- group 1: ent_a: Alpha Seafood

## Decision
- status: approved

## Merge Diff Summary
- links=2, timeline_events=1, tasks=1, pages=1

## Recommended Actions
- confirm whether each candidate group is the same real-world entity
""",
    )
    assert "Candidate Groups:" in rendered
    assert "- group 1: ent_a: Alpha Seafood" in rendered
    assert "Decision:" in rendered
    assert "Merge Diff Summary:" in rendered
    assert "Recommended Actions:" in rendered
