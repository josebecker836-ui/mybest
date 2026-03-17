from __future__ import annotations

import sqlite3
from pathlib import Path


def write_review(
    app_db_path: str | Path,
    position_id: int,
    review_status: str,
    outcome_label: str,
    summary_text: str,
    open_trade_date: str = "",
    close_trade_date: str = "",
    holding_days: int = 0,
    return_pct: float = 0.0,
    open_action: str = "",
    close_action: str = "",
    strategy_bundle: str = "",
    close_reason: str = "",
    max_drawdown_pct: float = 0.0,
    max_runup_pct: float = 0.0,
) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        conn.execute(
            """
            insert into recommendation_reviews
            (
                position_id,
                review_status,
                outcome_label,
                summary_text,
                open_trade_date,
                close_trade_date,
                holding_days,
                return_pct,
                open_action,
                close_action,
                strategy_bundle,
                close_reason,
                max_drawdown_pct,
                max_runup_pct
            )
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                position_id,
                review_status,
                outcome_label,
                summary_text,
                open_trade_date,
                close_trade_date,
                holding_days,
                return_pct,
                open_action,
                close_action,
                strategy_bundle,
                close_reason,
                max_drawdown_pct,
                max_runup_pct,
            ),
        )
        conn.commit()
    finally:
        conn.close()
