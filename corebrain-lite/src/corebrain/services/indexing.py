from __future__ import annotations

from pathlib import Path
from corebrain.config import load_config
from corebrain.db import connect
from corebrain.repositories import SearchRepository
from corebrain.utils.files import ensure_workspace


def search(query: str, limit: int = 20):
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    conn = connect(cfg.sqlite_path)
    try:
        repo = SearchRepository(conn)
        return repo.search(query, limit=limit)
    finally:
        conn.close()


def reindex_all():
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    conn = connect(cfg.sqlite_path)
    try:
        # Cheap rebuild: clear and reinsert from pages
        conn.execute("DELETE FROM search_index")
        pages = conn.execute("SELECT * FROM pages").fetchall()
        for page in pages:
            path = Path(page["path"])
            body = path.read_text(encoding="utf-8") if path.exists() else ""
            conn.execute(
                "INSERT INTO search_index (rowid, target_type, target_id, title, summary, body, tags) VALUES ((SELECT IFNULL(MAX(rowid), 0)+1 FROM search_index), ?, ?, ?, ?, ?, ?)",
                (page["page_type"], page["entity_id"] or page["id"], page["title"], page["summary"] or "", body, page["domain"] or "core"),
            )
        conn.commit()
    finally:
        conn.close()
