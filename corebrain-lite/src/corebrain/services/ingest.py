from __future__ import annotations

from pathlib import Path

from corebrain.services.entity_service import EntityService, TaskService
from corebrain.models import Entity, Source, TimelineEvent, Task, EntityLink
from corebrain.runtime import open_brain_runtime
from corebrain.utils.time import now_iso
from corebrain.utils.slug import slugify
from corebrain.utils.jsonx import dumps
from corebrain.repositories import SourceRepository, PageRepository, SearchRepository
from corebrain.utils.markdown import build_summary_preview, render_human_readable_result, render_section_links


def _looks_like_book(source: Source) -> bool:
    title = (source.title or "").lower()
    url = (source.url or "").lower()
    source_type = (source.source_type or "").lower()
    platform = (source.platform or "").lower()
    ref = (source.external_ref or "").lower()
    tokens = " ".join([title, url, source_type, platform, ref])
    if source_type == "book":
        return True
    if any(k in tokens for k in ["book", "chapter", "toc", "table-of-contents", "table of contents", "preface", "index"]):
        return True
    if url.endswith(".pdf") or "epub" in tokens or "kindle" in tokens:
        return True
    return False


def _book_metadata_from_source(source: Source) -> dict:
    meta = dict(source.metadata_json or {})
    meta.setdefault("render_profile", "book")
    meta.setdefault("layout", "book")
    return meta


def add_source(source: Source, conn=None, cfg=None):
    if conn is None:
        with open_brain_runtime() as (runtime_cfg, runtime_conn):
            return _add_source_with_runtime(source, runtime_cfg, runtime_conn)
    if cfg is None:
        raise ValueError("add_source requires cfg when conn is provided")
    return _add_source_with_runtime(source, cfg, conn)


