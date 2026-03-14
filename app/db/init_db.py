from __future__ import annotations

import sqlite3
from pathlib import Path

from app.db.base import make_engine
from app.db.models import Base


def init_db(db_path: str | Path) -> Path:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = make_engine(str(db_path))
    Base.metadata.create_all(engine)
    return db_path


def read_table_names(db_path: str | Path) -> list[str]:
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        rows = cur.execute(
            "select name from sqlite_master where type='table' order by name"
        ).fetchall()
        return [row[0] for row in rows]
    finally:
        conn.close()
