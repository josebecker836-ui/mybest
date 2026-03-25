from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient


def _seed_app_db(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            insert into daily_merged_recommendations
            (trade_date, stock_code, final_action, total_score, merge_reason, risk_level, priority_rank, triggered_strategy_count)
            values ('20260313', '000001.SZ', '买入', 88.5, '测试原因', 'medium', 1, 2)
            """
        )
        conn.execute(
            """
            insert into daily_strategy_signals
            (trade_date, stock_code, stock_name, strategy_id, raw_action, reason_score, reason_text, chart_payload_path, features_json)
            values ('20260313', '000001.SZ', '平安银行', 'buy_break_20__sell_close_atr', '买入', 88.5, '测试触发', '', '{}')
            """
        )
        conn.commit()
    finally:
        conn.close()


def _seed_news_radar(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            insert into news_sources
            (id, source_key, source_name, source_type, source_tier, region, access_mode, enabled, source_url, config_json)
            values
            (1, 'csrc-news', '证监会', 'html', 'official', 'domestic', 'public', 1, 'https://example.com/csrc', '{}'),
            (2, 'tushare-news', 'Tushare 新闻快讯', 'json', 'aggregated', 'domestic', 'authenticated', 1, 'https://api.tushare.pro', '{\"provider\":\"tushare\",\"interface\":\"news\"}'),
            (3, 'sec-rss', 'SEC RSS', 'rss', 'official', 'global', 'public', 1, 'https://example.com/sec.xml', '{}')
            """
        )
        conn.execute(
            """
            insert into news_clusters
            (id, cluster_key, representative_title, importance_level, highlight_reason, first_seen_at, last_seen_at, source_count, item_count, last_pushed_at)
            values
            (1, 'cluster-1', '监管处罚导致停牌', 'red', 'severity_upgrade', '2026-03-25T10:00:00+00:00', '2026-03-25T10:06:00+00:00', 2, 2, '2026-03-25T10:06:00+00:00'),
            (2, 'cluster-2', 'SEC发布调查通告', 'important', 'matched_important_rules', '2026-03-25T09:40:00+00:00', '2026-03-25T09:45:00+00:00', 1, 1, '2026-03-25T09:45:00+00:00')
            """
        )
        conn.execute(
            """
            insert into news_items
            (id, source_id, external_id, url, title, summary, content, published_at, fetched_at, canonical_hash, similarity_key, importance_level, push_status, raw_payload_json)
            values
            (1, 1, '', 'https://example.com/news/1', '监管处罚导致停牌', '证监会正式公告确认停牌。', '', '2026-03-25T10:00:00+00:00', '2026-03-25T10:01:00+00:00', 'hash-1', '监管处罚导致停牌', 'red', 'sent', '{}'),
            (2, 2, '', 'https://example.com/news/2', '监管处罚导致停牌-进展', 'Tushare 快讯跟进。', '', '2026-03-25T10:05:00+00:00', '2026-03-25T10:06:00+00:00', 'hash-2', '监管处罚导致停牌', 'red', 'sent', '{}'),
            (3, 3, '', 'https://example.com/news/3', 'SEC发布调查通告', '美国监管机构发布后续调查。', '', '2026-03-25T09:42:00+00:00', '2026-03-25T09:45:00+00:00', 'hash-3', 'sec发布调查通告', 'important', 'sent', '{}')
            """
        )
        conn.execute(
            """
            insert into news_item_cluster_links
            (item_id, cluster_id, match_type, created_at)
            values
            (1, 1, 'new', '2026-03-25T10:01:00+00:00'),
            (2, 1, 'similar', '2026-03-25T10:06:00+00:00'),
            (3, 2, 'new', '2026-03-25T09:45:00+00:00')
            """
        )
        conn.execute(
            """
            insert into news_push_events
            (cluster_id, pushed_at, importance_level, push_reason, push_status, payload_snapshot)
            values
            (1, '2026-03-25T10:06:00+00:00', 'red', 'severity_upgrade', 'sent', '{}'),
            (2, '2026-03-25T09:45:00+00:00', 'important', 'matched_important_rules', 'sent', '{}')
            """
        )
        conn.execute(
            """
            insert into news_fetch_runs
            (id, started_at, completed_at, run_status, fetched_source_count, new_item_count, new_cluster_count, push_count, error_count)
            values
            (1, '2026-03-25T10:00:00+00:00', '2026-03-25T10:06:00+00:00', 'partial_success', 2, 3, 2, 2, 1)
            """
        )
        conn.execute(
            """
            insert into news_fetch_run_sources
            (run_id, source_id, fetch_status, fetched_count, error_message, created_at)
            values
            (1, 1, 'success', 1, '', '2026-03-25T10:01:00+00:00'),
            (1, 2, 'permission_denied', 0, '2014: token permission denied', '2026-03-25T10:05:00+00:00'),
            (1, 3, 'success', 1, '', '2026-03-25T10:06:00+00:00')
            """
        )
        conn.commit()
    finally:
        conn.close()


