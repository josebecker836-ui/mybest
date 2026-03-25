from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def _build_source(**overrides):
    from engine.news_radar.types import NewsSource

    payload = {
        "source_key": "csrc-news",
        "source_name": "CSRC",
        "source_type": "html",
        "enabled": True,
        "url": "https://www.csrc.gov.cn",
        "source_tier": "official",
        "region": "domestic",
        "access_mode": "public",
    }
    payload.update(overrides)
    return NewsSource(**payload)


def test_ensure_source_persists_source_metadata(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository

    repo = NewsRadarRepository(tmp_path / "app.db")

    source_id = repo.ensure_source(_build_source())
    row = repo.get_source(source_id)

    assert row["source_tier"] == "official"
    assert row["region"] == "domestic"
    assert row["access_mode"] == "public"


def test_record_source_run_keeps_nonfatal_failure_reason(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository

    repo = NewsRadarRepository(tmp_path / "app.db")
    run_id = repo.start_run(datetime(2026, 3, 25, 10, 0, tzinfo=timezone.utc))
    source_id = repo.ensure_source(
        _build_source(
            source_key="tushare-news",
            source_name="Tushare News",
            source_type="json",
            url="https://api.tushare.pro",
            source_tier="aggregated",
            access_mode="authenticated",
        )
    )

    repo.record_source_run(
        run_id,
        source_id,
        "not_configured",
        fetched_count=0,
        error_message="missing TUSHARE_TOKEN",
    )

    row = repo.list_run_sources(run_id)[0]

    assert row["fetch_status"] == "not_configured"
    assert "TUSHARE_TOKEN" in row["error_message"]


def test_record_source_run_defaults_created_at_when_omitted(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository

    repo = NewsRadarRepository(tmp_path / "app.db")
    run_id = repo.start_run(datetime(2026, 3, 25, 10, 0, tzinfo=timezone.utc))
    source_id = repo.ensure_source(_build_source())

    repo.record_source_run(run_id, source_id, "success", fetched_count=1)

    row = repo.list_run_sources(run_id)[0]

    assert row["created_at"]
    assert datetime.fromisoformat(row["created_at"])


def test_init_db_backfills_news_source_metadata_columns_for_existing_sqlite(tmp_path: Path):
    from app.db.init_db import init_db

    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            create table news_sources (
                id integer primary key,
                source_key varchar(128) unique,
                source_name varchar(255),
                source_type varchar(32),
                enabled boolean,
                source_url text,
                config_json text
            )
            """
        )
        conn.execute(
            """
            insert into news_sources (source_key, source_name, source_type, enabled, source_url, config_json)
            values (?, ?, ?, ?, ?, ?)
            """,
            (
                "legacy-rss",
                "Legacy RSS",
                "rss",
                1,
                "https://example.com/rss.xml",
                "{}",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    init_db(db_path)

    conn = sqlite3.connect(str(db_path))
    try:
        columns = {row[1] for row in conn.execute("pragma table_info(news_sources)").fetchall()}
        row = conn.execute(
            "select source_key, source_tier, region, access_mode from news_sources"
        ).fetchone()
    finally:
        conn.close()

    assert {"source_tier", "region", "access_mode"} <= columns
    assert row == ("legacy-rss", "media", "global", "public")


def test_init_db_applies_db_defaults_for_news_source_metadata_on_new_sqlite(tmp_path: Path):
    from app.db.init_db import init_db

    db_path = tmp_path / "fresh.db"
    init_db(db_path)

    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            insert into news_sources
            (source_key, source_name, source_type, enabled, source_url, config_json)
            values (?, ?, ?, ?, ?, ?)
            """,
            (
                "fresh-rss",
                "Fresh RSS",
                "rss",
                1,
                "https://example.com/fresh.xml",
                "{}",
            ),
        )
        conn.commit()
        row = conn.execute(
            "select source_tier, region, access_mode from news_sources where source_key = ?",
            ("fresh-rss",),
        ).fetchone()
    finally:
        conn.close()

    assert row == ("media", "global", "public")
