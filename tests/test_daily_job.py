from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient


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
        trade_dates = pd.bdate_range("2025-12-24", "2026-03-31")
        for trade_day in trade_dates:
            trade_date = trade_day.strftime("%Y%m%d")
            price = price * 1.01
            prev = price / 1.01
            rows.append(("000001.SZ", trade_date, prev * 0.995, price, price * 1.01, prev * 0.99, 1000000.0, 5000000.0))
            basic_rows.append(("000001.SZ", trade_date, 2.0, 1.2))
        conn.executemany("insert into stock_daily values (?, ?, ?, ?, ?, ?, ?, ?)", rows)
        conn.executemany("insert into daily_basic values (?, ?, ?, ?)", basic_rows)
        conn.commit()
    finally:
        conn.close()


def test_daily_job_updates_data_runs_strategies_and_pushes(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from engine.strategy_registry import StrategyRegistry
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    fake_settings = SimpleNamespace(
        market_db_path=str(market_db),
        app_db_path=str(app_db),
        feishu_webhook="",
        strategy_top_n=20,
        monthly_buy_kinds=("month_trigger",),
    )

    project_root = Path(mod.__file__).resolve().parents[1]
    copied_script = project_root / "integrations" / "market_data" / "copied_update_data.py"
    copied_script.parent.mkdir(parents=True, exist_ok=True)
    copied_script.write_text("print('ok')\n", encoding="utf-8")

    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)
    monkeypatch.setattr(mod, "run_market_update", lambda path: (True, "ok"))
    monkeypatch.setattr(mod.FeishuClient, "send_batches", lambda self, batches: len(list(batches)))

    result = mod.run_daily_job()
    assert result["update_ok"] is True
    assert result["raw_signal_count"] >= 1
    assert result["merged_count"] >= 1
    assert result["daily_pool_size"] == 14
    assert result["monthly_pool_size"] == 6
    assert "monthly_signal_count" in result

    registry = StrategyRegistry.load_from_file(project_root / "config" / "strategy_catalog.json")
    monthly_ids = {item.strategy_id for item in registry.monthly_portfolio(limit=20)}

    conn = sqlite3.connect(str(app_db))
    try:
        persisted_ids = {
            row[0]
            for row in conn.execute(
                "select distinct strategy_id from daily_strategy_signals"
            ).fetchall()
        }
    finally:
        conn.close()

    assert persisted_ids
    assert persisted_ids.isdisjoint(monthly_ids)


def test_create_app_registers_news_radar_job(monkeypatch):
    import app.main as mod

    if mod.scheduler.running:
        mod.scheduler.shutdown(wait=False)
    mod.scheduler.remove_all_jobs()

    fake_settings = SimpleNamespace(
        daily_push_time="08:00",
        news_radar_enabled=True,
        news_radar_poll_interval_minutes=3,
        news_summary_pre_open_time="08:30",
        news_summary_post_close_time="15:30",
    )
    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)

    with TestClient(mod.create_app()):
        assert mod.scheduler.get_job("daily_recommendation_push") is not None
        assert mod.scheduler.get_job("news_radar_poll") is not None
        pre_open_job = mod.scheduler.get_job("news_radar_summary_pre_open")
        post_close_job = mod.scheduler.get_job("news_radar_summary_post_close")
        assert pre_open_job is not None
        assert post_close_job is not None
        assert pre_open_job.args == ("pre_open",)
        assert post_close_job.args == ("post_close",)
        assert "hour='8'" in str(pre_open_job.trigger)
        assert "minute='30'" in str(pre_open_job.trigger)
        assert "hour='15'" in str(post_close_job.trigger)
        assert "minute='30'" in str(post_close_job.trigger)
        pre_open_zone = getattr(pre_open_job.trigger.timezone, "zone", None) or getattr(
            pre_open_job.trigger.timezone, "key", ""
        )
        post_close_zone = getattr(post_close_job.trigger.timezone, "zone", None) or getattr(
            post_close_job.trigger.timezone, "key", ""
        )
        assert pre_open_zone == "Asia/Shanghai"
        assert post_close_zone == "Asia/Shanghai"

    if mod.scheduler.running:
        mod.scheduler.shutdown(wait=False)
    mod.scheduler.remove_all_jobs()


def test_run_news_summary_job_supports_pre_open_and_post_close(monkeypatch):
    from scripts import run_news_summary_job as mod

    monkeypatch.setattr(mod, "load_settings", lambda: SimpleNamespace(app_db_path=":memory:"))
    monkeypatch.setitem(
        sys.modules,
        "engine.news_radar.summary_service",
        SimpleNamespace(
            run_news_summary=lambda settings, *, summary_type: {
                "summary_type": summary_type,
                "status": "ok",
            }
        ),
    )

    pre_open = mod.run_news_summary_job("pre_open")
    post_close = mod.run_news_summary_job("post_close")

    assert pre_open["summary_type"] == "pre_open"
    assert post_close["summary_type"] == "post_close"

    with pytest.raises(ValueError):
        mod.run_news_summary_job("intraday")
