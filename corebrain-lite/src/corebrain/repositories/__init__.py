from __future__ import annotations

from pathlib import Path
import sqlite3

from corebrain.utils.jsonx import dumps
from corebrain.utils.time import now_iso


def _row_to_dict(row):
    return dict(row) if row is not None else None


class EntityRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def upsert(self, entity):
        existing = self.get_by_id(entity.id)
        if existing:
            self.conn.execute(
                """
                UPDATE entities
                SET canonical_name=?, entity_type=?, domain=?, subtype=?, status=?, summary=?, description=?, confidence=?, metadata_json=?, primary_page_path=?, updated_at=?, last_seen_at=?
                WHERE id=?
                """,
                (
                    entity.canonical_name, entity.entity_type, entity.domain, entity.subtype,
                    entity.status, entity.summary, entity.description, entity.confidence,
                    dumps(entity.metadata_json), entity.primary_page_path, now_iso(), now_iso(), entity.id,
                ),
            )
        else:
            ts = now_iso()
            self.conn.execute(
                """
                INSERT INTO entities (id, canonical_name, entity_type, domain, subtype, status, summary, description, confidence, metadata_json, primary_page_path, created_at, updated_at, last_seen_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entity.id, entity.canonical_name, entity.entity_type, entity.domain, entity.subtype,
                    entity.status, entity.summary, entity.description, entity.confidence,
                    dumps(entity.metadata_json), entity.primary_page_path, ts, ts, ts,
                ),
            )
        return self.get_by_id(entity.id)

    def merge_into(self, source_entity_id: str, target_entity_id: str, alias: str | None = None):
        now = now_iso()
        source = self.get_by_id(source_entity_id)
        target = self.get_by_id(target_entity_id)
        if not source or not target:
            return None
        before_link_count = self.conn.execute(
            "SELECT COUNT(*) FROM entity_links WHERE from_entity_id=? OR to_entity_id=?",
            (source_entity_id, source_entity_id),
        ).fetchone()[0]
        before_timeline_count = self.conn.execute(
            "SELECT COUNT(*) FROM timeline_events WHERE entity_id=? OR related_entity_id=?",
            (source_entity_id, source_entity_id),
        ).fetchone()[0]
        before_task_count = self.conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE owner_entity_id=? OR related_entity_id=?",
            (source_entity_id, source_entity_id),
        ).fetchone()[0]
        before_page_count = self.conn.execute(
            "SELECT COUNT(*) FROM pages WHERE entity_id=?",
            (source_entity_id,),
        ).fetchone()[0]
        self.conn.execute(
            "UPDATE entities SET status='archived', archived_at=?, updated_at=? WHERE id=?",
            (now, now, source_entity_id),
        )
        alias_name = alias or source.get("canonical_name") or source_entity_id
        alias_id = f"alias_{source_entity_id}_{target_entity_id}"
        existing_alias = self.conn.execute("SELECT id FROM entity_aliases WHERE entity_id=? AND alias=? COLLATE NOCASE", (target_entity_id, alias_name)).fetchone()
        if not existing_alias:
            self.conn.execute(
                "INSERT INTO entity_aliases (id, entity_id, alias, alias_type, source_id, confidence, created_at) VALUES (?, ?, ?, 'merge', ?, ?, ?)",
                (alias_id, target_entity_id, alias_name, source_entity_id, source.get("confidence") or 0.7, now),
            )
        self.conn.execute("UPDATE entity_links SET from_entity_id=? WHERE from_entity_id=?", (target_entity_id, source_entity_id))
        self.conn.execute("UPDATE entity_links SET to_entity_id=? WHERE to_entity_id=?", (target_entity_id, source_entity_id))
        self.conn.execute("UPDATE timeline_events SET entity_id=?, related_entity_id=COALESCE(related_entity_id, ?) WHERE entity_id=? OR related_entity_id=?", (target_entity_id, source_entity_id, source_entity_id, source_entity_id))
        self.conn.execute("UPDATE tasks SET owner_entity_id=COALESCE(owner_entity_id, ?), related_entity_id=COALESCE(related_entity_id, ?) WHERE owner_entity_id=? OR related_entity_id=?", (target_entity_id, target_entity_id, source_entity_id, source_entity_id))
        self.conn.execute("UPDATE pages SET entity_id=?, status='archived', updated_at=? WHERE entity_id=?", (target_entity_id, now, source_entity_id))
        self.conn.commit()
        after_link_count = self.conn.execute(
            "SELECT COUNT(*) FROM entity_links WHERE from_entity_id=? OR to_entity_id=?",
            (target_entity_id, target_entity_id),
        ).fetchone()[0]
        after_timeline_count = self.conn.execute(
            "SELECT COUNT(*) FROM timeline_events WHERE entity_id=? OR related_entity_id=?",
            (target_entity_id, target_entity_id),
        ).fetchone()[0]
        after_task_count = self.conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE owner_entity_id=? OR related_entity_id=?",
            (target_entity_id, target_entity_id),
        ).fetchone()[0]
        after_page_count = self.conn.execute(
            "SELECT COUNT(*) FROM pages WHERE entity_id=?",
            (target_entity_id,),
        ).fetchone()[0]
        return {
            "source_entity": source_entity_id,
            "target_entity": target_entity_id,
            "alias": alias_name,
            "relinked_links": max(after_link_count - before_link_count, 0),
            "relinked_timeline_events": max(after_timeline_count - before_timeline_count, 0),
            "relinked_tasks": max(after_task_count - before_task_count, 0),
            "relinked_pages": max(after_page_count - before_page_count, 0),
        }

    def get_by_id(self, entity_id: str):
        row = self.conn.execute("SELECT * FROM entities WHERE id=?", (entity_id,)).fetchone()
        return _row_to_dict(row)

    def get_by_name(self, canonical_name: str):
        row = self.conn.execute(
            "SELECT * FROM entities WHERE canonical_name=? COLLATE NOCASE",
            (canonical_name,),
        ).fetchone()
        return _row_to_dict(row)

    def list(self, entity_type: str | None = None, domain: str | None = None, status: str | None = None):
        q = "SELECT * FROM entities WHERE 1=1"
        params = []
        if entity_type:
            q += " AND entity_type=?"
            params.append(entity_type)
        if domain:
            q += " AND domain=?"
            params.append(domain)
        if status:
            q += " AND status=?"
            params.append(status)
        q += " ORDER BY updated_at DESC"
        return [dict(r) for r in self.conn.execute(q, params).fetchall()]


class SourceRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def add(self, source):
        ts = now_iso()
        existing = self.get_by_id(source.id)
        if existing:
            self.conn.execute(
                """
                UPDATE sources
                SET source_type=?, title=?, url=?, platform=?, author=?, external_ref=?, captured_at=?, imported_at=?, content_hash=?, raw_path=?, normalized_path=?, metadata_json=?
                WHERE id=?
                """,
                (
                    source.source_type, source.title, source.url, source.platform, source.author,
                    source.external_ref, source.captured_at, source.imported_at or existing.get("imported_at") or ts,
                    source.content_hash, source.raw_path, source.normalized_path, dumps(source.metadata_json), source.id,
                ),
            )
        else:
            self.conn.execute(
                """
                INSERT INTO sources (id, source_type, title, url, platform, author, external_ref, captured_at, imported_at, content_hash, raw_path, normalized_path, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source.id, source.source_type, source.title, source.url, source.platform, source.author,
                    source.external_ref, source.captured_at, source.imported_at or ts, source.content_hash,
                    source.raw_path, source.normalized_path, dumps(source.metadata_json),
                ),
            )
        return self.get_by_id(source.id)

    def get_by_id(self, source_id: str):
        row = self.conn.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
        return _row_to_dict(row)

    def list(self, source_type: str | None = None, platform: str | None = None):
        q = "SELECT * FROM sources WHERE 1=1"
        params = []
        if source_type:
            q += " AND source_type=?"
            params.append(source_type)
        if platform:
            q += " AND platform=?"
            params.append(platform)
        q += " ORDER BY COALESCE(imported_at, captured_at) DESC, id DESC"
        return [dict(r) for r in self.conn.execute(q, params).fetchall()]

    def find_by_hash(self, content_hash: str):
        row = self.conn.execute("SELECT * FROM sources WHERE content_hash=?", (content_hash,)).fetchone()
        return _row_to_dict(row)


class LinkRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def add(self, link):
        ts = now_iso()
        self.conn.execute(
            """
            INSERT INTO entity_links (id, from_entity_id, relation_type, to_entity_id, directionality, weight, confidence, source_id, valid_from, valid_to, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                link.id, link.from_entity_id, link.relation_type, link.to_entity_id, link.directionality,
                link.weight, link.confidence, link.source_id, link.valid_from, link.valid_to, ts, ts,
            ),
        )
        return self.get_by_id(link.id)

    def get_by_id(self, link_id: str):
        row = self.conn.execute("SELECT * FROM entity_links WHERE id=?", (link_id,)).fetchone()
        return _row_to_dict(row)

    def list_for_entity(self, entity_id: str):
        rows = self.conn.execute(
            "SELECT * FROM entity_links WHERE from_entity_id=? OR to_entity_id=? ORDER BY created_at DESC",
            (entity_id, entity_id),
        ).fetchall()
        return [dict(r) for r in rows]


class TimelineRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def add(self, event):
        ts = now_iso()
        self.conn.execute(
            """
            INSERT INTO timeline_events (id, entity_id, event_type, event_time, title, description, source_id, page_id, related_entity_id, task_id, importance, confidence, metadata_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.id, event.entity_id, event.event_type, event.event_time, event.title, event.description,
                event.source_id, event.page_id, event.related_entity_id, event.task_id, event.importance,
                event.confidence, dumps(event.metadata_json), ts,
            ),
        )
        return self.get_by_id(event.id)

    def get_by_id(self, event_id: str):
        row = self.conn.execute("SELECT * FROM timeline_events WHERE id=?", (event_id,)).fetchone()
        return _row_to_dict(row)

    def list_for_entity(self, entity_id: str):
        rows = self.conn.execute(
            "SELECT * FROM timeline_events WHERE entity_id=? ORDER BY event_time DESC",
            (entity_id,),
        ).fetchall()
        return [dict(r) for r in rows]


class PageRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def upsert(self, page):
        existing = self.get_by_id(page.id)
        ts = now_iso()
        if existing:
            self.conn.execute(
                """
                UPDATE pages
                SET page_type=?, title=?, slug=?, path=?, entity_id=?, domain=?, template_name=?, status=?, summary=?, hash=?, updated_at=?, indexed_at=?
                WHERE id=?
                """,
                (page.page_type, page.title, page.slug, page.path, page.entity_id, page.domain, page.template_name, page.status, page.summary, page.hash, ts, page.indexed_at, page.id),
            )
        else:
            self.conn.execute(
                """
                INSERT INTO pages (id, page_type, title, slug, path, entity_id, domain, template_name, status, summary, hash, created_at, updated_at, indexed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (page.id, page.page_type, page.title, page.slug, page.path, page.entity_id, page.domain, page.template_name, page.status, page.summary, page.hash, ts, ts, page.indexed_at),
            )
        return self.get_by_id(page.id)

    def get_by_id(self, page_id: str):
        row = self.conn.execute("SELECT * FROM pages WHERE id=?", (page_id,)).fetchone()
        return _row_to_dict(row)

    def get_by_entity(self, entity_id: str):
        row = self.conn.execute("SELECT * FROM pages WHERE entity_id=?", (entity_id,)).fetchone()
        return _row_to_dict(row)


class TaskRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def create(self, task):
        ts = now_iso()
        self.conn.execute(
            """
            INSERT INTO tasks (id, title, description, task_type, status, priority, domain, owner_entity_id, related_entity_id, source_id, conversation_id, due_at, scheduled_at, completed_at, result_summary, metadata_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task.id, task.title, task.description, task.task_type, task.status, task.priority, task.domain,
                task.owner_entity_id, task.related_entity_id, task.source_id, task.conversation_id, task.due_at,
                task.scheduled_at, task.completed_at, task.result_summary, dumps(task.metadata_json), ts, ts,
            ),
        )
        return self.get_by_id(task.id)

    def get_by_id(self, task_id: str):
        row = self.conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return _row_to_dict(row)

    def list(self, status: str | None = None):
        q = "SELECT * FROM tasks WHERE 1=1"
        params = []
        if status:
            q += " AND status=?"
            params.append(status)
        q += " ORDER BY priority ASC, created_at DESC"
        return [dict(r) for r in self.conn.execute(q, params).fetchall()]


class SearchRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def upsert(self, target_type: str, target_id: str, title: str, summary: str = "", body: str = "", tags: str = ""):
        row = self.conn.execute(
            "SELECT rowid FROM search_index WHERE target_type=? AND target_id=?",
            (target_type, target_id),
        ).fetchone()
        if row:
            self.conn.execute(
                "DELETE FROM search_index WHERE target_type=? AND target_id=?",
                (target_type, target_id),
            )
        self.conn.execute(
            "INSERT INTO search_index (target_type, target_id, title, summary, body, tags) VALUES (?, ?, ?, ?, ?, ?)",
            (target_type, target_id, title, summary, body, tags),
        )

    def _expand_query(self, query: str) -> str:
        parts = [part.strip() for part in query.replace("/", " ").replace("-", " ").split() if part.strip()]
        if not parts:
            return query
        if len(parts) == 1:
            return f'"{parts[0]}" OR {parts[0]}*'
        phrases = [f'"{query.strip()}"']
        phrases.extend(f'"{part}"' for part in parts)
        prefixes = [f"{part}*" for part in parts if len(part) >= 3]
        return " OR ".join(dict.fromkeys(phrases + prefixes))

    def search(self, query: str, limit: int = 20, type_order: list[str] | None = None):
        expanded_query = self._expand_query(query)
        order = [str(item).strip() for item in (type_order or ["entity", "source", "task", "other"]) if str(item).strip()]
        seen: set[str] = set()
        normalized_order: list[str] = []
        for item in [*order, "entity", "source", "task", "other"]:
            if item not in seen:
                seen.add(item)
                normalized_order.append(item)
        type_case = "CASE si.target_type\n" + "\n".join(
            f"                WHEN '{item}' THEN {idx}" for idx, item in enumerate(normalized_order)
        ) + f"\n                ELSE {len(normalized_order)}\n              END"
        rows = self.conn.execute(
            f"""
            SELECT
              si.target_type,
              si.target_id,
              si.title,
              si.summary,
              si.body,
              COALESCE(
                CASE
                  WHEN si.target_type = 'entity' THEN p.path
                  WHEN si.target_type = 'task' THEN p.path
                  WHEN si.target_type = 'source' THEN p.path
                  ELSE p.path
                END,
                ''
              ) AS page_path,
              COALESCE(p.updated_at, p.created_at, '') AS page_updated_at,
              CASE
                WHEN si.target_type = 'entity' THEN 'knowledge'
                WHEN si.target_type = 'source' THEN 'evidence'
                WHEN si.target_type = 'task' THEN 'action'
                ELSE 'other'
              END AS result_group,
              bm25(search_index) AS search_score
            FROM search_index si
            LEFT JOIN pages p
              ON (si.target_type = 'entity' AND p.page_type = 'entity' AND p.entity_id = si.target_id)
              OR (si.target_type = 'task' AND p.page_type = 'task' AND p.id = 'pag_' || si.target_id)
              OR (si.target_type = 'source' AND p.page_type = 'source' AND p.id = 'src_' || si.target_id)
            WHERE search_index MATCH ?
            ORDER BY
              bm25(search_index) ASC,
              COALESCE(p.updated_at, p.created_at, '') DESC,
              {type_case},
              length(si.title) ASC,
              si.title COLLATE NOCASE ASC
            LIMIT ?
            """,
            (expanded_query, limit),
        ).fetchall()
        return [dict(r) for r in rows]
