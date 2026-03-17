from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest


def _facts(**overrides: object) -> dict[str, object]:
    facts: dict[str, object] = {
        "run_date": "20260316",
        "market_update_status": "",
        "scan_status": "",
        "push_status": "",
        "expected_trade_date": "",
        "market_latest_trade_date": "",
        "prepared_trade_date": "",
        "pushed_trade_date": "",
        "recommendation_count": 0,
        "expected_push_batches": 0,
        "actual_push_batches": 0,
        "recent_error": "",
        "freshness_confidence": "low",
    }
    facts.update(overrides)
    return facts


def _build_market_db(
    db_path: Path,
    *,
    latest_trade_date: str,
    expected_trade_date: str,
) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("create table stock_daily (ts_code text, trade_date text, close real)")
        conn.execute("create table trade_cal (cal_date text primary key, is_open integer)")
        conn.execute(
            "insert into stock_daily (ts_code, trade_date, close) values ('000001.SZ', ?, 10.0)",
            (latest_trade_date,),
        )
        trade_dates = sorted({latest_trade_date, expected_trade_date})
        conn.executemany(
            "insert into trade_cal (cal_date, is_open) values (?, 1)",
            [(trade_date,) for trade_date in trade_dates],
        )
        conn.commit()
    finally:
        conn.close()


