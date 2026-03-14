from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd


def build_stock_chart_payload(
    market_db_path: str | Path,
    trade_date: str,
    stock_code: str,
    output_dir: str | Path,
    lookback_days: int = 60,
) -> str:
    conn = sqlite3.connect(str(market_db_path))
    try:
        dates = pd.read_sql_query(
            """
            select distinct trade_date
            from stock_daily
            where trade_date <= ?
            order by trade_date desc
            limit ?
            """,
            conn,
            params=(trade_date, lookback_days),
        )["trade_date"].tolist()
        if not dates:
            return ""
        placeholders = ",".join(["?"] * len(dates))
        frame = pd.read_sql_query(
            f"""
            select trade_date, open, close, high, low, vol as volume
            from stock_daily
            where ts_code = ?
              and trade_date in ({placeholders})
            order by trade_date
            """,
            conn,
            params=[stock_code, *dates],
        )
    finally:
        conn.close()

    if frame.empty:
        return ""

    frame["ma20"] = frame["close"].rolling(20).mean().round(4)
    frame["ma60"] = frame["close"].rolling(60).mean().round(4)
    payload = {
        "stock_code": stock_code,
        "trade_date": trade_date,
        "dates": frame["trade_date"].astype(str).tolist(),
        "candles": frame[["open", "close", "low", "high"]].round(4).values.tolist(),
        "ma20": frame["ma20"].where(frame["ma20"].notna(), None).tolist(),
        "ma60": frame["ma60"].where(frame["ma60"].notna(), None).tolist(),
        "volume": frame["volume"].round(2).tolist(),
    }

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{trade_date}_{stock_code.replace('.', '_')}.json"
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(output_path)
