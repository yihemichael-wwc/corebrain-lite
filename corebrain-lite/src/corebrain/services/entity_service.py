from __future__ import annotations

from pathlib import Path

from corebrain.models import Entity, TimelineEvent, Page, Task, EntityLink
from corebrain.repositories import EntityRepository, LinkRepository, TimelineRepository, PageRepository, TaskRepository, SearchRepository
from corebrain.utils.slug import slugify
from corebrain.utils.time import now_iso


class EntityService:
    def __init__(self, conn, pages_dir: Path):
        self.conn = conn
        self.pages_dir = pages_dir
        self.entities = EntityRepository(conn)
        self.pages = PageRepository(conn)
        self.timeline = TimelineRepository(conn)
        self.search = SearchRepository(conn)

    def upsert_entity(self, entity: Entity):
        record = self.entities.upsert(entity)
        page = self.pages.get_by_entity(entity.id)
        if page is None:
            page = Page(
                id=f"pag_{entity.id}",
                page_type="entity",
                title=entity.canonical_name,
                slug=slugify(entity.canonical_name),
                path=str(self.pages_dir / "entities" / f"{slugify(entity.canonical_name)}.md"),
                entity_id=entity.id,
                domain=entity.domain,
                template_name="entity.md.j2",
                status="active",
                summary=entity.summary,
                hash=None,
                created_at=now_iso(),
                updated_at=now_iso(),
                indexed_at=None,
            )
            self.pages.upsert(page)
        self.render_entity_page(entity.id)
        self.reindex_entity(entity.id)
        return record

    def add_event(self, event: TimelineEvent):
        record = self.timeline.add(event)
        self.render_entity_page(event.entity_id)
        self.reindex_entity(event.entity_id)
        return record

    def link(self, link: EntityLink):
        return LinkRepository(self.conn).add(link)

    def render_entity_page(self, entity_id: str):
        entity = self.entities.get_by_id(entity_id)
        if not entity:
            return None
        page = self.pages.get_by_entity(entity_id)
        if not page:
            return None
        events = self.timeline.list_for_entity(entity_id)
        links = LinkRepository(self.conn).list_for_entity(entity_id)
        sources = self.conn.execute(
            "SELECT s.* FROM sources s JOIN timeline_events e ON e.source_id = s.id WHERE e.entity_id=? ORDER BY e.event_time DESC",
            (entity_id,),
        ).fetchall()
        body = [
            f"---",
            f"page_type: entity",
            f"page_id: {page['id']}",
            f"entity_id: {entity['id']}",
            f"entity_type: {entity['entity_type']}",
            f"domain: {entity['domain']}",
            f"status: {entity['status']}",
            f"confidence: {entity['confidence']}",
            f"---",
            "",
            f"# {entity['canonical_name']}",
            "",
            "## Current Truth",
            entity.get("summary") or "",
            "",
            "## Key Facts",
            f"- subtype: {entity.get('subtype') or ''}",
            f"- description: {entity.get('description') or ''}",
            "",
            "## Relationships",
            "\n".join([f"- {l['relation_type']}: {l['to_entity_id']}" for l in links]) or "- none",
            "",
            "## Timeline",
            "\n".join([f"- {e['event_time']}: {e.get('title') or e['event_type']}" for e in events]) or "- none",
            "",
            "## Sources",
            "\n".join([f"- {s['id']}: {s['title'] or s['url'] or ''}" for s in sources]) or "- none",
        ]
        path = Path(page["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(body), encoding="utf-8")
        self.pages.upsert(type("PageObj", (), {**page, "summary": entity.get("summary"), "indexed_at": now_iso()}))
        return path

    def reindex_entity(self, entity_id: str):
        entity = self.entities.get_by_id(entity_id)
        page = self.pages.get_by_entity(entity_id)
        if not entity or not page:
            return None
        body = Path(page["path"]).read_text(encoding="utf-8") if Path(page["path"]).exists() else ""
        self.search.upsert("entity", entity_id, entity["canonical_name"], entity.get("summary") or "", body, entity.get("domain") or "core")
        self.conn.commit()
        return True


class TaskService:
    def __init__(self, conn, pages_dir: Path | None = None):
        self.conn = conn
        self.pages_dir = pages_dir
        self.tasks = TaskRepository(conn)
        self.pages = PageRepository(conn)
        self.search = SearchRepository(conn)

    def create_task(self, task: Task):
        record = self.tasks.create(task)
        page = Page(
            id=f"pag_{task.id}",
            page_type="task",
            title=task.title,
            slug=slugify(task.title),
            path=str(self.pages_dir / "tasks" / f"{slugify(task.title)}.md"),
            entity_id=task.related_entity_id,
            domain=task.domain,
            template_name="task.md.j2",
            status="active",
            summary=task.description,
            hash=None,
            created_at=now_iso(),
            updated_at=now_iso(),
            indexed_at=None,
        )
        self.pages.upsert(page)
        self.search.upsert("task", task.id, task.title, task.description or "", task.description or "", task.domain)
        self.conn.commit()
        return record
