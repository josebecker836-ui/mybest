from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo


SHANGHAI = ZoneInfo("Asia/Shanghai")


class FakeFeishuClient:
    def __init__(self, should_succeed: bool = True):
        self.should_succeed = should_succeed
        self.cards: list[dict[str, object]] = []

    def send_card(self, card: dict[str, object]) -> bool:
        self.cards.append(card)
        return self.should_succeed


def _settings(db_path: Path, webhook: str = "https://example.com/summary") -> SimpleNamespace:
    return SimpleNamespace(
        app_db_path=str(db_path),
        news_summary_feishu_webhook=webhook,
    )


def _seed_summary_event(conn: sqlite3.Connection, *, pushed_at: datetime, title: str = "宁德时代收到监管问询") -> None:
    conn.execute(
        """
        insert into news_sources
        (id, source_key, source_name, source_type, source_tier, region, access_mode, enabled, source_url, config_json)
        values (1, 'wire-a', '快讯A', 'rss', 'media', 'domestic', 'public', 1, 'https://example.com/source', '{}')
        """
    )
    conn.execute(
        """
        insert into news_clusters
        (id, cluster_key, representative_title, importance_level, highlight_reason, first_seen_at, last_seen_at, source_count, item_count, last_pushed_at)
        values (1, 'cluster-1', ?, 'important', 'matched_important_rules', ?, ?, 1, 1, ?)
        """,
        (title, pushed_at.isoformat(), pushed_at.isoformat(), pushed_at.isoformat()),
    )
    conn.execute(
        """
        insert into news_items
        (id, source_id, external_id, url, title, summary, content, published_at, fetched_at, canonical_hash, similarity_key, importance_level, push_status, raw_payload_json)
        values (1, 1, '', 'https://example.com/event/1', ?, '宁德时代跟进说明', '', ?, ?, 'hash-1', 'cluster-1', 'important', 'sent', '{}')
        """,
        (title, pushed_at.isoformat(), pushed_at.isoformat()),
    )
    conn.execute(
        """
        insert into news_item_cluster_links
        (item_id, cluster_id, match_type, created_at)
        values (1, 1, 'new', ?)
        """,
        (pushed_at.isoformat(),),
    )
    conn.execute(
        """
        insert into news_push_events
        (cluster_id, pushed_at, importance_level, push_reason, push_status, payload_snapshot)
        values (1, ?, 'important', 'first_push', 'sent', '{}')
        """,
        (pushed_at.isoformat(),),
    )
    conn.execute(
        """
        insert into daily_merged_recommendations
        (trade_date, stock_code, final_action, total_score, merge_reason, risk_level, priority_rank, triggered_strategy_count)
        values ('20260325', '300750.SZ', '买入', 96, '测试原因', 'medium', 1, 3)
        """
    )
    conn.execute(
        """
        insert into daily_strategy_signals
        (trade_date, stock_code, stock_name, strategy_id, raw_action, reason_score, reason_text, chart_payload_path, features_json)
        values ('20260325', '300750.SZ', '宁德时代', 'demo_strategy', '买入', 96, '测试触发', '', '{}')
        """
    )


def test_run_news_summary_marks_skipped_when_no_qualifying_events(tmp_path: Path):
    from app.db.init_db import init_db
    from engine.news_radar.summary_service import run_news_summary

    db_path = tmp_path / "app.db"
    init_db(db_path)
    fake_feishu = FakeFeishuClient()

    result = run_news_summary(
        _settings(db_path),
        summary_type="pre_open",
        now=datetime(2026, 3, 25, 8, 30, tzinfo=SHANGHAI),
        feishu_client=fake_feishu,
    )

    assert result["status"] == "skipped"
    assert result["event_count"] == 0
    assert fake_feishu.cards == []

    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute(
            "select status, event_count from news_summary_sends where summary_type = 'pre_open' and summary_date = '20260325'"
        ).fetchone()
    finally:
        conn.close()

    assert row == ("skipped", 0)


def test_run_news_summary_sends_card_and_records_success(tmp_path: Path):
    from app.db.init_db import init_db
    from engine.news_radar.summary_service import run_news_summary

    db_path = tmp_path / "app.db"
    init_db(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        _seed_summary_event(conn, pushed_at=datetime(2026, 3, 25, 14, 20, tzinfo=SHANGHAI))
        conn.commit()
    finally:
        conn.close()
    fake_feishu = FakeFeishuClient(should_succeed=True)

    result = run_news_summary(
        _settings(db_path),
        summary_type="post_close",
        now=datetime(2026, 3, 25, 15, 30, tzinfo=SHANGHAI),
        feishu_client=fake_feishu,
    )

    assert result["status"] == "sent"
    assert result["event_count"] == 1
    assert len(fake_feishu.cards) == 1
    assert fake_feishu.cards[0]["msg_type"] == "interactive"

    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute(
            """
            select status, event_count, important_count, red_count
            from news_summary_sends
            where summary_type = 'post_close' and summary_date = '20260325'
            """
        ).fetchone()
    finally:
        conn.close()

    assert row == ("sent", 1, 1, 0)


def test_run_news_summary_does_not_resend_when_same_summary_already_sent(tmp_path: Path):
    from app.db.init_db import init_db
    from engine.news_radar.summary_service import run_news_summary

    db_path = tmp_path / "app.db"
    init_db(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        _seed_summary_event(conn, pushed_at=datetime(2026, 3, 25, 14, 20, tzinfo=SHANGHAI))
        conn.commit()
    finally:
        conn.close()
    fake_feishu = FakeFeishuClient(should_succeed=True)

    first = run_news_summary(
        _settings(db_path),
        summary_type="post_close",
        now=datetime(2026, 3, 25, 15, 30, tzinfo=SHANGHAI),
        feishu_client=fake_feishu,
    )
    second = run_news_summary(
        _settings(db_path),
        summary_type="post_close",
        now=datetime(2026, 3, 25, 15, 31, tzinfo=SHANGHAI),
        feishu_client=fake_feishu,
    )

    assert first["status"] == "sent"
    assert second["status"] == "already_sent"
    assert len(fake_feishu.cards) == 1