def _add_source_with_runtime(source: Source, cfg, conn):
    repo = SourceRepository(conn)
    result = repo.add(source)
    pages = PageRepository(conn)
    search = SearchRepository(conn)
    page_id = f"src_{source.id}"
    page_path = cfg.workspace / "brain" / "pages" / "sources" / f"{slugify(source.title or source.id)}.md"
    page_path.parent.mkdir(parents=True, exist_ok=True)
    summary = source.title or source.url or source.external_ref or source.author or source.source_type
    if source.metadata_json and source.metadata_json.get("frontmatter"):
        fm = source.metadata_json["frontmatter"]
        summary = fm.get("title") or summary
    source_details = [
        f"- source_type: {source.source_type}",
        f"- platform: {source.platform or ''}",
        f"- author: {source.author or ''}",
        f"- url: {source.url or ''}",
        f"- external_ref: {source.external_ref or ''}",
        f"- captured_at: {source.captured_at or ''}",
        f"- imported_at: {result.get('imported_at') or ''}",
        f"- raw_path: {source.raw_path or ''}",
        f"- normalized_path: {source.normalized_path or ''}",
    ]
    source_notes = source.metadata_json.get("frontmatter") if isinstance(source.metadata_json, dict) else {}
    frontmatter_lines = []
    if source_notes:
        frontmatter_lines.append("## Frontmatter")
        for key in sorted(source_notes):
            frontmatter_lines.append(f"- {key}: {source_notes[key]}")
    metadata = source.metadata_json if isinstance(source.metadata_json, dict) else {}
    source_preview = metadata.get("body_preview") if isinstance(metadata, dict) else ""
    related_entities = metadata.get("related_entities") if isinstance(metadata, dict) else []
    followup_task_id = metadata.get("followup_task_id") if isinstance(metadata, dict) else None
    source_markdown = str(source_preview or "")
    rendered = render_human_readable_result(
        title=source.title or source.id,
        target_type="source",
        target_id=source.id,
        summary=summary,
        page_path=str(page_path),
        markdown_text=source_markdown,
    )
    timeline_lines = [
        f"- imported_at: {result.get('imported_at') or ''}",
        f"- captured_at: {source.captured_at or ''}",
        f"- source_type: {source.source_type or ''}",
    ]
    if related_entities:
        related_names = [item.get('name') if isinstance(item, dict) else str(item) for item in related_entities]
        related_names = [name.strip() for name in related_names if isinstance(name, str) and name.strip()]
        timeline_lines.append(f"- related_entities: {', '.join(related_names)}")
    if followup_task_id:
        timeline_lines.append(f"- followup_task_id: {followup_task_id}")
    page_body = [
        "---",
        "page_type: source",
        f"page_id: {page_id}",
        f"source_id: {source.id}",
        f"source_type: {source.source_type}",
        f"platform: {source.platform or ''}",
        f"author: {source.author or ''}",
        "---",
        "",
        rendered,
        "",
        "## Details",
        *source_details,
        "",
        "## Timeline",
        *timeline_lines,
        "",
        *frontmatter_lines,
    ]
    if related_entities:
        related_names = [item.get('name') if isinstance(item, dict) else str(item) for item in related_entities]
        related_names = [name.strip() for name in related_names if isinstance(name, str) and name.strip()]
        page_body.extend(["", "## Relationships"])
        for name in related_names:
            entity_id = f"ent-{slugify(name)}"
            page_body.append(f"- mentions: [{name}](../entities/{slugify(name)}.md) [{entity_id}]")
        page_body.extend(["", "## Related Entities"])
        for name in related_names:
            entity_id = f"ent-{slugify(name)}"
            page_body.append(f"- [{name}](../entities/{slugify(name)}.md) [{entity_id}]")
    if followup_task_id:
        task_slug = slugify(source.title or source.id)
        page_body.extend(["", "## Follow-up Task", f"- [task:{followup_task_id}](../tasks/{task_slug}.md)"])
    if source_preview:
        page_body.extend(["", "## Preview", str(source_preview)])
    section_links = render_section_links(str(page_path), source_markdown)
    if section_links:
        page_body.extend(["", "## Sections", *section_links])
    page_path.write_text("\n".join(page_body), encoding="utf-8")
    page = type("PageObj", (), {
        "id": page_id,
        "page_type": "source",
        "title": source.title or source.id,
        "slug": slugify(source.title or source.id),
        "path": str(page_path),
        "entity_id": None,
        "domain": source.platform or source.source_type or "source",
        "template_name": "source.md.j2",
        "status": "active",
        "summary": summary,
        "hash": None,
        "indexed_at": result.get('imported_at') or source.imported_at,
    })()
    pages.upsert(page)
    page_text = page_path.read_text(encoding="utf-8")
    search.upsert(
        "source",
        source.id,
        source.title or source.id,
        build_summary_preview(page_text),
        page_text,
        source.platform or source.source_type or "source",
    )
    if _looks_like_book(source):
        entity_id = source.id if source.id.startswith("book-") else f"book-{slugify(source.title or source.id)}"
        service = EntityService(conn, cfg.workspace / "brain" / "pages")
        service.upsert_entity(
            Entity(
                id=entity_id,
                canonical_name=source.title or source.id,
                entity_type="book",
                domain="knowledge",
                summary=source.title or source.url or source.external_ref,
                metadata_json=_book_metadata_from_source(source),
            )
        )
    conn.commit()
    return result


def upsert_entity(entity: Entity):
    with open_brain_runtime() as (cfg, conn):
        service = EntityService(conn, cfg.workspace / "brain" / "pages")
        return service.upsert_entity(entity)


def add_event(event: TimelineEvent):
    with open_brain_runtime() as (cfg, conn):
        service = EntityService(conn, cfg.workspace / "brain" / "pages")
        return service.add_event(event)


def add_link(link: EntityLink):
    with open_brain_runtime() as (cfg, conn):
        service = EntityService(conn, cfg.workspace / "brain" / "pages")
        result = service.link(link)
        service.render_entity_page(link.from_entity_id)
        service.reindex_entity(link.from_entity_id)
        if link.to_entity_id != link.from_entity_id:
            service.render_entity_page(link.to_entity_id)
            service.reindex_entity(link.to_entity_id)
        conn.commit()
        return result


def create_task(task: Task):
    with open_brain_runtime() as (cfg, conn):
        service = TaskService(conn, cfg.workspace / "brain" / "pages")
        return service.create_task(task)
