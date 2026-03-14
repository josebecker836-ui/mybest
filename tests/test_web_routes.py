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


def test_dashboard_page_renders_latest_recommendations(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app
    import app.web.routes as routes

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    monkeypatch.setattr(routes, "load_settings", lambda: type("S", (), {"app_db_path": str(db_path)})())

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
    monkeypatch.setattr(routes, "load_settings", lambda: type("S", (), {"app_db_path": str(db_path)})())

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

    monkeypatch.setattr(routes, "load_settings", lambda: type("S", (), {"app_db_path": str(db_path)})())
    client = TestClient(create_app())

    history_response = client.get("/history")
    assert history_response.status_code == 200
    assert "历史推荐" in history_response.text

    review_response = client.get("/reviews")
    assert review_response.status_code == 200
    assert "平仓复盘" in review_response.text
