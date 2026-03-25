from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd


def _build_market_db(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            "create table stock_basic (ts_code text primary key, name text, exchange text, list_status text, market text)"
        )
        conn.execute(
            "create table stock_daily (ts_code text, trade_date text, open real, close real, high real, low real, vol real, amount real)"
        )
        conn.execute(
            "create table daily_basic (ts_code text, trade_date text, turnover_rate real, volume_ratio real)"
        )
        conn.execute(
            "insert into stock_basic (ts_code, name, exchange, list_status, market) values ('000001.SZ', '平安银行', 'SZSE', 'L', '主板')"
        )

        rows = []
        basic_rows = []
        price = 10.0
        for trade_day in pd.bdate_range("2025-12-24", "2026-03-31"):
            trade_date = trade_day.strftime("%Y%m%d")
            prev_price = price
            price = round(price * 1.01, 4)
            rows.append(
                (
                    "000001.SZ",
                    trade_date,
                    round(prev_price * 0.998, 4),
                    price,
                    round(price * 1.01, 4),
                    round(prev_price * 0.995, 4),
                    1000000.0,
                    5000000.0,
                )
            )
            basic_rows.append(("000001.SZ", trade_date, 2.0, 1.2))

        conn.executemany("insert into stock_daily values (?, ?, ?, ?, ?, ?, ?, ?)", rows)
        conn.executemany("insert into daily_basic values (?, ?, ?, ?)", basic_rows)
        conn.commit()
    finally:
        conn.close()


def _build_strategy_catalog(catalog_path: Path) -> None:
    payload = [
        {
            "strategy_id": "monthly_only",
            "strategy_name": "月度策略",
            "buy_rule_text": "按月度执行日直接买入。",
            "sell_rule_text": "止盈。",
            "enabled": True,
            "priority_weight": 2.0,
            "buy_kind": "month_trigger",
            "sell_kind": "close_atr",
            "params": {"close_atr_n": 1.5},
        },
        {
            "strategy_id": "daily_only",
            "strategy_name": "日度策略",
            "buy_rule_text": "两连涨后买入。",
            "sell_rule_text": "均线卖出。",
            "enabled": True,
            "priority_weight": 1.0,
            "buy_kind": "two_day",
            "sell_kind": "double_ma",
            "params": {"fast": 5, "slow": 60},
        },
    ]
    catalog_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_run_daily_strategy_scan_excludes_monthly_buy_strategies(tmp_path: Path):
    from engine.signal_runner import run_daily_strategy_scan

    market_db = tmp_path / "market.db"
    catalog_path = tmp_path / "strategy_catalog.json"
    _build_market_db(market_db)
    _build_strategy_catalog(catalog_path)

    signals = run_daily_strategy_scan(
        market_db_path=market_db,
        strategy_catalog_path=catalog_path,
        trade_date="20260331",
        strategy_top_n=20,
    )

    assert signals
    assert all(signal.strategy_id != "monthly_only" for signal in signals)
    assert all(signal.strategy_id == "daily_only" for signal in signals)


def test_run_monthly_strategy_scan_returns_only_monthly_portfolio(tmp_path: Path):
    from engine.signal_runner import run_monthly_strategy_scan

    market_db = tmp_path / "market.db"
    catalog_path = tmp_path / "strategy_catalog.json"
    _build_market_db(market_db)
    _build_strategy_catalog(catalog_path)

    signals = run_monthly_strategy_scan(
        market_db_path=market_db,
        strategy_catalog_path=catalog_path,
        trade_date="20260331",
        strategy_top_n=20,
    )

    assert signals
    assert all(signal.strategy_id == "monthly_only" for signal in signals)
