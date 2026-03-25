from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

from engine.strategy_registry import StrategyDefinition, StrategyRegistry


@dataclass
class StrategySignal:
    trade_date: str
    stock_code: str
    stock_name: str
    strategy_id: str
    raw_action: str
    reason_score: float
    reason_text: str
    chart_payload_path: str
    features_json: str


@dataclass
class MergedRecommendation:
    trade_date: str
    stock_code: str
    stock_name: str
    final_action: str
    priority_rank: int
    triggered_strategy_count: int
    total_score: float
    merge_reason: str
    risk_level: str


def fetch_latest_trade_date(market_db_path: str | Path) -> str:
    conn = sqlite3.connect(str(market_db_path))
    try:
        row = conn.execute("select max(trade_date) from stock_daily").fetchone()
        if not row or not row[0]:
            raise ValueError("no trade date found")
        return str(row[0])
    finally:
        conn.close()


def fetch_core_universe(market_db_path: str | Path, top_n: int = 10, lookback_days: int = 60) -> list[tuple[str, str]]:
    conn = sqlite3.connect(str(market_db_path))
    try:
        latest = fetch_latest_trade_date(market_db_path)
        dates = pd.read_sql_query(
            """
            select distinct trade_date
            from stock_daily
            where trade_date <= ?
            order by trade_date desc
            limit ?
            """,
            conn,
            params=(latest, lookback_days),
        )["trade_date"].tolist()
        if not dates:
            return []
        placeholders = ",".join(["?"] * len(dates))
        query = f"""
            select sd.ts_code, sb.name, avg(sd.amount) as avg_amount
            from stock_daily sd
            join stock_basic sb on sb.ts_code = sd.ts_code
            where sd.trade_date in ({placeholders})
              and sb.name not like '%ST%'
            group by sd.ts_code, sb.name
            order by avg_amount desc
            limit ?
        """
        rows = conn.execute(query, [*dates, top_n]).fetchall()
        return [(row[0], row[1]) for row in rows]
    finally:
        conn.close()


def _load_stock_frame(conn: sqlite3.Connection, stock_code: str, trade_date: str, lookback_days: int = 120) -> pd.DataFrame:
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
        return pd.DataFrame()
    placeholders = ",".join(["?"] * len(dates))
    query = f"""
        select
          sd.ts_code,
          sd.trade_date,
          sd.open,
          sd.close,
          sd.high,
          sd.low,
          sd.vol as volume,
          sd.amount,
          db.turnover_rate,
          db.volume_ratio
        from stock_daily sd
        left join daily_basic db
          on db.ts_code = sd.ts_code and db.trade_date = sd.trade_date
        where sd.ts_code = ?
          and sd.trade_date in ({placeholders})
        order by sd.trade_date
    """
    frame = pd.read_sql_query(query, conn, params=[stock_code, *dates])
    if frame.empty:
        return frame
    frame["trade_date"] = frame["trade_date"].astype(str)
    frame["prev_close"] = frame["close"].shift(1)
    frame["p_change"] = (frame["close"] / frame["prev_close"] - 1.0).replace([np.inf, -np.inf], np.nan).fillna(0.0)
    frame["ma5"] = frame["close"].rolling(5).mean()
    frame["ma10"] = frame["close"].rolling(10).mean()
    frame["ma20"] = frame["close"].rolling(20).mean()
    frame["ma60"] = frame["close"].rolling(60).mean()
    frame["close_max20"] = frame["close"].rolling(20).max()
    frame["close_min20"] = frame["close"].rolling(20).min()
    frame["ret_20"] = frame["close"].pct_change(20).fillna(0.0)
    frame["ma20_slope"] = frame["ma20"].pct_change(5).replace([np.inf, -np.inf], np.nan).fillna(0.0)

    exp12 = frame["close"].ewm(span=12, adjust=False).mean()
    exp26 = frame["close"].ewm(span=26, adjust=False).mean()
    frame["macd"] = exp12 - exp26
    frame["signal_line"] = frame["macd"].ewm(span=9, adjust=False).mean()

    high_low = frame["high"] - frame["low"]
    high_close = (frame["high"] - frame["prev_close"]).abs()
    low_close = (frame["low"] - frame["prev_close"]).abs()
    frame["tr"] = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    frame["atr14"] = frame["tr"].rolling(14).mean().bfill()
    frame["trade_dt"] = pd.to_datetime(frame["trade_date"], format="%Y%m%d")
    frame["weekday"] = frame["trade_dt"].dt.weekday
    return frame


def _is_month_end(frame: pd.DataFrame) -> bool:
    if len(frame) < 2:
        return False
    last = pd.to_datetime(frame.iloc[-1]["trade_date"], format="%Y%m%d")
    prev = pd.to_datetime(frame.iloc[-2]["trade_date"], format="%Y%m%d")
    return last.month != (last + pd.Timedelta(days=1)).month or last.month != prev.month