def _seed_news_summary_sends(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            insert into news_summary_sends
            (summary_type, summary_date, status, event_count, red_count, important_count, sent_at, payload_snapshot, error_message)
            values
            ('pre_open', '2026-03-25', 'sent', 2, 1, 1, '2026-03-25T08:30:00+08:00', '{}', ''),
            ('post_close', '2026-03-25', 'failed', 1, 1, 0, '2026-03-25T15:30:00+08:00', '{}', 'timeout'),
            ('pre_open', '2026-03-24', 'skipped', 0, 0, 0, null, '{}', '')
            """
        )
        conn.commit()
    finally:
        conn.close()


def _route_settings(
    db_path: Path,
    *,
    tushare_token: str = "demo-token",
    tushare_news_enabled: bool = True,
):
    return type(
        "S",
        (),
        {
            "app_db_path": str(db_path),
            "tushare_token": tushare_token,
            "tushare_news_enabled": tushare_news_enabled,
        },
    )()


def test_dashboard_page_renders_latest_recommendations(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app
    import app.web.routes as routes

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    monkeypatch.setattr(routes, "load_settings", lambda: _route_settings(db_path))

    client = TestClient(create_app())
    response = client.get("/")
    assert response.status_code == 200
    assert "今日推荐" in response.text
    assert "000001.SZ" in response.text


def test_stock_detail_page_shows_final_action_and_triggered_strategies(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app
    import app.web.routes as routes

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    monkeypatch.setattr(routes, "load_settings", lambda: _route_settings(db_path))

    client = TestClient(create_app())
    response = client.get("/stocks/000001.SZ")
    assert response.status_code == 200
    assert "最终动作" in response.text
    assert "触发策略" in response.text
    assert "图表分析" in response.text


def test_history_and_reviews_pages_render(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app
    import app.web.routes as routes

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            insert into recommendation_reviews
            (position_id, review_status, outcome_label, summary_text)
            values (1, 'closed', 'positive', '测试复盘')
            """
        )
        conn.commit()
    finally:
        conn.close()

    monkeypatch.setattr(routes, "load_settings", lambda: _route_settings(db_path))
    client = TestClient(create_app())

    history_response = client.get("/history")
    assert history_response.status_code == 200
    assert "历史推荐" in history_response.text

    review_response = client.get("/reviews")
    assert review_response.status_code == 200
    assert "平仓复盘" in review_response.text


def test_dashboard_shows_news_radar_summary_card(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app
    import app.web.routes as routes

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _seed_news_radar(db_path)
    monkeypatch.setattr(routes, "load_settings", lambda: _route_settings(db_path))

    client = TestClient(create_app())
    response = client.get("/")

    assert response.status_code == 200
    assert "新闻雷达" in response.text
    assert "最近标红" in response.text
    assert "监管处罚导致停牌" in response.text
    assert 'href="/news"' in response.text


def test_dashboard_shows_domestic_coverage_tushare_state_and_recent_pushes(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app
    import app.web.routes as routes

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_news_radar(db_path)
    monkeypatch.setattr(routes, "load_settings", lambda: _route_settings(db_path))

    client = TestClient(create_app())
    response = client.get("/")

    assert response.status_code == 200
    assert "国内来源覆盖" in response.text
    assert "Tushare" in response.text
    assert "最近推送回顾" in response.text
    assert "权限不足" in response.text


def test_news_page_renders_red_alert_strip_and_status_panel(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app
    import app.web.routes as routes

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_news_radar(db_path)
    monkeypatch.setattr(routes, "load_settings", lambda: _route_settings(db_path))

    client = TestClient(create_app())
    response = client.get("/news")

    assert response.status_code == 200
    assert "实时新闻流" in response.text
    assert "雷达状态" in response.text
    assert "标红" in response.text
    assert "已推送" in response.text
    assert "SEC RSS" in response.text


def test_news_page_supports_tier_region_and_access_mode_filters(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app
    import app.web.routes as routes

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_news_radar(db_path)
    monkeypatch.setattr(routes, "load_settings", lambda: _route_settings(db_path))

    client = TestClient(create_app())
    response = client.get("/news?tier=official&region=domestic&access_mode=authenticated")

    assert response.status_code == 200
    assert "来源层级" in response.text
    assert "地域范围" in response.text
    assert "接入方式" in response.text


def test_news_page_filters_change_the_returned_stream(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app
    import app.web.routes as routes

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_news_radar(db_path)
    monkeypatch.setattr(routes, "load_settings", lambda: _route_settings(db_path))

    client = TestClient(create_app())
    filtered = client.get("/news?tier=official&region=domestic")
    authenticated = client.get("/news?access_mode=authenticated")
    unfiltered = client.get("/news")

    assert filtered.status_code == 200
    assert "监管处罚导致停牌" in filtered.text
    assert "SEC发布调查通告" not in filtered.text
    assert "Tushare 新闻快讯" not in filtered.text
    assert "Tushare 新闻快讯" in authenticated.text
    assert "SEC RSS" not in authenticated.text
    assert filtered.text != unfiltered.text


def test_news_page_renders_summary_send_history_panel(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app
    import app.web.routes as routes

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_news_radar(db_path)
    _seed_news_summary_sends(db_path)
    monkeypatch.setattr(routes, "load_settings", lambda: _route_settings(db_path))

    client = TestClient(create_app())
    response = client.get("/news")

    assert response.status_code == 200
    assert "摘要推送记录" in response.text
    assert "盘前命中摘要" in response.text
    assert "盘后事件复盘" in response.text
    assert "已发送" in response.text
    assert "发送失败" in response.text
    assert "已跳过" in response.text
    assert "timeout" in response.text
