from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


SHANGHAI = ZoneInfo("Asia/Shanghai")


def _to_utc_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _seed_source(conn: sqlite3.Connection, source_id: int, source_key: str, source_name: str) -> None:
    conn.execute(
        """
        insert into news_sources
        (id, source_key, source_name, source_type, source_tier, region, access_mode, enabled, source_url, config_json)
        values (?, ?, ?, 'rss', 'media', 'domestic', 'public', 1, ?, '{}')
        """,
        (source_id, source_key, source_name, f"https://example.com/{source_key}"),
    )


def _seed_cluster(
    conn: sqlite3.Connection,
    cluster_id: int,
    title: str,
    *,
    level: str,
    highlight_reason: str,
    first_seen_at: datetime,
    last_seen_at: datetime,
) -> None:
    conn.execute(
        """
        insert into news_clusters
        (id, cluster_key, representative_title, importance_level, highlight_reason, first_seen_at, last_seen_at, source_count, item_count, last_pushed_at)
        values (?, ?, ?, ?, ?, ?, ?, 1, 1, ?)
        """,
        (
            cluster_id,
            f"cluster-{cluster_id}",
            title,
            level,
            highlight_reason,
            _to_utc_iso(first_seen_at),
            _to_utc_iso(last_seen_at),
            _to_utc_iso(last_seen_at),
        ),
    )


def _seed_item(
    conn: sqlite3.Connection,
    item_id: int,
    cluster_id: int,
    source_id: int,
    title: str,
    *,
    summary: str = "",
    content: str = "",
    fetched_at: datetime,
    url: str | None = None,
) -> None:
    conn.execute(
        """
        insert into news_items
        (id, source_id, external_id, url, title, summary, content, published_at, fetched_at, canonical_hash, similarity_key, importance_level, push_status, raw_payload_json)
        values (?, ?, '', ?, ?, ?, ?, ?, ?, ?, ?, 'important', 'sent', '{}')
        """,
        (
            item_id,
            source_id,
            url or f"https://example.com/news/{item_id}",
            title,
            summary,
            content,
            _to_utc_iso(fetched_at),
            _to_utc_iso(fetched_at),
            f"hash-{item_id}",
            title,
        ),
    )
    conn.execute(
        """
        insert into news_item_cluster_links
        (item_id, cluster_id, match_type, created_at)
        values (?, ?, 'new', ?)
        """,
        (item_id, cluster_id, _to_utc_iso(fetched_at)),
    )


def _seed_push(
    conn: sqlite3.Connection,
    cluster_id: int,
    pushed_at: datetime,
    *,
    level: str,
    reason: str,
    status: str = "sent",
) -> None:
    conn.execute(
        """
        insert into news_push_events
        (cluster_id, pushed_at, importance_level, push_reason, push_status, payload_snapshot)
        values (?, ?, ?, ?, ?, '{}')
        """,
        (cluster_id, _to_utc_iso(pushed_at), level, reason, status),
    )


def _seed_recommendation(
    conn: sqlite3.Connection,
    trade_date: str,
    stock_code: str,
    stock_name: str,
    *,
    final_action: str = "买入",
    priority_rank: int = 1,
    total_score: float = 90.0,
    triggered_strategy_count: int = 2,
) -> None:
    conn.execute(
        """
        insert into daily_merged_recommendations
        (trade_date, stock_code, final_action, total_score, merge_reason, risk_level, priority_rank, triggered_strategy_count)
        values (?, ?, ?, ?, '测试原因', 'medium', ?, ?)
        """,
        (trade_date, stock_code, final_action, total_score, priority_rank, triggered_strategy_count),
    )
    conn.execute(
        """
        insert into daily_strategy_signals
        (trade_date, stock_code, stock_name, strategy_id, raw_action, reason_score, reason_text, chart_payload_path, features_json)
        values (?, ?, ?, 'demo_strategy', ?, ?, '测试触发', '', '{}')
        """,
        (trade_date, stock_code, stock_name, final_action, total_score),
    )


def test_pre_open_snapshot_only_includes_hits_before_cutoff(tmp_path: Path):
    from app.db.init_db import init_db
    from engine.news_radar.summary_queries import load_news_summary_snapshot

    db_path = tmp_path / "app.db"
    init_db(db_path)

    conn = sqlite3.connect(str(db_path))
    try:
        _seed_source(conn, 1, "wire-a", "快讯 A")
        early_hit = datetime(2026, 3, 25, 8, 10, tzinfo=SHANGHAI)
        later_hit = datetime(2026, 3, 25, 9, 10, tzinfo=SHANGHAI)
        _seed_cluster(
            conn,
            1,
            "平安银行收到监管问询",
            level="important",
            highlight_reason="matched_important_rules",
            first_seen_at=early_hit,
            last_seen_at=early_hit,
        )
        _seed_cluster(
            conn,
            2,
            "比亚迪发布重大事故说明",
            level="red",
            highlight_reason="matched_red_rules",
            first_seen_at=later_hit,
            last_seen_at=later_hit,
        )
        _seed_item(conn, 1, 1, 1, "平安银行收到监管问询", summary="平安银行被问询", fetched_at=early_hit)
        _seed_item(conn, 2, 2, 1, "比亚迪发布重大事故说明", summary="比亚迪午后更新", fetched_at=later_hit)
        _seed_push(conn, 1, early_hit, level="important", reason="first_push")
        _seed_push(conn, 2, later_hit, level="red", reason="first_push")
        _seed_recommendation(conn, "20260325", "000001.SZ", "平安银行", priority_rank=1, total_score=91.0)
        _seed_recommendation(conn, "20260325", "002594.SZ", "比亚迪", priority_rank=2, total_score=88.0)
        conn.commit()
    finally:
        conn.close()

    snapshot = load_news_summary_snapshot(
        db_path,
        summary_type="pre_open",
        now=datetime(2026, 3, 25, 8, 30, tzinfo=SHANGHAI),
    )

    assert snapshot.summary_date == "20260325"
    assert snapshot.event_count == 1
    assert snapshot.red_count == 0
    assert snapshot.important_count == 1
    assert snapshot.events[0].title == "平安银行收到监管问询"
    assert snapshot.events[0].core_stocks[0].stock_name == "平安银行"


