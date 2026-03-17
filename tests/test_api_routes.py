from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace

import pytest

from tests_support import get, post


def _seed_market_db(market_db: Path) -> None:
    conn = sqlite3.connect(str(market_db))
    try:
        conn.execute("create table stock_daily (ts_code text, trade_date text, close real)")
        conn.execute("create table trade_cal (cal_date text primary key, is_open integer)")
        conn.execute(
            "insert into stock_daily (ts_code, trade_date, close) values ('000001.SZ', '20260313', 10.0)"
        )
        conn.executemany(
            "insert into trade_cal (cal_date, is_open) values (?, 1)",
            [("20260313",), ("20260316",)],
        )
        conn.commit()
    finally:
        conn.close()


def _seed_runtime_state(app_db: Path) -> None:
    from app.db.init_db import init_db

    init_db(app_db)
    conn = sqlite3.connect(str(app_db))
    try:
        conn.execute(
            """
            insert into daily_merged_recommendations
            (
                trade_date, stock_code, final_action, total_score, merge_reason, risk_level,
                priority_rank, triggered_strategy_count, quality_status, execution_score,
                quality_summary, quality_reasons_json, risk_flags_json, is_watch_only, is_blocked
            )
            values
            (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?),
            (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            ,
            (
                "20260313",
                "000001.SZ",
                "买入",
                88.5,
                "多策略共振",
                "medium",
                1,
                2,
                "pass",
                86.0,
                "放行：趋势完整，量价配合正常。",
                json.dumps(
                    [{"rule_code": "trend_integrity", "message": "均线结构健康"}],
                    ensure_ascii=False,
                ),
                json.dumps([], ensure_ascii=False),
                0,
                0,
                "20260313",
                "000002.SZ",
                "观察",
                76.2,
                "量价配合尚可",
                "low",
                2,
                1,
                "watch",
                68.0,
                "观察：短期涨速偏快，建议等回踩或二次确认。",
                json.dumps(
                    [{"rule_code": "extended_breakout", "message": "短期涨速偏快"}],
                    ensure_ascii=False,
                ),
                json.dumps(["extended_breakout"], ensure_ascii=False),
                1,
                0,
            ),
        )
        conn.execute(
            """
            insert into push_batches
            (trade_date, batch_no, message_count, push_channel, push_status, payload_snapshot)
            values
            ('20260313', 1, 2, 'feishu', 'sent', '[]')
            """
        )
        conn.execute(
            """
            insert into daily_job_states
            (run_date, job_name, status, trade_date, message, payload_json, updated_at)
            values
            ('20260316', 'market_data_update', 'updated', '20260313', 'market ok', '{}', '2026-03-16 07:40:00'),
            ('20260316', 'daily_strategy_scan', 'prepared', '20260313', 'prepared 2 recommendations', '{}', '2026-03-16 07:50:00'),
            ('20260316', 'daily_recommendation_push', 'pushed', '20260313', 'pushed 1 batches', '{}', '2026-03-16 08:00:00'),
            ('20260315', 'market_data_update', 'failed', '20260312', 'token expired', '{}', '2026-03-15 07:40:00')
            """
        )
        conn.commit()
    finally:
        conn.close()


def _seed_strategy_management_state(app_db: Path) -> dict[str, int]:
    from engine.strategy_evaluation_store import StrategyEvaluationStore

    store = StrategyEvaluationStore(app_db)
    run_id = store.create_run(
        run_date="20260316",
        window_start="20250918",
        window_end="20260316",
        status="ready",
        is_success=True,
        summary_text="建议换入 1 条策略，换出 1 条策略",
    )
    store.save_results(
        run_id,
        [
            {
                "strategy_id": "buy_break_20__sell_close_atr",
                "strategy_name": "20日向上突破买入 + ATR利润保护止盈",
                "return_pct": 0.186,
                "win_rate": 0.64,
                "max_drawdown_pct": 0.052,
                "trade_count": 9,
                "avg_holding_days": 7.5,
                "avg_trade_return_pct": 0.031,
                "confidence_score": 0.82,
                "composite_score": 0.91,
                "rank_no": 1,
                "rank_delta": 2,
                "warning_flags": [],
                "eligible_for_top10": True,
            }
        ],
    )
    snapshot_id = store.save_snapshot(
        run_id,
        active_top10=["buy_two_day__sell_double_ma_5_60"],
        candidate_top10=["buy_break_20__sell_close_atr"],
        keep_list=[],
        add_list=["buy_break_20__sell_close_atr"],
        drop_list=["buy_two_day__sell_double_ma_5_60"],
        summary_text="建议用 20 日突破替换两连涨动量。",
    )
    return {"run_id": run_id, "snapshot_id": snapshot_id}


def test_health_endpoint_reports_current_runtime_state(tmp_path: Path, monkeypatch) -> None:
    from app.main import create_app
    import app.api.routes as routes

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _seed_market_db(market_db)
    _seed_runtime_state(app_db)

    monkeypatch.setattr(
        routes,
        "load_settings",
        lambda: SimpleNamespace(
            market_db_path=str(market_db),
            app_db_path=str(app_db),
            market_update_time="07:40",
            strategy_scan_time="07:50",
            daily_push_time="08:00",
        ),
    )

    response = get(create_app(), "/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["market_db_exists"] is True
    assert response.json()["app_db_exists"] is True
    assert response.json()["schedule"] == {
        "market_update_time": "07:40",
        "strategy_scan_time": "07:50",
        "daily_push_time": "08:00",
    }
    assert response.json()["data_mode"] == "refresh_local_db_then_scan_local_db"
    assert response.json()["latest_trade_date"] == "20260313"
    assert response.json()["today_recommendation_count"] == 2
    assert response.json()["today_push_batch_count"] == 1
    assert response.json()["recent_error"] == "token expired"
    assert response.json()["job_states"]["market_data_update"]["label"] == "已更新"
    assert response.json()["diagnosis_summary"] == "数据陈旧，今日推荐已阻断"
    assert response.json()["freshness_confidence"] == "high"
    assert response.json()["expected_trade_date"] == "20260316"
    assert response.json()["market_latest_trade_date"] == "20260313"
    assert response.json()["blocking_stage"] == "market_update"


def test_runtime_ops_endpoint_returns_operator_snapshot(tmp_path: Path, monkeypatch) -> None:
    from app.main import create_app
    import app.api.routes as routes

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _seed_market_db(market_db)
    _seed_runtime_state(app_db)

    monkeypatch.setattr(
        routes,
        "load_settings",
        lambda: SimpleNamespace(
            market_db_path=str(market_db),
            app_db_path=str(app_db),
            market_update_time="07:40",
            strategy_scan_time="07:50",
            daily_push_time="08:00",
        ),
    )

    response = get(create_app(), "/api/ops/runtime")

    assert response.status_code == 200
    payload = response.json()
    assert payload["overview"]["latest_trade_date"] == "20260313"
    assert payload["overview"]["service_status"] == "ok"
    assert payload["outputs"]["today_recommendation_count"] == 2
    assert payload["outputs"]["today_push_batch_count"] == 1
    assert payload["paths"]["market_db_exists"] is True
    assert payload["recent_error"] == "token expired"
    assert payload["today_jobs"][0]["job_name"] == "market_data_update"
    assert payload["diagnosis"]["diagnosis_code"] == "market_data_stale"
    assert payload["diagnosis"]["diagnosis_label"] == "数据陈旧，今日推荐已阻断"
    assert payload["diagnosis"]["recommended_action"] == "先修复更新问题并重跑行情更新"


def test_latest_recommendations_endpoint_returns_quality_snapshot(
    tmp_path: Path, monkeypatch
) -> None:
    from app.main import create_app
    import app.api.routes as routes

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _seed_market_db(market_db)
    _seed_runtime_state(app_db)

    monkeypatch.setattr(
        routes,
        "load_settings",
        lambda: SimpleNamespace(
            market_db_path=str(market_db),
            app_db_path=str(app_db),
            market_update_time="07:40",
            strategy_scan_time="07:50",
            daily_push_time="08:00",
        ),
    )

    response = get(create_app(), "/api/recommendations/latest")

    assert response.status_code == 200
    payload = response.json()
    assert payload["trade_date"] == "20260313"
    assert payload["summary"]["quality_counts"] == {"pass": 1, "watch": 1, "blocked": 0}
    assert payload["items"][0]["stock_code"] == "000001.SZ"
    assert payload["items"][0]["quality_status"] == "pass"
    assert payload["items"][0]["execution_score"] == 86.0
    assert payload["items"][0]["quality_summary"] == "放行：趋势完整，量价配合正常。"


def test_daily_run_endpoint_returns_job_result(monkeypatch) -> None:
    from app.main import create_app
    import app.api.routes as routes

    monkeypatch.setattr(
        routes,
        "run_daily_job",
        lambda: {"trade_date": "20260316", "merged_count": 3, "push_batches": 1},
    )

    response = post(create_app(), "/api/jobs/daily-run")

    assert response.status_code == 200
    assert response.json()["trade_date"] == "20260316"
    assert response.json()["merged_count"] == 3
    assert response.json()["push_batches"] == 1


def test_market_update_endpoint_calls_job_runner(monkeypatch) -> None:
    from app.main import create_app
    import app.api.routes as routes

    monkeypatch.setattr(
        routes,
        "run_market_update_job",
        lambda: {"status": "updated", "trade_date": "20260316"},
    )

    response = post(create_app(), "/api/jobs/market-update")

    assert response.status_code == 200
    assert response.json()["action"] == "market_update"
    assert response.json()["status"] == "ok"
    assert response.json()["result"]["status"] == "updated"


def test_strategy_scan_endpoint_calls_job_runner(monkeypatch) -> None:
    from app.main import create_app
    import app.api.routes as routes

    monkeypatch.setattr(
        routes,
        "run_strategy_scan_job",
        lambda: {"status": "prepared", "merged_count": 4},
    )

    response = post(create_app(), "/api/jobs/strategy-scan")

    assert response.status_code == 200
    assert response.json()["action"] == "strategy_scan"
    assert response.json()["status"] == "ok"
    assert response.json()["result"]["merged_count"] == 4


def test_push_endpoint_calls_job_runner(monkeypatch) -> None:
    from app.main import create_app
    import app.api.routes as routes

    monkeypatch.setattr(
        routes,
        "run_push_job",
        lambda: {"status": "pushed", "push_batches": 2},
    )

    response = post(create_app(), "/api/jobs/push")

    assert response.status_code == 200
    assert response.json()["action"] == "push"
    assert response.json()["status"] == "ok"
    assert response.json()["result"]["push_batches"] == 2


def test_backfill_endpoint_runs_backfill_with_configured_paths(tmp_path: Path, monkeypatch) -> None:
    from app.main import create_app
    import app.api.routes as routes

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _seed_market_db(market_db)
    app_db.write_text("", encoding="utf-8")

    monkeypatch.setattr(
        routes,
        "load_settings",
        lambda: SimpleNamespace(
            market_db_path=str(market_db),
            app_db_path=str(app_db),
            market_update_time="07:40",
            strategy_scan_time="07:50",
            daily_push_time="08:00",
        ),
    )
    monkeypatch.setattr(
        routes,
        "backfill_reviews",
        lambda market_db_path, app_db_path: {
            "market_db_path": str(market_db_path),
            "app_db_path": str(app_db_path),
            "positions_scanned": 2,
            "snapshots_created": 5,
            "reviews_created": 1,
        },
    )

    response = post(create_app(), "/api/jobs/backfill-reviews")

    assert response.status_code == 200
    assert response.json()["action"] == "backfill_reviews"
    assert response.json()["status"] == "ok"
    assert response.json()["result"]["positions_scanned"] == 2
    assert response.json()["result"]["snapshots_created"] == 5
    assert response.json()["result"]["reviews_created"] == 1
    assert response.json()["result"]["market_db_path"] == str(market_db)
    assert response.json()["result"]["app_db_path"] == str(app_db)


def test_strategy_evaluation_run_endpoint_returns_snapshot_summary(monkeypatch) -> None:
    from app.main import create_app
    import app.api.routes as routes

    monkeypatch.setattr(
        routes,
        "run_weekly_strategy_evaluation",
        lambda: {
            "status": "ready",
            "run_id": 7,
            "snapshot_id": 11,
            "summary_text": "建议换入 1 条策略，换出 1 条策略",
            "window_start": "20250918",
            "window_end": "20260316",
        },
    )

    response = post(create_app(), "/api/strategy-evaluations/run")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["run_id"] == 7
    assert response.json()["snapshot_id"] == 11
    assert response.json()["result"]["status"] == "ready"


def test_confirm_strategy_top10_snapshot_updates_effective_top10(
    tmp_path: Path, monkeypatch
) -> None:
    from app.main import create_app
    import app.api.routes as routes
    from engine.strategy_evaluation_store import StrategyEvaluationStore

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _seed_market_db(market_db)
    _seed_runtime_state(app_db)
    ids = _seed_strategy_management_state(app_db)

    monkeypatch.setattr(
        routes,
        "load_settings",
        lambda: SimpleNamespace(
            market_db_path=str(market_db),
            app_db_path=str(app_db),
            market_update_time="07:40",
            strategy_scan_time="07:50",
            daily_push_time="08:00",
        ),
    )

    response = post(
        create_app(),
        f"/api/strategy-top10/decisions/{ids['snapshot_id']}/confirm",
        json={"decision_note": "同意本周切换"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["snapshot_id"] == ids["snapshot_id"]
    assert response.json()["effective_top10"] == ["buy_break_20__sell_close_atr"]
    assert (
        StrategyEvaluationStore(app_db).load_latest_confirmed_top10()
        == ["buy_break_20__sell_close_atr"]
    )


@pytest.mark.filterwarnings("error:The 'app' shortcut is now deprecated.*:DeprecationWarning")
def test_health_endpoint_avoids_httpx_app_shortcut_deprecation(tmp_path: Path, monkeypatch) -> None:
    from app.main import create_app
    import app.api.routes as routes

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    market_db.write_text("", encoding="utf-8")
    app_db.write_text("", encoding="utf-8")

    monkeypatch.setattr(
        routes,
        "load_settings",
        lambda: SimpleNamespace(
            market_db_path=str(market_db),
            app_db_path=str(app_db),
            market_update_time="07:40",
            strategy_scan_time="07:50",
            daily_push_time="08:00",
        ),
    )

    response = get(create_app(), "/api/health")
    assert response.status_code == 200
