from __future__ import annotations

import sqlite3
from pathlib import Path

from app.db.base import make_engine
from app.db.models import Base


def _backfill_news_radar_columns(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        columns = {
            row[1] for row in conn.execute("pragma table_info(news_sources)").fetchall()
        }
        if "source_tier" not in columns:
            conn.execute(
                "alter table news_sources add column source_tier varchar(32) not null default 'media'"
            )
        if "region" not in columns:
            conn.execute(
                "alter table news_sources add column region varchar(32) not null default 'global'"
            )
        if "access_mode" not in columns:
            conn.execute(
                "alter table news_sources add column access_mode varchar(32) not null default 'public'"
            )
        conn.execute(
            """
            create unique index if not exists uq_news_summary_send_once
            on news_summary_sends (summary_type, summary_date)
            """
        )
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: str | Path) -> Path:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = make_engine(str(db_path))
    Base.metadata.create_all(engine)
    _backfill_news_radar_columns(db_path)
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