def _build_app_db(
    db_path: Path,
    *,
    run_date: str,
    trade_date: str,
    recommendation_count: int,
    push_batches: int,
) -> None:
    from app.db.init_db import init_db

    init_db(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            insert into daily_job_states
            (run_date, job_name, status, trade_date, message, payload_json, updated_at)
            values
            (?, 'market_data_update', 'updated', ?, 'market ok', '{}', '2026-03-16 07:40:00'),
            (?, 'daily_strategy_scan', 'prepared', ?, 'prepared rows', '{}', '2026-03-16 07:50:00'),
            (?, 'daily_recommendation_push', 'pushed', ?, 'pushed rows', '{}', '2026-03-16 08:00:00')
            """,
            (run_date, trade_date, run_date, trade_date, run_date, trade_date),
        )
        for rank in range(1, recommendation_count + 1):
            conn.execute(
                """
                insert into daily_merged_recommendations
                (trade_date, stock_code, final_action, total_score, merge_reason, risk_level, priority_rank, triggered_strategy_count)
                values (?, ?, '买入', 80.0, '测试', 'medium', ?, 2)
                """,
                (trade_date, f"{rank:06d}.SZ", rank),
            )
        if push_batches >= 0:
            conn.execute(
                """
                insert into push_batches
                (trade_date, batch_no, message_kind, message_count, push_channel, push_status, payload_snapshot)
                values (?, 0, 'overview', 1, 'feishu', 'success', '{}')
                """,
                (trade_date,),
            )
        for batch_no in range(1, push_batches + 1):
            conn.execute(
                """
                insert into push_batches
                (trade_date, batch_no, message_kind, message_count, push_channel, push_status, payload_snapshot)
                values (?, ?, 'detail', 5, 'feishu', 'success', '[]')
                """,
                (trade_date, batch_no),
            )
        conn.commit()
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("facts", "expected_code"),
    [
        (_facts(), "waiting_update"),
        (_facts(market_update_status="failed"), "update_failed"),
        (
            _facts(
                market_update_status="updated",
                expected_trade_date="20260316",
                market_latest_trade_date="20260313",
                freshness_confidence="high",
            ),
            "market_data_stale",
        ),
        (
            _facts(
                market_update_status="updated",
                expected_trade_date="20260316",
                market_latest_trade_date="20260316",
                freshness_confidence="high",
                scan_status="failed",
            ),
            "scan_failed",
        ),
        (
            _facts(
                market_update_status="updated",
                expected_trade_date="20260316",
                market_latest_trade_date="20260316",
                freshness_confidence="high",
                scan_status="prepared",
                recommendation_count=0,
                push_status="skipped",
            ),
            "no_signal_normal",
        ),
        (
            _facts(
                market_update_status="updated",
                expected_trade_date="20260316",
                market_latest_trade_date="20260316",
                freshness_confidence="high",
                scan_status="prepared",
                prepared_trade_date="20260316",
                recommendation_count=2,
            ),
            "ready_to_push",
        ),
        (
            _facts(
                market_update_status="updated",
                expected_trade_date="20260316",
                market_latest_trade_date="20260316",
                freshness_confidence="high",
                scan_status="prepared",
                prepared_trade_date="20260316",
                recommendation_count=6,
                push_status="partial",
                expected_push_batches=2,
                actual_push_batches=1,
            ),
            "push_failed",
        ),
        (
            _facts(
                market_update_status="updated",
                expected_trade_date="20260316",
                market_latest_trade_date="20260316",
                freshness_confidence="high",
                scan_status="prepared",
                prepared_trade_date="20260316",
                recommendation_count=6,
                push_status="pushed",
                pushed_trade_date="20260316",
                expected_push_batches=2,
                actual_push_batches=2,
            ),
            "ready",
        ),
    ],
)
def test_build_runtime_diagnosis_returns_expected_code(
    facts: dict[str, object],
    expected_code: str,
) -> None:
    from engine.runtime_diagnosis import build_runtime_diagnosis

    diagnosis = build_runtime_diagnosis(facts=facts)

    assert diagnosis["diagnosis_code"] == expected_code


def test_build_runtime_diagnosis_marks_stale_data_as_blocking() -> None:
    from engine.runtime_diagnosis import build_runtime_diagnosis

    diagnosis = build_runtime_diagnosis(
        facts=_facts(
            market_update_status="updated",
            expected_trade_date="20260316",
            market_latest_trade_date="20260313",
            freshness_confidence="high",
        )
    )

    assert diagnosis["diagnosis_label"] == "数据陈旧，今日推荐已阻断"
    assert diagnosis["blocking_stage"] == "market_update"
    assert diagnosis["can_retry_update"] is True
    assert diagnosis["can_retry_scan"] is False
    assert diagnosis["can_retry_push"] is False


def test_build_runtime_diagnosis_does_not_report_stale_without_confidence() -> None:
    from engine.runtime_diagnosis import build_runtime_diagnosis

    diagnosis = build_runtime_diagnosis(
        facts=_facts(
            market_update_status="updated",
            market_latest_trade_date="20260313",
            freshness_confidence="low",
        )
    )

    assert diagnosis["freshness_confidence"] == "low"
    assert diagnosis["diagnosis_code"] != "market_data_stale"


def test_load_runtime_diagnosis_reads_ready_state_from_sqlite(tmp_path: Path) -> None:
    from engine.runtime_diagnosis import load_runtime_diagnosis

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(
        market_db,
        latest_trade_date="20260316",
        expected_trade_date="20260316",
    )
    _build_app_db(
        app_db,
        run_date="20260316",
        trade_date="20260316",
        recommendation_count=6,
        push_batches=2,
    )

    diagnosis = load_runtime_diagnosis(
        app_db_path=app_db,
        market_db_path=market_db,
        run_date="20260316",
    )

    assert diagnosis["diagnosis_code"] == "ready"
    assert diagnosis["freshness_confidence"] == "high"
    assert diagnosis["expected_trade_date"] == "20260316"
    assert diagnosis["market_latest_trade_date"] == "20260316"
    assert diagnosis["recommendation_count"] == 6
    assert diagnosis["expected_push_batches"] == 2
    assert diagnosis["actual_push_batches"] == 2


def test_load_runtime_diagnosis_counts_only_detail_push_batches(tmp_path: Path) -> None:
    from engine.runtime_diagnosis import load_runtime_diagnosis

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(
        market_db,
        latest_trade_date="20260316",
        expected_trade_date="20260316",
    )
    _build_app_db(
        app_db,
        run_date="20260316",
        trade_date="20260316",
        recommendation_count=5,
        push_batches=1,
    )

    conn = sqlite3.connect(str(app_db))
    try:
        conn.execute(
            """
            insert into push_batches
            (trade_date, batch_no, message_kind, message_count, push_channel, push_status, payload_snapshot)
            values (?, 2, 'detail', 5, 'feishu', 'failed', '[]')
            """,
            ("20260316",),
        )
        conn.commit()
    finally:
        conn.close()

    diagnosis = load_runtime_diagnosis(
        app_db_path=app_db,
        market_db_path=market_db,
        run_date="20260316",
    )

    assert diagnosis["actual_push_batches"] == 1


def test_load_runtime_diagnosis_reports_stale_market_data(tmp_path: Path) -> None:
    from engine.runtime_diagnosis import load_runtime_diagnosis

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(
        market_db,
        latest_trade_date="20260313",
        expected_trade_date="20260316",
    )
    _build_app_db(
        app_db,
        run_date="20260316",
        trade_date="20260313",
        recommendation_count=0,
        push_batches=0,
    )

    diagnosis = load_runtime_diagnosis(
        app_db_path=app_db,
        market_db_path=market_db,
        run_date="20260316",
    )

    assert diagnosis["diagnosis_code"] == "market_data_stale"
    assert diagnosis["expected_trade_date"] == "20260316"
    assert diagnosis["market_latest_trade_date"] == "20260313"
