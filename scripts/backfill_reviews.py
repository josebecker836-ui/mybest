from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db.init_db import init_db
from config.settings import load_settings
from engine.performance import (
    compute_window_snapshots,
    load_price_path,
    summarize_price_path,
    write_snapshots,
)
from engine.review_writer import write_review


def _load_positions(app_db_path: str | Path) -> list[sqlite3.Row]:
    conn = sqlite3.connect(str(app_db_path))
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(
            """
            select id, stock_code, stock_name, strategy_bundle, open_trade_date, open_action, open_price,
                   close_trade_date, close_action, close_price, close_reason, is_closed
            from recommendation_positions
            order by id
            """
        ).fetchall()
    finally:
        conn.close()


def _has_review(app_db_path: str | Path, position_id: int) -> bool:
    conn = sqlite3.connect(str(app_db_path))
    try:
        row = conn.execute(
            "select 1 from recommendation_reviews where position_id = ? limit 1",
            (position_id,),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def _write_missing_review(
    app_db_path: str | Path,
    position: sqlite3.Row,
    summary,
) -> int:
    if not bool(position["is_closed"]) or summary is None or _has_review(app_db_path, position["id"]):
        return 0

    outcome_label = "positive" if summary.return_pct >= 0 else "negative"
    summary_text = (
        f"{position['stock_code']} 于 {position['close_trade_date']} 结束跟踪，"
        f"原因为 {position['close_reason']}，区间收益 {summary.return_pct * 100:.2f}%。"
    )
    write_review(
        app_db_path=app_db_path,
        position_id=int(position["id"]),
        review_status="closed",
        outcome_label=outcome_label,
        summary_text=summary_text,
        open_trade_date=position["open_trade_date"] or "",
        close_trade_date=position["close_trade_date"] or summary.snapshot_date,
        holding_days=summary.holding_days,
        return_pct=summary.return_pct,
        open_action=position["open_action"] or "",
        close_action=position["close_action"] or "",
        strategy_bundle=position["strategy_bundle"] or "",
        close_reason=position["close_reason"] or "",
        max_drawdown_pct=summary.max_drawdown_pct,
        max_runup_pct=summary.max_runup_pct,
    )
    return 1


def backfill_reviews(market_db_path: str | Path, app_db_path: str | Path) -> dict[str, int]:
    init_db(app_db_path)
    positions = _load_positions(app_db_path)
    snapshots_created = 0
    reviews_created = 0

    for position in positions:
        end_date = position["close_trade_date"] or None
        price_rows = load_price_path(
            market_db_path=market_db_path,
            stock_code=position["stock_code"],
            start_date=position["open_trade_date"],
            end_date=end_date,
        )
        window_snapshots = compute_window_snapshots(
            price_rows=price_rows,
            open_price=float(position["open_price"] or 0.0),
        )
        snapshots_created += write_snapshots(
            app_db_path=app_db_path,
            position_id=int(position["id"]),
            snapshots=window_snapshots,
        )
        summary = summarize_price_path(
            price_rows=price_rows,
            open_price=float(position["open_price"] or 0.0),
        )
        reviews_created += _write_missing_review(app_db_path, position, summary)

    return {
        "positions_scanned": len(positions),
        "snapshots_created": snapshots_created,
        "reviews_created": reviews_created,
    }


def main() -> None:
    settings = load_settings()
    result = backfill_reviews(
        market_db_path=settings.market_db_path,
        app_db_path=settings.app_db_path,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
