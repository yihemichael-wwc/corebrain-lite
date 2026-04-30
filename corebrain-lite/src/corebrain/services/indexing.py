from __future__ import annotations

from pathlib import Path

from corebrain.repositories import SearchRepository
from corebrain.runtime import open_runtime
from corebrain.utils.markdown import build_summary_preview, read_text_file


def search(query: str, limit: int = 20):
    with open_runtime() as (cfg, conn):
        repo = SearchRepository(conn)
        return repo.search(query, limit=limit, type_order=cfg.search_result_type_order)


def reindex_all():
    with open_runtime() as (_cfg, conn):
        # Cheap rebuild: clear and reinsert from pages
        conn.execute("DELETE FROM search_index")
        pages = conn.execute("SELECT * FROM pages").fetchall()
        for page in pages:
            path = Path(page["path"])
            body = read_text_file(path)
            summary = page["summary"] or build_summary_preview(body)
            conn.execute(
                "INSERT INTO search_index (rowid, target_type, target_id, title, summary, body, tags) VALUES ((SELECT IFNULL(MAX(rowid), 0)+1 FROM search_index), ?, ?, ?, ?, ?, ?)",
                (page["page_type"], page["entity_id"] or page["id"], page["title"], summary, body, page["domain"] or "core"),
            )
        conn.commit()
