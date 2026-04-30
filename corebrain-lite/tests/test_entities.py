from __future__ import annotations

from pathlib import Path

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.models import Entity, EntityLink, TimelineEvent, Task, Source, Page
from corebrain.services.maintenance import init_db
from corebrain.services.ingest import upsert_entity, add_link, add_event, create_task, add_source
from corebrain.utils.files import ensure_workspace
from corebrain.utils.time import now_iso


MIGRATIONS = Path("/home/derek/.openclaw/workspace-main/corebrain-lite/migrations")


def _write_cfg(tmp_path, workspace):
    db_path = workspace / "data" / "corebrain.db"
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "default.yaml").write_text(
        f"workspace: {workspace}\nsqlite_path: {db_path}\npages_dir: {workspace}/brain/pages\nartifacts_dir: {workspace}/data/artifacts\nlogs_dir: {workspace}/logs\njobs_dir: {workspace}/jobs\nsearch:\n  enable_fts: true\n  enable_embeddings: false\n  max_results: 20\n",
        encoding="utf-8",
    )


def test_entity_model_smoke():
    e = Entity(id="ent_1", canonical_name="Acme", entity_type="organization")
    assert e.id == "ent_1"
    assert e.canonical_name == "Acme"


def test_entity_upsert_roundtrip(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT canonical_name, entity_type, summary FROM entities WHERE id='ent_1'").fetchone()
        assert row[0] == "Acme"
        assert row[1] == "organization"
        assert row[2] == "Test org"
        page = conn.execute("SELECT path FROM pages WHERE entity_id='ent_1'").fetchone()
        assert page is not None
        assert Path(page[0]).exists()
    finally:
        conn.close()


def test_book_entity_renders_contents_links(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    book = Entity(
        id="book_1",
        canonical_name="Deep Learning",
        entity_type="book",
        domain="ai",
        summary="经典深度学习教材",
        metadata_json={
            "chapters": [
                {"title": "Introduction", "href": "https://example.com/book#intro"},
                {"title": "Optimization", "anchor": "optimization"},
            ]
        },
    )
    upsert_entity(book)

    conn = connect(cfg.sqlite_path)
    try:
        page_row = conn.execute("SELECT path, template_name FROM pages WHERE entity_id='book_1'").fetchone()
        assert page_row is not None
        assert page_row[1] == "book.md.j2"
        content = Path(page_row[0]).read_text(encoding="utf-8")
        assert "## Contents" in content
        assert "[Introduction](https://example.com/book#intro)" in content
        assert "[Optimization]" in content
    finally:
        conn.close()


def test_source_add_autodetects_book(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    add_source(Source(id="src_book_1", source_type="book", title="Deep Learning", url="https://example.com/book", platform="web", imported_at=now_iso()))

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT id, entity_type, canonical_name FROM entities WHERE entity_type='book'").fetchone()
        assert row is not None
        assert row[0].startswith("book-")
        assert row[1] == "book"
        assert row[2] == "Deep Learning"
        page_row = conn.execute("SELECT template_name FROM pages WHERE entity_id=?", (row[0],)).fetchone()
        assert page_row is not None
        assert page_row[0] == "book.md.j2"
    finally:
        conn.close()


def test_link_and_event_roundtrip(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_a", canonical_name="Alpha", entity_type="organization", summary="A"))
    upsert_entity(Entity(id="ent_b", canonical_name="Beta", entity_type="organization", summary="B"))

    add_link(EntityLink(id="lnk_1", from_entity_id="ent_a", relation_type="related_to", to_entity_id="ent_b", created_at=now_iso(), updated_at=now_iso()))
    add_event(TimelineEvent(id="evt_1", entity_id="ent_a", event_type="created", event_time=now_iso(), title="Created", description="created entity", created_at=now_iso()))

    conn = connect(cfg.sqlite_path)
    try:
        link_row = conn.execute("SELECT from_entity_id, relation_type, to_entity_id FROM entity_links WHERE id='lnk_1'").fetchone()
        assert link_row[0] == "ent_a"
        assert link_row[1] == "related_to"
        assert link_row[2] == "ent_b"
        evt_row = conn.execute("SELECT entity_id, event_type, title FROM timeline_events WHERE id='evt_1'").fetchone()
        assert evt_row[0] == "ent_a"
        assert evt_row[1] == "created"
        assert evt_row[2] == "Created"
    finally:
        conn.close()


def test_source_add_and_list_roundtrip(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    add_source(Source(id="src_1", source_type="web", title="Acme page", url="https://example.com/acme", platform="web", author="Joanna", external_ref="acme-1", imported_at=now_iso()))

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT id, source_type, title, url, platform, author, external_ref FROM sources WHERE id='src_1'").fetchone()
        assert row[0] == "src_1"
        assert row[1] == "web"
        assert row[2] == "Acme page"
        assert row[3] == "https://example.com/acme"
        assert row[4] == "web"
        assert row[5] == "Joanna"
        assert row[6] == "acme-1"

        from corebrain.repositories import SourceRepository
        rows = SourceRepository(conn).list()
        assert len(rows) == 1
        assert rows[0]["id"] == "src_1"
    finally:
        conn.close()


def test_task_create_roundtrip(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))

    create_task(Task(id="tsk_1", title="Follow up Acme", description="Send intro", related_entity_id="ent_1", created_at=now_iso(), updated_at=now_iso()))

    conn = connect(cfg.sqlite_path)
    try:
        task_row = conn.execute("SELECT title, status, related_entity_id FROM tasks WHERE id='tsk_1'").fetchone()
        assert task_row[0] == "Follow up Acme"
        assert task_row[1] == "pending"
        assert task_row[2] == "ent_1"

        page_row = conn.execute("SELECT page_type, path FROM pages WHERE id='pag_tsk_1'").fetchone()
        assert page_row[0] == "task"
        assert Path(page_row[1]).exists()

        search_row = conn.execute("SELECT target_type, target_id, title FROM search_index WHERE target_type='task' AND target_id='tsk_1'").fetchone()
        assert search_row[0] == "task"
        assert search_row[1] == "tsk_1"
        assert search_row[2] == "Follow up Acme"
    finally:
        conn.close()


def test_task_complete_refreshes_page_and_index(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_1", canonical_name="Acme", entity_type="organization", summary="Test org"))
    create_task(Task(id="tsk_2", title="Follow up Acme", description="Send intro", related_entity_id="ent_1", created_at=now_iso(), updated_at=now_iso()))

    from corebrain.commands.task_cmd import task_complete
    task_complete(task_id="tsk_2", result_summary="sent intro")

    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT status, result_summary FROM tasks WHERE id='tsk_2'").fetchone()
        assert row[0] == "done"
        assert row[1] == "sent intro"
        page = conn.execute("SELECT path FROM pages WHERE id='pag_tsk_2'").fetchone()
        assert page is not None
        assert Path(page[0]).exists()
    finally:
        conn.close()


def test_dream_dedupe_finds_exact_and_near_duplicates(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)

    upsert_entity(Entity(id="ent_a", canonical_name="Vima Foods", entity_type="organization", summary="A"))
    upsert_entity(Entity(id="ent_b", canonical_name="Vima Food", entity_type="organization", summary="B"))
    upsert_entity(Entity(id="ent_c", canonical_name="Vima Foods SL", entity_type="organization", summary="C"))
    upsert_entity(Entity(id="ent_d", canonical_name="Vima Foods", entity_type="book", summary="Book should not match org"))

    from corebrain.services.dream_dedupe import run_dream_dedupe

    report = run_dream_dedupe()
    assert any(set(group) == {"ent_a", "ent_b"} or set(group) == {"ent_a", "ent_c"} or set(group) == {"ent_b", "ent_c"} for group in report.groups)
    assert all("ent_d" not in group for group in report.groups)

    conn = connect(cfg.sqlite_path)
    try:
        page = conn.execute("SELECT page_type, title FROM pages WHERE page_type='report' AND title='Dream Dedupe Candidates'").fetchone()
        assert page is not None
        search_row = conn.execute("SELECT target_type, title FROM search_index WHERE target_type='report' AND title='Dream Dedupe Candidates'").fetchone()
        assert search_row is not None
        task_row = conn.execute("SELECT id, title, task_type FROM tasks WHERE title='Review dedupe candidates and propose merges'").fetchone()
        assert task_row is not None
        assert task_row[2] == 'review'
        page_row = conn.execute("SELECT path FROM pages WHERE id=?", (f'pag_{task_row[0]}',)).fetchone()
        assert page_row is not None
        content = Path(page_row[0]).read_text(encoding='utf-8')
        assert '## Recommended Actions' in content
        assert '## Candidate Groups' in content
        assert 'report_page_id: ' in content
    finally:
        conn.close()


def test_task_approve_and_reject_finalize_tasks(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_a", canonical_name="Alpha", entity_type="organization", summary="A"))
    create_task(Task(id="review_1", title="Review merge proposal", task_type="review", status="pending", priority=2, description="Inspect dedupe candidates", metadata_json={"kind": "dedupe"}, created_at=now_iso(), updated_at=now_iso()))

    from corebrain.commands.task_cmd import task_approve, task_reject

    task_approve(task_id="review_1", note="looks good")
    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT status, result_summary FROM tasks WHERE id='review_1'").fetchone()
        assert row[0] == 'done'
        assert row[1] == 'looks good'
        page_row = conn.execute("SELECT path FROM pages WHERE id='pag_review_1'").fetchone()
        assert page_row is not None
        content = Path(page_row[0]).read_text(encoding='utf-8')
        assert '## Result' in content
        assert 'looks good' in content
    finally:
        conn.close()

    create_task(Task(id="review_2", title="Review merge proposal 2", task_type="review", status="pending", priority=2, description="Inspect dedupe candidates", metadata_json={"kind": "dedupe"}, created_at=now_iso(), updated_at=now_iso()))
    task_reject(task_id="review_2", note="not enough evidence")
    conn = connect(cfg.sqlite_path)
    try:
        row = conn.execute("SELECT status, result_summary FROM tasks WHERE id='review_2'").fetchone()
        assert row[0] == 'done'
        assert row[1] == 'not enough evidence'
        page_row = conn.execute("SELECT path FROM pages WHERE id='pag_review_2'").fetchone()
        assert page_row is not None
        content = Path(page_row[0]).read_text(encoding='utf-8')
        assert '## Result' in content
        assert 'not enough evidence' in content
    finally:
        conn.close()


def test_dream_proposals_list_shows_summary_fields(tmp_path, monkeypatch, capsys):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_a", canonical_name="Vima Foods", entity_type="organization", summary="A"))
    upsert_entity(Entity(id="ent_b", canonical_name="Vima Food", entity_type="organization", summary="B"))
    from corebrain.services.dream_dedupe import run_dream_dedupe
    run_dream_dedupe()

    from corebrain.commands.dream_cmd import dream_proposals
    dream_proposals()
    out = capsys.readouterr().out
    assert 'pending_merge_proposals:' in out
    assert 'groups=' in out
    assert 'updated_at=' in out
    assert 'result=pending review' in out


def test_merge_proposal_approve_archives_source_and_adds_alias(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_a", canonical_name="Vima Foods", entity_type="organization", summary="A"))
    upsert_entity(Entity(id="ent_b", canonical_name="Vima Food", entity_type="organization", summary="B"))
    from corebrain.services.dream_dedupe import run_dream_dedupe
    report = run_dream_dedupe()
    assert report.proposal_task_id is not None

    from corebrain.services.entity_service import TaskService
    conn2 = connect(cfg.sqlite_path)
    try:
        TaskService(conn2, cfg.workspace / "brain" / "pages").complete_merge_proposal(report.proposal_task_id, approve=True, note="merge approved")
    finally:
        conn2.close()

    conn = connect(cfg.sqlite_path)
    try:
        archived = conn.execute("SELECT status, archived_at FROM entities WHERE id='ent_b'").fetchone()
        assert archived[0] == 'archived'
        assert archived[1] is not None
        alias = conn.execute("SELECT alias, alias_type FROM entity_aliases WHERE entity_id='ent_a' AND alias LIKE 'Vima%' ORDER BY created_at DESC LIMIT 1").fetchone()
        assert alias is not None
        assert alias[1] == 'merge'
        task_row = conn.execute("SELECT status, result_summary FROM tasks WHERE id=?", (report.proposal_task_id,)).fetchone()
        assert task_row[0] == 'done'
        assert 'merged_into=ent_a' in task_row[1]
        report_page = conn.execute("SELECT path FROM pages WHERE page_type='report' AND title='Dream Dedupe Candidates' ORDER BY updated_at DESC LIMIT 1").fetchone()
        assert report_page is not None
        report_content = Path(report_page[0]).read_text(encoding='utf-8')
        assert '## Decision' in report_content
        assert 'approved' in report_content
        assert 'merge_results' in report_content
        assert 'candidate_groups' in report_content
        assert 'merge_diff_summary:' in report_content
        assert 'suggested_canonical:' in report_content
        assert 'confidence:' in report_content
        assert 'why_matched:' in report_content
        assert 'merged_aliases=' in task_row[1]
        assert 'relinked_links=' in task_row[1]
        assert 'merge_diff=before(source:ent_b)=>after(target:ent_a)' in task_row[1]
        assert 'group 1:' in report_content
    finally:
        conn.close()


def test_merge_proposal_can_target_specific_group(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_a", canonical_name="Vima Foods", entity_type="organization", summary="A"))
    upsert_entity(Entity(id="ent_b", canonical_name="Vima Food", entity_type="organization", summary="B"))
    upsert_entity(Entity(id="ent_c", canonical_name="Alpha Marine", entity_type="organization", summary="C"))
    upsert_entity(Entity(id="ent_d", canonical_name="Alpha Marine Ltd", entity_type="organization", summary="D"))
    from corebrain.services.dream_dedupe import run_dream_dedupe
    report = run_dream_dedupe()
    assert report.proposal_task_id is not None

    from corebrain.services.entity_service import TaskService
    conn2 = connect(cfg.sqlite_path)
    try:
        TaskService(conn2, cfg.workspace / "brain" / "pages").complete_merge_proposal(report.proposal_task_id, approve=True, note="merge only second group", group_index=2)
    finally:
        conn2.close()
    conn = connect(cfg.sqlite_path)
    try:
        metadata = conn.execute("SELECT metadata_json FROM tasks WHERE id=?", (report.proposal_task_id,)).fetchone()[0]
        import json
        groups = json.loads(metadata)["candidate_groups"]
        selected = next(group for group in groups if group["group_index"] == 2)
        other = next(group for group in groups if group["group_index"] == 1)
        selected_target = selected["entity_ids"][0]
        selected_source = selected["entity_ids"][1]
        row = conn.execute("SELECT status FROM entities WHERE id=?", (selected_target,)).fetchone()
        assert row[0] == 'active'
        row = conn.execute("SELECT status FROM entities WHERE id=?", (selected_source,)).fetchone()
        assert row[0] == 'archived'
        for entity_id in other["entity_ids"]:
            row = conn.execute("SELECT status FROM entities WHERE id=?", (entity_id,)).fetchone()
            assert row[0] == 'active'
        entity_page = conn.execute("SELECT path FROM pages WHERE entity_id=?", (selected_target,)).fetchone()
        assert entity_page is not None
        content = Path(entity_page[0]).read_text(encoding='utf-8')
        assert '## Governance Index' in content
        assert 'Merge Decision Ledger —' in content
        assert 'pag_merge-governance-' in content
        assert 'decision:' in content
        assert 'why_matched:' in content
    finally:
        conn.close()


def test_governance_index_limits_recent_entries(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_a", canonical_name="Vima Foods", entity_type="organization", summary="A"))
    from corebrain.services.entity_service import EntityService
    conn = connect(cfg.sqlite_path)
    try:
        service = EntityService(conn, cfg.workspace / "brain" / "pages")
        for idx in range(6):
            page = Page(
                id=f"pag_ledger_{idx}",
                page_type="report",
                title=f"Merge Decision Ledger — Group {idx + 1}",
                slug=f"merge-decision-ledger-group-{idx + 1}",
                path=str(cfg.workspace / "brain" / "pages" / "reports" / f"merge-decision-ledger-group-{idx + 1}.md"),
                entity_id="ent_a",
                domain="core",
                template_name="report.md.j2",
                status="active",
                summary=f"decision=approved; merged_into=ent_a; why_matched=match {idx + 1}; note=note {idx + 1}",
                hash=None,
                created_at=now_iso(),
                updated_at=now_iso(),
                indexed_at=None,
            )
            service.pages.upsert(page)
            Path(page.path).parent.mkdir(parents=True, exist_ok=True)
            Path(page.path).write_text(
                "\n".join([
                    "---",
                    "page_type: report",
                    f"page_id: {page.id}",
                    f"entity_id: {page.entity_id}",
                    "---",
                    "",
                    f"# {page.title}",
                    "",
                    "- decision: approved",
                    "- merged_into: ent_a",
                    f"- why_matched: match {idx + 1}",
                    f"- note: note {idx + 1}",
                ]),
                encoding="utf-8",
            )
        service.render_entity_page("ent_a")
        page = service.pages.get_by_entity("ent_a")
        content = Path(page["path"]).read_text(encoding='utf-8')
        assert content.count('Merge Decision Ledger —') == 5
        assert '- ... and 1 more' in content
        assert 'why_matched: match 1' not in content
    finally:
        conn.close()


def test_merge_proposal_reject_records_group_note(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_cfg(tmp_path, workspace)
    monkeypatch.chdir(tmp_path)
    cfg = load_config("config/default.yaml")
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, MIGRATIONS)
    upsert_entity(Entity(id="ent_a", canonical_name="Vima Foods", entity_type="organization", summary="A"))
    upsert_entity(Entity(id="ent_b", canonical_name="Vima Food", entity_type="organization", summary="B"))
    from corebrain.services.dream_dedupe import run_dream_dedupe
    report = run_dream_dedupe()
    assert report.proposal_task_id is not None

    from corebrain.services.entity_service import TaskService
    conn2 = connect(cfg.sqlite_path)
    try:
        TaskService(conn2, cfg.workspace / "brain" / "pages").complete_merge_proposal(report.proposal_task_id, approve=False, note="skip for now", group_index=1)
    finally:
        conn2.close()

    conn = connect(cfg.sqlite_path)
    try:
        task_row = conn.execute("SELECT status, result_summary FROM tasks WHERE id=?", (report.proposal_task_id,)).fetchone()
        assert task_row[0] == 'done'
        assert 'rejected_group=1' in task_row[1]
        report_page = conn.execute("SELECT path FROM pages WHERE page_type='report' AND title='Dream Dedupe Candidates' ORDER BY updated_at DESC LIMIT 1").fetchone()
        assert report_page is not None
        report_content = Path(report_page[0]).read_text(encoding='utf-8')
        assert '## Decision' in report_content
        assert 'rejected' in report_content
        assert 'rejected_group_note: rejected_group=1' in report_content
    finally:
        conn.close()
