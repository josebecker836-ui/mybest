from __future__ import annotations

import sqlite3
from pathlib import Path


def _build_market_db(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            "create table stock_daily (ts_code text, trade_date text, open real, close real, high real, low real, vol real, amount real)"
        )
        conn.executemany(
            "insert into stock_daily values (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                ("000001.SZ", "20260310", 10.0, 10.0, 10.2, 9.9, 1000.0, 2000.0),
                ("000001.SZ", "20260311", 10.1, 10.5, 10.6, 10.0, 1000.0, 2000.0),
                ("000001.SZ", "20260312", 10.6, 10.8, 10.9, 10.5, 1000.0, 2000.0),
                ("000001.SZ", "20260313", 10.7, 9.7, 10.8, 9.6, 1000.0, 2000.0),
                ("000001.SZ", "20260316", 9.8, 11.0, 11.1, 9.7, 1000.0, 2000.0),
                ("000001.SZ", "20260317", 11.0, 10.8, 11.2, 10.7, 1000.0, 2000.0),
            ],
        )
        conn.commit()
    finally:
        conn.close()


def test_backfill_reviews_creates_missing_snapshots_and_review_without_duplicates(tmp_path: Path) -> None:
    from app.db.init_db import init_db
    from scripts.backfill_reviews import backfill_reviews

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    conn = sqlite3.connect(str(app_db))
    try:
        conn.execute(
            """
            insert into recommendation_positions
            (stock_code, stock_name, strategy_bundle, open_trade_date, open_action, open_price,
             current_status, close_trade_date, close_action, close_price, close_reason, is_closed)
            values ('000001.SZ', '平安银行', '["s1","s2"]', '20260310', '买入', 10.0,
                    '卖出', '20260317', '卖出', 10.8, '达到止盈条件', 1)
            """
        )
        conn.commit()
    finally:
        conn.close()

    first_run = backfill_reviews(market_db_path=market_db, app_db_path=app_db)
    second_run = backfill_reviews(market_db_path=market_db, app_db_path=app_db)

    conn = sqlite3.connect(str(app_db))
    try:
        snapshot_rows = conn.execute(
            """
            select window_tag, snapshot_date, holding_days, close_price, return_pct, max_runup_pct, max_drawdown_pct
            from recommendation_performance_snapshots
            where position_id = 1
            order by holding_days
            """
        ).fetchall()
        review_columns = {
            row[1]
            for row in conn.execute("pragma table_info(recommendation_reviews)").fetchall()
        }
        review_count = conn.execute(
            "select count(*) from recommendation_reviews where position_id = 1"
        ).fetchone()[0]
    finally:
        conn.close()

    assert first_run == {"positions_scanned": 1, "snapshots_created": 3, "reviews_created": 1}
    assert second_run == {"positions_scanned": 1, "snapshots_created": 0, "reviews_created": 0}
    assert [row[0] for row in snapshot_rows] == ["1d", "3d", "5d"]
    assert snapshot_rows[0][1:] == ("20260311", 1, 10.5, 0.05, 0.05, 0.0)
    assert snapshot_rows[1][1:] == ("20260313", 3, 9.7, -0.03, 0.08, -0.03)
    assert snapshot_rows[2][1:] == ("20260317", 5, 10.8, 0.08, 0.1, -0.03)
    assert {
        "open_trade_date",
        "close_trade_date",
        "holding_days",
        "return_pct",
        "open_action",
        "close_action",
        "strategy_bundle",
        "close_reason",
        "max_drawdown_pct",
        "max_runup_pct",
    }.issubset(review_columns)

    conn = sqlite3.connect(str(app_db))
    try:
        review = conn.execute(
            """
            select review_status, outcome_label, summary_text, open_trade_date, close_trade_date, holding_days,
                   return_pct, open_action, close_action, strategy_bundle, close_reason, max_drawdown_pct, max_runup_pct
            from recommendation_reviews
            where position_id = 1
            """
        ).fetchone()
    finally:
        conn.close()

    assert review_count == 1
    assert review[0] == "closed"
    assert review[1] == "positive"
    assert "达到止盈条件" in review[2]
    assert review[3:] == ("20260310", "20260317", 5, 0.08, "买入", "卖出", '["s1","s2"]', "达到止盈条件", -0.03, 0.1)
