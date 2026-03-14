from __future__ import annotations

import sqlite3
from pathlib import Path


WINDOWS = [1, 3, 5, 10, 20]


def write_snapshots(
    app_db_path: str | Path,
    position_id: int,
    snapshot_date: str,
    holding_days: int,
    close_price: float,
    return_pct: float,
    max_runup_pct: float,
    max_drawdown_pct: float,
) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        for window in WINDOWS:
            conn.execute(
                """
                insert into recommendation_performance_snapshots
                (position_id, snapshot_date, holding_days, close_price, return_pct, max_runup_pct, max_drawdown_pct, window_tag)
                values (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    position_id,
                    snapshot_date,
                    holding_days,
                    close_price,
                    return_pct,
                    max_runup_pct,
                    max_drawdown_pct,
                    f"{window}d",
                ),
            )
        conn.commit()
    finally:
        conn.close()
