from __future__ import annotations

from pathlib import Path
import sqlite3

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.utils.files import ensure_workspace


def apply_sql_file(conn: sqlite3.Connection, path: Path) -> None:
    sql = path.read_text(encoding="utf-8")
    if sql.strip():
        conn.executescript(sql)


def init_db(db_path: Path, migrations_dir: Path) -> None:
    conn = connect(db_path)
    try:
        for migration in sorted(migrations_dir.glob("*.sql")):
            apply_sql_file(conn, migration)
        conn.commit()
    finally:
        conn.close()


def load_default_workspace():
    cfg = load_config()
    ensure_workspace(cfg.workspace)
    init_db(cfg.sqlite_path, Path("migrations"))
    return cfg