def test_pre_open_snapshot_keeps_same_day_upgrade_for_existing_event(tmp_path: Path):
    from app.db.init_db import init_db
    from engine.news_radar.summary_queries import load_news_summary_snapshot

    db_path = tmp_path / "app.db"
    init_db(db_path)

    conn = sqlite3.connect(str(db_path))
    try:
        _seed_source(conn, 1, "wire-a", "快讯 A")
        yesterday_hit = datetime(2026, 3, 24, 20, 0, tzinfo=SHANGHAI)
        today_upgrade = datetime(2026, 3, 25, 8, 12, tzinfo=SHANGHAI)
        _seed_cluster(
            conn,
            1,
            "宁德时代回应供应链事故",
            level="red",
            highlight_reason="severity_upgrade",
            first_seen_at=yesterday_hit,
            last_seen_at=today_upgrade,
        )
        _seed_item(conn, 1, 1, 1, "宁德时代回应供应链事故", summary="宁德时代早间升级为标红", fetched_at=today_upgrade)
        _seed_push(conn, 1, yesterday_hit, level="important", reason="first_push")
        _seed_push(conn, 1, today_upgrade, level="red", reason="severity_upgrade")
        _seed_recommendation(conn, "20260325", "300750.SZ", "宁德时代", priority_rank=1, total_score=95.0)
        conn.commit()
    finally:
        conn.close()

    snapshot = load_news_summary_snapshot(
        db_path,
        summary_type="pre_open",
        now=datetime(2026, 3, 25, 8, 30, tzinfo=SHANGHAI),
    )

    assert snapshot.event_count == 1
    assert snapshot.red_count == 1
    event = snapshot.events[0]
    assert event.previous_level == "important"
    assert event.final_level == "red"
    assert event.latest_push_reason == "severity_upgrade"


def test_post_close_snapshot_collapses_multi_push_events_and_aggregates_stock_spotlight(tmp_path: Path):
    from app.db.init_db import init_db
    from engine.news_radar.summary_queries import load_news_summary_snapshot

    db_path = tmp_path / "app.db"
    init_db(db_path)

    conn = sqlite3.connect(str(db_path))
    try:
        _seed_source(conn, 1, "wire-a", "快讯 A")
        morning = datetime(2026, 3, 25, 10, 0, tzinfo=SHANGHAI)
        noon = datetime(2026, 3, 25, 12, 30, tzinfo=SHANGHAI)
        afternoon = datetime(2026, 3, 25, 14, 20, tzinfo=SHANGHAI)

        _seed_cluster(
            conn,
            1,
            "宁德时代产线事故持续发酵",
            level="red",
            highlight_reason="severity_upgrade",
            first_seen_at=morning,
            last_seen_at=noon,
        )
        _seed_item(conn, 1, 1, 1, "宁德时代产线事故持续发酵", summary="宁德时代午间再度回应", fetched_at=noon)
        _seed_push(conn, 1, morning, level="important", reason="first_push")
        _seed_push(conn, 1, noon, level="red", reason="severity_upgrade")

        _seed_cluster(
            conn,
            2,
            "宁德时代上游材料再被监管问询",
            level="important",
            highlight_reason="matched_important_rules",
            first_seen_at=afternoon,
            last_seen_at=afternoon,
        )
        _seed_item(conn, 2, 2, 1, "宁德时代上游材料再被监管问询", summary="监管进一步问询", fetched_at=afternoon)
        _seed_push(conn, 2, afternoon, level="important", reason="first_push")

        _seed_recommendation(conn, "20260325", "300750.SZ", "宁德时代", priority_rank=1, total_score=96.0)
        _seed_recommendation(conn, "20260325", "002594.SZ", "比亚迪", priority_rank=2, total_score=89.0)
        conn.commit()
    finally:
        conn.close()

    snapshot = load_news_summary_snapshot(
        db_path,
        summary_type="post_close",
        now=datetime(2026, 3, 25, 15, 30, tzinfo=SHANGHAI),
    )

    assert snapshot.event_count == 2
    assert snapshot.red_count == 1
    assert snapshot.important_count == 1
    assert snapshot.events[0].title == "宁德时代产线事故持续发酵"
    assert snapshot.events[0].window_push_count == 2
    assert snapshot.events[0].core_stocks[0].stock_name == "宁德时代"
    assert snapshot.stock_spotlight[0].stock_name == "宁德时代"
    assert snapshot.stock_spotlight[0].event_count == 2