def _weekday_strength(frame: pd.DataFrame, weekday: int) -> tuple[bool, float]:
    if len(frame) < 40:
        return False, 0.0
    hist = frame.iloc[-41:-1].copy()
    if hist.empty:
        return False, 0.0
    grouped = hist.groupby("weekday")["p_change"].agg(["mean", "count", lambda s: (s > 0).mean()])
    if weekday not in grouped.index:
        return False, 0.0
    row = grouped.loc[weekday]
    strength = float(row["<lambda_0>"])
    return strength >= 0.55, strength


def _build_signal(strategy: StrategyDefinition, stock_code: str, stock_name: str, frame: pd.DataFrame) -> StrategySignal | None:
    if frame.empty or len(frame) < 60:
        return None
    latest = frame.iloc[-1]
    prev = frame.iloc[-2]
    buy_kind = strategy.buy_kind
    signal = False
    score = 0.0
    reasons: list[str] = []

    if buy_kind == "two_day":
        signal = latest["p_change"] > 0 and prev["p_change"] > 0 and latest["p_change"] > prev["p_change"]
        score = 70 + min(max(latest["p_change"] * 600, 0), 25)
        reasons = ["连续两天上涨", "第二天涨幅更强", "短线动量延续"]
    elif buy_kind == "month_trigger":
        signal = _is_month_end(frame)
        score = 62 + min(max(latest["ret_20"] * 180, 0), 20)
        reasons = ["月度固定节奏触发", "适用于下一交易日开盘前建议"]
    elif buy_kind in {"break_20", "sd_break_20"}:
        signal = latest["close"] >= latest["close_max20"] * 0.999
        score = 68 + min(max(latest["ret_20"] * 200, 0), 22)
        reasons = ["收盘价接近20日新高", "突破型动量信号"]
        if buy_kind == "sd_break_20":
            reasons.append("大盘震荡过滤口径已纳入策略池")
    elif buy_kind == "weekday_reversion":
        strong_weekday, strength = _weekday_strength(frame, int(latest["weekday"]))
        signal = bool(strong_weekday and prev["p_change"] < 0)
        score = 60 + strength * 30
        reasons = ["过去40日统计的高胜率周几", "上一交易日回撤后博弈均值回复"]
    else:
        return None

    if not signal:
        return None

    features = {
        "close": float(latest["close"]),
        "p_change": float(latest["p_change"]),
        "ret_20": float(latest["ret_20"]),
        "ma20_slope": float(latest["ma20_slope"]),
        "atr14": float(latest["atr14"]),
        "volume_ratio": float(latest.get("volume_ratio") or 0.0),
    }
    return StrategySignal(
        trade_date=str(latest["trade_date"]),
        stock_code=stock_code,
        stock_name=stock_name,
        strategy_id=strategy.strategy_id,
        raw_action="买入",
        reason_score=round(float(score), 2),
        reason_text="；".join(reasons),
        chart_payload_path="",
        features_json=json.dumps(features, ensure_ascii=False),
    )


def _run_strategy_scan(
    market_db_path: str | Path,
    trade_date: str,
    strategies: Iterable[StrategyDefinition],
) -> list[StrategySignal]:
    market_db_path = Path(market_db_path)
    universe = fetch_core_universe(market_db_path)
    signals: list[StrategySignal] = []

    conn = sqlite3.connect(str(market_db_path))
    try:
        for stock_code, stock_name in universe:
            frame = _load_stock_frame(conn, stock_code, trade_date)
            for strategy in strategies:
                signal = _build_signal(strategy, stock_code, stock_name, frame)
                if signal is not None:
                    signals.append(signal)
    finally:
        conn.close()
    return signals


def run_daily_strategy_scan(
    market_db_path: str | Path,
    strategy_catalog_path: str | Path,
    trade_date: str | None = None,
    strategy_top_n: int = 20,
    monthly_buy_kinds: Iterable[str] | None = None,
) -> list[StrategySignal]:
    market_db_path = Path(market_db_path)
    registry = StrategyRegistry.load_from_file(
        strategy_catalog_path,
        monthly_buy_kinds=monthly_buy_kinds,
    )
    current_trade_date = trade_date or fetch_latest_trade_date(market_db_path)
    strategies = registry.daily_pool(limit=strategy_top_n)
    return _run_strategy_scan(market_db_path, current_trade_date, strategies)


def run_monthly_strategy_scan(
    market_db_path: str | Path,
    strategy_catalog_path: str | Path,
    trade_date: str | None = None,
    strategy_top_n: int = 20,
    monthly_buy_kinds: Iterable[str] | None = None,
) -> list[StrategySignal]:
    market_db_path = Path(market_db_path)
    registry = StrategyRegistry.load_from_file(
        strategy_catalog_path,
        monthly_buy_kinds=monthly_buy_kinds,
    )
    current_trade_date = trade_date or fetch_latest_trade_date(market_db_path)
    strategies = registry.monthly_portfolio(limit=strategy_top_n)
    return _run_strategy_scan(market_db_path, current_trade_date, strategies)
