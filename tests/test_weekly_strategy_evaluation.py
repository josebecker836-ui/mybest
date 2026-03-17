from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace


def _settings(*, market_db: Path, app_db: Path) -> SimpleNamespace:
    return SimpleNamespace(
        market_db_path=str(market_db),
        app_db_path=str(app_db),
        strategy_evaluation_day="sun",
        strategy_evaluation_time="18:00",
    )


def _build_market_db(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            create table stock_daily (
                ts_code text,
                trade_date text,
                open real,
                close real,
                high real,
                low real,
                vol real,
                amount real
            )
            """
        )
        conn.execute(
            "create table trade_cal (cal_date text primary key, is_open integer)"
        )

        rows = []
        calendar_rows = []
        start_date = date(2025, 8, 1)
        for day_index in range(220):
            trade_date = (start_date + timedelta(days=day_index)).strftime("%Y%m%d")
            rows.append(
                (
                    "000001.SZ",
                    trade_date,
                    10.0,
                    10.0 + day_index * 0.01,
                    10.2 + day_index * 0.01,
                    9.8 + day_index * 0.01,
                    1000000.0,
                    5000000.0,
                )
            )
            calendar_rows.append((trade_date, 1))

        conn.executemany("insert into stock_daily values (?, ?, ?, ?, ?, ?, ?, ?)", rows)
        conn.executemany("insert into trade_cal values (?, ?)", calendar_rows)
        conn.commit()
    finally:
        conn.close()


def test_weekly_evaluation_persists_results_and_snapshot(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from engine.strategy_evaluation import StrategyEvaluationResult
    from engine.strategy_evaluation_store import StrategyEvaluationStore
    from scripts import run_weekly_strategy_evaluation as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    monkeypatch.setattr(mod, "load_settings", lambda: _settings(market_db=market_db, app_db=app_db))
    monkeypatch.setattr(
        mod,
        "load_runtime_diagnosis",
        lambda **_: {
            "diagnosis_code": "ready",
            "diagnosis_label": "今日结果可用",
            "market_latest_trade_date": "20260316",
            "expected_trade_date": "20260316",
        },
    )

    def fake_evaluate_candidate_pool(*, registry, market_db_path, window_start, window_end):
        results = []
        for index, strategy in enumerate(registry.enabled(), start=1):
            results.append(
                StrategyEvaluationResult(
                    strategy_id=strategy.strategy_id,
                    strategy_name=strategy.strategy_name,
                    return_pct=0.12 - index * 0.003,
                    win_rate=0.72 - index * 0.01,
                    max_drawdown_pct=0.04 + index * 0.001,
                    trade_count=8 + index,
                    avg_holding_days=5.0 + index * 0.2,
                    avg_trade_return_pct=0.02 + index * 0.001,
                    confidence_score=0.78,
                    composite_score=0.9 - index * 0.01,
                    eligible_for_top10=True,
                )
            )
        return results

    monkeypatch.setattr(mod, "evaluate_candidate_pool", fake_evaluate_candidate_pool)

    result = mod.run_weekly_strategy_evaluation(run_date="20260317")

    assert result["status"] == "ready"
    assert result["candidate_top10_count"] == 10
    assert result["active_top10_count"] == 10
    assert result["summary_text"] == "建议保留 10 条，换入 0 条，换出 0 条"

    store = StrategyEvaluationStore(app_db)
    snapshot = store.load_latest_snapshot()
    assert snapshot is not None
    assert snapshot["candidate_top10"] == snapshot["active_top10"]

    conn = sqlite3.connect(str(app_db))
    try:
        run_count = conn.execute(
            "select count(*) from strategy_evaluation_runs"
        ).fetchone()[0]
        result_count = conn.execute(
            "select count(*) from strategy_evaluation_results"
        ).fetchone()[0]
    finally:
        conn.close()

    assert run_count == 1
    assert result_count == 10


def test_weekly_evaluation_blocks_when_market_data_is_stale(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from scripts import run_weekly_strategy_evaluation as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    monkeypatch.setattr(mod, "load_settings", lambda: _settings(market_db=market_db, app_db=app_db))
    monkeypatch.setattr(
        mod,
        "load_runtime_diagnosis",
        lambda **_: {
            "diagnosis_code": "market_data_stale",
            "diagnosis_label": "数据陈旧，周度评估已阻断",
            "market_latest_trade_date": "20260313",
            "expected_trade_date": "20260316",
        },
    )
    monkeypatch.setattr(
        mod,
        "evaluate_candidate_pool",
        lambda **_: (_ for _ in ()).throw(
            AssertionError("stale market data should block evaluation")
        ),
    )

    result = mod.run_weekly_strategy_evaluation(run_date="20260317")

    assert result["status"] == "blocked"
    assert result["reason"] == "market_data_stale"
    assert result["run_date"] == "20260317"

    conn = sqlite3.connect(str(app_db))
    try:
        run_count = conn.execute(
            "select count(*) from strategy_evaluation_runs"
        ).fetchone()[0]
        snapshot_count = conn.execute(
            "select count(*) from strategy_top10_snapshots"
        ).fetchone()[0]
    finally:
        conn.close()

    assert run_count == 0
    assert snapshot_count == 0
