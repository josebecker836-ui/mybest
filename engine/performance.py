from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


WINDOWS = [1, 3, 5, 10, 20]


@dataclass(frozen=True)
class PricePoint:
    trade_date: str
    close_price: float


@dataclass(frozen=True)
class SnapshotMetric:
    window_tag: str
    snapshot_date: str
    holding_days: int
    close_price: float
    return_pct: float
    max_runup_pct: float
    max_drawdown_pct: float


@dataclass(frozen=True)
class PerformanceSummary:
    snapshot_date: str
    holding_days: int
    close_price: float
    return_pct: float
    max_runup_pct: float
    max_drawdown_pct: float


def load_price_path(
    market_db_path: str | Path,
    stock_code: str,
    start_date: str,
    end_date: str | None = None,
) -> list[PricePoint]:
    conn = sqlite3.connect(str(market_db_path))
    try:
        if end_date:
            rows = conn.execute(
                """
                select trade_date, close
                from stock_daily
                where ts_code = ? and trade_date >= ? and trade_date <= ?
                order by trade_date
                """,
                (stock_code, start_date, end_date),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                select trade_date, close
                from stock_daily
                where ts_code = ? and trade_date >= ?
                order by trade_date
                """,
                (stock_code, start_date),
            ).fetchall()
        return [
            PricePoint(trade_date=row[0], close_price=float(row[1] or 0.0))
            for row in rows
        ]
    finally:
        conn.close()


def _resolve_base_price(open_price: float, price_rows: list[PricePoint]) -> float:
    if open_price:
        return float(open_price)
    if price_rows:
        return float(price_rows[0].close_price)
    return 0.0


def _pct_delta(value: float, base_price: float) -> float:
    if not base_price:
        return 0.0
    return round((value - base_price) / base_price, 6)


def summarize_price_path(
    price_rows: list[PricePoint],
    open_price: float,
) -> PerformanceSummary | None:
    if not price_rows:
        return None

    base_price = _resolve_base_price(open_price, price_rows)
    closes = [row.close_price for row in price_rows]
    close_price = closes[-1]
    return_pct = _pct_delta(close_price, base_price)
    max_runup_pct = _pct_delta(max(closes), base_price)
    max_drawdown_pct = _pct_delta(min(closes), base_price)

    return PerformanceSummary(
        snapshot_date=price_rows[-1].trade_date,
        holding_days=max(len(price_rows) - 1, 0),
        close_price=close_price,
        return_pct=return_pct,
        max_runup_pct=max_runup_pct,
        max_drawdown_pct=max_drawdown_pct,
    )


def compute_window_snapshots(
    price_rows: list[PricePoint],
    open_price: float,
    windows: list[int] | None = None,
) -> list[SnapshotMetric]:
    target_windows = windows or WINDOWS
    base_price = _resolve_base_price(open_price, price_rows)
    snapshots: list[SnapshotMetric] = []

    for window in target_windows:
        if len(price_rows) <= window:
            continue
        path_slice = price_rows[: window + 1]
        closes = [row.close_price for row in path_slice]
        close_price = closes[-1]
        return_pct = _pct_delta(close_price, base_price)
        max_runup_pct = _pct_delta(max(closes), base_price)
        max_drawdown_pct = _pct_delta(min(closes), base_price)
        snapshots.append(
            SnapshotMetric(
                window_tag=f"{window}d",
                snapshot_date=path_slice[-1].trade_date,
                holding_days=window,
                close_price=close_price,
                return_pct=return_pct,
                max_runup_pct=max_runup_pct,
                max_drawdown_pct=max_drawdown_pct,
            )
        )

    return snapshots


def write_snapshots(
    app_db_path: str | Path,
    position_id: int,
    snapshots: list[SnapshotMetric],
) -> int:
    if not snapshots:
        return 0

    conn = sqlite3.connect(str(app_db_path))
    try:
        existing_tags = {
            row[0]
            for row in conn.execute(
                "select window_tag from recommendation_performance_snapshots where position_id = ?",
                (position_id,),
            ).fetchall()
        }
        created_count = 0
        for snapshot in snapshots:
            if snapshot.window_tag in existing_tags:
                continue
            conn.execute(
                """
                insert into recommendation_performance_snapshots
                (position_id, snapshot_date, holding_days, close_price, return_pct, max_runup_pct, max_drawdown_pct, window_tag)
                values (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    position_id,
                    snapshot.snapshot_date,
                    snapshot.holding_days,
                    snapshot.close_price,
                    snapshot.return_pct,
                    snapshot.max_runup_pct,
                    snapshot.max_drawdown_pct,
                    snapshot.window_tag,
                ),
            )
            created_count += 1
        conn.commit()
        return created_count
    finally:
        conn.close()
