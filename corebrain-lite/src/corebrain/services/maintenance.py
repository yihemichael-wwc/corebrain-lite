from __future__ import annotations

from pathlib import Path
import sqlite3

from corebrain.runtime import open_brain_runtime
from corebrain.utils.markdown import read_text_file


def apply_sql_file(conn: sqlite3.Connection, path: Path) -> None:
    sql = read_text_file(path)
    if sql.strip():
        conn.executescript(sql)


def init_db(db_path: Path, migrations_dir: Path) -> None:
    from corebrain.db import connect

    conn = connect(db_path)
    try:
        for migration in sorted(migrations_dir.glob("*.sql")):
            apply_sql_file(conn, migration)
        conn.commit()
    finally:
        conn.close()


def load_default_workspace():
    with open_brain_runtime() as (cfg, _conn):
        init_db(cfg.sqlite_path, Path("migrations"))
        return cfg
