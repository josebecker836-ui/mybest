from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pandas as pd


def _settings(*, market_db: Path, app_db: Path, webhook: str = "") -> SimpleNamespace:
    return SimpleNamespace(
        market_db_path=str(market_db),
        app_db_path=str(app_db),
        feishu_webhook=webhook,
        app_base_url="http://localhost:8000",
    )


def _delivery_results(
    messages,
    *,
    failed_detail_batches: set[int] | None = None,
    fail_overview: bool = False,
):
    results = []
    failed_batches = failed_detail_batches or set()
    for sequence_no, message in enumerate(list(messages), start=1):
        message_kind = message["message_kind"]
        batch_no = int(message.get("batch_no", sequence_no))
        success = not (
            (message_kind == "overview" and fail_overview)
            or (message_kind == "detail" and batch_no in failed_batches)
        )
        results.append(
            {
                "sequence_no": sequence_no,
                "batch_no": batch_no,
                "message_kind": message_kind,
                "success": success,
                "error_message": "" if success else "mock delivery failed",
            }
        )
    return results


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
            "create table trade_cal (cal_date text primary key, is_open integer)"
        )
        conn.execute(
            "insert into stock_basic (ts_code, name, exchange, list_status, market) values ('000001.SZ', '平安银行', 'SZSE', 'L', '主板')"
        )
        rows = []
        basic_rows = []
        calendar_rows = []
        price = 10.0
        trade_dates = pd.bdate_range("2025-12-01", periods=90)
        for trade_day in trade_dates:
            trade_date = trade_day.strftime("%Y%m%d")
            price = price * 1.01
            prev = price / 1.01
            rows.append(("000001.SZ", trade_date, prev * 0.995, price, price * 1.01, prev * 0.99, 1000000.0, 5000000.0))
            basic_rows.append(("000001.SZ", trade_date, 2.0, 1.2))
            calendar_rows.append((trade_date, 1))
        conn.executemany("insert into stock_daily values (?, ?, ?, ?, ?, ?, ?, ?)", rows)
        conn.executemany("insert into daily_basic values (?, ?, ?, ?)", basic_rows)
        conn.executemany("insert into trade_cal values (?, ?)", calendar_rows)
        conn.commit()
    finally:
        conn.close()


def _write_strategy_catalog(path: Path, payload: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )


def _seed_confirmed_top10(app_db: Path, *, active_ids: list[str]) -> None:
    from engine.strategy_evaluation_store import StrategyEvaluationStore

    store = StrategyEvaluationStore(app_db)
    run_id = store.create_run(
        run_date="20260317",
        window_start="20250918",
        window_end="20260316",
        status="ready",
        is_success=True,
        summary_text="seed",
    )
    snapshot_id = store.save_snapshot(
        run_id,
        active_top10=["s1", "s2", "s3"],
        candidate_top10=active_ids,
        keep_list=[],
        add_list=active_ids,
        drop_list=["s1", "s2", "s3"],
        summary_text="seed",
    )
    store.confirm_snapshot(
        snapshot_id,
        effective_top10=active_ids,
        decision_note="confirmed for test",
    )


def _seed_strategy_quality_results(
    app_db: Path,
    *,
    results: list[dict[str, object]],
) -> None:
    from engine.strategy_evaluation_store import StrategyEvaluationStore

    store = StrategyEvaluationStore(app_db)
    run_id = store.create_run(
        run_date="20260317",
        window_start="20250918",
        window_end="20260316",
        status="ready",
        is_success=True,
        summary_text="quality-seed",
    )
    store.save_results(run_id, results)


def _quality_test_signals() -> list[object]:
    from engine.signal_runner import StrategySignal

    payloads = [
        ("000001.SZ", "平安银行", "s1", "趋势突破", 9.2, 0.018, 1.35),
        ("000001.SZ", "平安银行", "s2", "多头回踩", 8.8, 0.018, 1.35),
        ("000002.SZ", "万科A", "s3", "短线突破", 8.5, 0.082, 1.80),
        ("000002.SZ", "万科A", "s4", "回踩确认", 8.1, 0.082, 1.80),
        ("000003.SZ", "国农科技", "s5", "强势追涨", 8.4, 0.135, 1.90),
        ("000003.SZ", "国农科技", "s6", "突破跟随", 8.0, 0.135, 1.90),
    ]
    signals: list[object] = []
    for stock_code, stock_name, strategy_id, strategy_name, score, recent_return_3d, volume_ratio in payloads:
        signal = StrategySignal(
            trade_date="20260317",
            stock_code=stock_code,
            stock_name=stock_name,
            strategy_id=strategy_id,
            raw_action="买入",
            reason_score=score,
            reason_text=f"{strategy_name} 测试信号",
            chart_payload_path="",
            features_json=json.dumps(
                {
                    "trend_above_ma20": True,
                    "trend_above_ma60": True,
                    "recent_return_3d": recent_return_3d,
                    "volume_ratio": volume_ratio,
                },
                ensure_ascii=False,
            ),
        )
        signal.strategy_name = strategy_name
        signals.append(signal)
    return signals


def test_daily_job_updates_data_runs_strategies_and_pushes(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    fake_settings = _settings(market_db=market_db, app_db=app_db)

    project_root = Path(mod.__file__).resolve().parents[1]
    copied_script = project_root / "integrations" / "market_data" / "copied_update_data.py"
    copied_script.parent.mkdir(parents=True, exist_ok=True)
    copied_script.write_text("print('ok')\n", encoding="utf-8")

    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)
    monkeypatch.setattr(mod, "run_market_update", lambda path: (True, "ok"))
    monkeypatch.setattr(mod.FeishuClient, "send_batches", lambda self, batches: _delivery_results(batches))

    result = mod.run_daily_job()
    assert result["status"] == "ready"
    assert result["update_ok"] is True
    assert result["raw_signal_count"] >= 1
    assert result["merged_count"] >= 1
    assert result["push_batches"] >= 1
    assert result["expected_push_batches"] >= 1
    assert result["push"]["overview_sent"] is True
    assert result["push"]["detail_sent_count"] == result["expected_push_batches"]
    assert result["push"]["detail_failed_count"] == 0

    conn = sqlite3.connect(str(app_db))
    try:
        merged_rows = conn.execute(
            """
            select quality_status, execution_score, quality_summary, risk_flags_json
            from daily_merged_recommendations
            order by priority_rank asc, stock_code asc
            """
        ).fetchall()
        audit_count = conn.execute(
            "select count(*) from recommendation_quality_audits"
        ).fetchone()[0]
    finally:
        conn.close()

    assert merged_rows
    assert audit_count == len(merged_rows)
    assert all(row[0] in {"pass", "watch", "blocked"} for row in merged_rows)
    assert all(float(row[1] or 0.0) >= 0.0 for row in merged_rows)
    assert all(str(row[2] or "").strip() for row in merged_rows)
    assert all("evaluation_incomplete" not in str(row[3] or "") for row in merged_rows)


def test_strategy_scan_job_renumbers_priority_after_quality_ordering(
    tmp_path: Path,
    monkeypatch,
):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)
    _seed_strategy_quality_results(
        app_db,
        results=[
            {
                "strategy_id": "s1",
                "strategy_name": "趋势突破",
                "confidence_score": 0.82,
                "eligible_for_top10": True,
            },
            {
                "strategy_id": "s2",
                "strategy_name": "多头回踩",
                "confidence_score": 0.79,
                "eligible_for_top10": True,
            },
            {
                "strategy_id": "s3",
                "strategy_name": "短线突破",
                "confidence_score": 0.76,
                "eligible_for_top10": True,
            },
            {
                "strategy_id": "s4",
                "strategy_name": "回踩确认",
                "confidence_score": 0.74,
                "eligible_for_top10": True,
            },
            {
                "strategy_id": "s5",
                "strategy_name": "强势追涨",
                "confidence_score": 0.72,
                "eligible_for_top10": True,
            },
            {
                "strategy_id": "s6",
                "strategy_name": "突破跟随",
                "confidence_score": 0.70,
                "eligible_for_top10": True,
            },
        ],
    )

    fake_settings = _settings(market_db=market_db, app_db=app_db)

    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)
    monkeypatch.setattr(mod, "run_market_update", lambda path: (True, "ok"))
    monkeypatch.setattr(mod, "fetch_latest_trade_date", lambda *_: "20260317")
    monkeypatch.setattr(mod, "run_daily_strategy_scan", lambda *_: _quality_test_signals())
    monkeypatch.setattr(
        mod,
        "build_stock_chart_payload",
        lambda *args, **kwargs: "storage/charts/test.json",
    )
    monkeypatch.setattr(mod, "_update_positions_and_snapshots", lambda *_: None)

    result = mod.run_strategy_scan_job(run_date="20260317")

    conn = sqlite3.connect(str(app_db))
    try:
        merged_rows = conn.execute(
            """
            select stock_code, quality_status, priority_rank, is_blocked
            from daily_merged_recommendations
            where trade_date = ?
            order by priority_rank asc, stock_code asc
            """,
            ("20260317",),
        ).fetchall()
        audits = conn.execute(
            """
            select stock_code, quality_status, blocked_from_main_list
            from recommendation_quality_audits
            where trade_date = ?
            order by blocked_from_main_list asc, execution_score desc, id asc
            """,
            ("20260317",),
        ).fetchall()
    finally:
        conn.close()

    assert result["status"] == "prepared"
    assert result["merged_count"] == 3
    assert merged_rows == [
        ("000001.SZ", "pass", 1, 0),
        ("000002.SZ", "watch", 2, 0),
        ("000003.SZ", "blocked", 3, 1),
    ]
    assert audits == [
        ("000001.SZ", "pass", 0),
        ("000002.SZ", "watch", 0),
        ("000003.SZ", "blocked", 1),
    ]


def test_daily_job_stops_and_alerts_when_market_update_fails(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    fake_settings = _settings(
        market_db=market_db,
        app_db=app_db,
        webhook="https://example.invalid/webhook",
    )

    alerts: list[str] = []

    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)
    monkeypatch.setattr(mod, "run_market_update", lambda path: (False, "network down"))
    monkeypatch.setattr(
        mod,
        "fetch_latest_trade_date",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("should not fetch trade date after update failure")),
    )
    monkeypatch.setattr(
        mod,
        "run_daily_strategy_scan",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("should not run strategies after update failure")),
    )
    monkeypatch.setattr(mod.FeishuClient, "send_text", lambda self, text: alerts.append(text) or True)
    monkeypatch.setattr(
        mod.FeishuClient,
        "send_batches",
        lambda self, batches: (_ for _ in ()).throw(AssertionError("should not send recommendation batches after update failure")),
    )

    result = mod.run_daily_job()

    assert result == {
        "status": "failed",
        "update_ok": False,
        "update_message": "network down",
        "trade_date": None,
        "raw_signal_count": 0,
        "merged_count": 0,
        "push_batches": 0,
        "alert_sent": True,
    }
    assert alerts == ["A股推荐任务失败：行情数据更新失败，原因：network down"]

    conn = sqlite3.connect(str(app_db))
    try:
        assert conn.execute("select count(*) from daily_strategy_signals").fetchone()[0] == 0
        assert conn.execute("select count(*) from daily_merged_recommendations").fetchone()[0] == 0
        assert conn.execute("select count(*) from push_batches").fetchone()[0] == 0
        assert conn.execute("select count(*) from push_items").fetchone()[0] == 0
    finally:
        conn.close()


def test_daily_job_rerun_overwrites_same_day_outputs(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    fake_settings = _settings(market_db=market_db, app_db=app_db)

    project_root = Path(mod.__file__).resolve().parents[1]
    copied_script = project_root / "integrations" / "market_data" / "copied_update_data.py"
    copied_script.parent.mkdir(parents=True, exist_ok=True)
    copied_script.write_text("print('ok')\n", encoding="utf-8")

    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)
    monkeypatch.setattr(mod, "run_market_update", lambda path: (True, "ok"))
    monkeypatch.setattr(mod.FeishuClient, "send_batches", lambda self, batches: _delivery_results(batches))

    first_run = mod.run_daily_job()

    conn = sqlite3.connect(str(app_db))
    try:
        first_actions = conn.execute(
            """
            select stock_code, final_action
            from daily_merged_recommendations
            where trade_date = ?
            order by stock_code
            """,
            (first_run["trade_date"],),
        ).fetchall()
    finally:
        conn.close()

    second_run = mod.run_daily_job()

    conn = sqlite3.connect(str(app_db))
    try:
        signal_count = conn.execute("select count(*) from daily_strategy_signals").fetchone()[0]
        merged_count = conn.execute("select count(*) from daily_merged_recommendations").fetchone()[0]
        push_batch_count = conn.execute("select count(*) from push_batches").fetchone()[0]
        push_item_count = conn.execute("select count(*) from push_items").fetchone()[0]
        second_actions = conn.execute(
            """
            select stock_code, final_action
            from daily_merged_recommendations
            where trade_date = ?
            order by stock_code
            """,
            (second_run["trade_date"],),
        ).fetchall()
    finally:
        conn.close()

    assert first_run["trade_date"] == second_run["trade_date"]
    assert second_actions == first_actions
    assert signal_count == first_run["raw_signal_count"]
    assert merged_count == first_run["merged_count"]
    assert push_batch_count == first_run["expected_push_batches"] + 1
    assert push_item_count == first_run["merged_count"]


def test_strategy_scan_job_prepares_recommendations_without_pushing(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    fake_settings = _settings(market_db=market_db, app_db=app_db)

    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)
    monkeypatch.setattr(mod, "run_market_update", lambda path: (True, "ok"))
    monkeypatch.setattr(
        mod.FeishuClient,
        "send_batches",
        lambda self, batches: (_ for _ in ()).throw(AssertionError("scan job should not push")),
    )

    result = mod.run_strategy_scan_job(run_date="20260316")

    assert result["status"] == "prepared"
    assert result["update_ok"] is True
    assert result["raw_signal_count"] >= 1
    assert result["merged_count"] >= 1
    assert result["push_batches"] == 0


def test_push_job_sends_existing_prepared_recommendations_without_rerunning_scan(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    fake_settings = _settings(market_db=market_db, app_db=app_db)

    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)
    monkeypatch.setattr(mod, "run_market_update", lambda path: (True, "ok"))
    monkeypatch.setattr(mod.FeishuClient, "send_batches", lambda self, batches: _delivery_results(batches))

    prepared = mod.run_strategy_scan_job(run_date="20260316")
    assert prepared["merged_count"] >= 1

    monkeypatch.setattr(
        mod,
        "run_daily_strategy_scan",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("push job should not rerun strategy scan")),
    )

    result = mod.run_push_job(run_date="20260316")

    assert result["status"] == "ready"
    assert result["trade_date"] == prepared["trade_date"]
    assert result["push_batches"] >= 1
    assert result["push"]["overview_sent"] is True
    assert result["push"]["detail_sent_count"] == result["expected_push_batches"]


def test_push_job_skips_without_same_day_prepared_recommendations(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    fake_settings = _settings(market_db=market_db, app_db=app_db)

    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)
    monkeypatch.setattr(
        mod.FeishuClient,
        "send_batches",
        lambda self, batches: (_ for _ in ()).throw(AssertionError("push job should not send stale recommendations")),
    )

    result = mod.run_push_job(run_date="20260316")

    assert result["status"] == "skipped"
    assert result["reason"] == "no_prepared_recommendations"
    assert result["push_batches"] == 0


def test_push_job_empty_day_sends_overview_only(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    fake_settings = _settings(market_db=market_db, app_db=app_db)

    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)
    mod._save_job_state(
        app_db,
        run_date="20260316",
        job_name=mod.JOB_STRATEGY_SCAN,
        status="prepared",
        trade_date="20260316",
        message="prepared 0 recommendations",
        payload={
            "status": "prepared",
            "run_date": "20260316",
            "trade_date": "20260316",
            "raw_signal_count": 0,
            "merged_count": 0,
            "update_ok": True,
            "update_message": "ok",
        },
    )
    monkeypatch.setattr(mod, "_load_prepared_recommendations", lambda *args, **kwargs: [])
    monkeypatch.setattr(mod.FeishuClient, "send_batches", lambda self, batches: _delivery_results(batches))

    result = mod.run_push_job(run_date="20260316")

    assert result["status"] == "empty"
    assert result["push_batches"] == 0
    assert result["expected_push_batches"] == 0
    assert result["push"]["overview_sent"] is True
    assert result["push"]["detail_sent_count"] == 0
    assert result["push"]["detail_failed_count"] == 0

    conn = sqlite3.connect(str(app_db))
    try:
        push_batches = conn.execute(
            "select batch_no, message_kind, push_status from push_batches where trade_date = ? order by id",
            ("20260316",),
        ).fetchall()
    finally:
        conn.close()

    assert push_batches == [(0, "overview", "success")]


def test_strategy_scan_job_blocks_when_market_data_is_stale(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    conn = sqlite3.connect(str(market_db))
    try:
        conn.execute("delete from stock_daily where trade_date > ?", ("20260313",))
        conn.execute("delete from daily_basic where trade_date > ?", ("20260313",))
        conn.execute("insert or ignore into trade_cal (cal_date, is_open) values ('20260316', 1)")
        conn.commit()
    finally:
        conn.close()

    fake_settings = _settings(market_db=market_db, app_db=app_db)

    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)
    monkeypatch.setattr(mod, "run_market_update", lambda path: (True, "ok"))
    monkeypatch.setattr(
        mod,
        "run_daily_strategy_scan",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("stale market data should block strategy scan")),
    )
    monkeypatch.setattr(mod.FeishuClient, "send_batches", lambda self, batches: _delivery_results(batches))

    result = mod.run_daily_job(run_date="20260316")

    assert result["status"] == "blocked"
    assert result["reason"] == "market_data_stale"
    assert result["trade_date"] == "20260313"
    assert result["raw_signal_count"] == 0
    assert result["merged_count"] == 0
    assert result["push_batches"] == 0
    assert result["push"]["overview_sent"] is True
    assert result["push"]["detail_sent_count"] == 0

    conn = sqlite3.connect(str(app_db))
    try:
        scan_row = conn.execute(
            """
            select status, message
            from daily_job_states
            where run_date = ? and job_name = 'daily_strategy_scan'
            """,
            ("20260316",),
        ).fetchone()
        push_row = conn.execute(
            """
            select status, message
            from daily_job_states
            where run_date = ? and job_name = 'daily_recommendation_push'
            """,
            ("20260316",),
        ).fetchone()
        push_batches = conn.execute(
            "select batch_no, message_kind, push_status from push_batches where trade_date = ? order by id",
            ("20260313",),
        ).fetchall()
    finally:
        conn.close()

    assert scan_row == ("blocked", "market_data_stale")
    assert push_row == ("blocked", "market_data_stale")
    assert push_batches == [(0, "overview", "success")]


def test_push_job_marks_partial_when_only_some_batches_are_sent(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    fake_settings = _settings(market_db=market_db, app_db=app_db)

    prepared_rows = [
        {
            "trade_date": "20260316",
            "stock_code": f"{index:06d}.SZ",
            "stock_name": f"测试{index}",
            "final_action": "买入",
            "total_score": 80.0 - index,
            "merge_reason": "测试推荐",
            "risk_level": "medium",
            "priority_rank": index,
            "triggered_strategy_count": 2,
            "strategy_names": ["s1", "s2"],
            "detail_path": f"/stocks/{index:06d}.SZ",
        }
        for index in range(1, 7)
    ]

    monkeypatch.setattr(mod, "load_settings", lambda: fake_settings)
    mod._save_job_state(
        app_db,
        run_date="20260316",
        job_name=mod.JOB_STRATEGY_SCAN,
        status="prepared",
        trade_date="20260316",
        message="prepared 6 recommendations",
        payload={
            "status": "prepared",
            "run_date": "20260316",
            "trade_date": "20260316",
            "raw_signal_count": 6,
            "merged_count": 6,
            "update_ok": True,
            "update_message": "ok",
        },
    )
    monkeypatch.setattr(mod, "_load_prepared_recommendations", lambda *args, **kwargs: prepared_rows)
    monkeypatch.setattr(
        mod.FeishuClient,
        "send_batches",
        lambda self, batches: _delivery_results(batches, failed_detail_batches={2}),
    )

    result = mod.run_push_job(run_date="20260316")

    assert result["status"] == "partial"
    assert result["trade_date"] == "20260316"
    assert result["push_batches"] == 1
    assert result["expected_push_batches"] == 2
    assert result["merged_count"] == 6
    assert result["push"]["overview_sent"] is True
    assert result["push"]["detail_sent_count"] == 1
    assert result["push"]["detail_failed_count"] == 1

    conn = sqlite3.connect(str(app_db))
    try:
        push_state = conn.execute(
            """
            select status, message
            from daily_job_states
            where run_date = ? and job_name = 'daily_recommendation_push'
            """,
            ("20260316",),
        ).fetchone()
        push_batches = conn.execute(
            "select batch_no, message_kind, push_status from push_batches where trade_date = ? order by batch_no",
            ("20260316",),
        ).fetchall()
    finally:
        conn.close()

    assert push_state == ("partial", "detail delivered 1/2 batches")
    assert push_batches == [(0, "overview", "success"), (1, "detail", "success"), (2, "detail", "failed")]


def test_prepare_recommendations_uses_latest_confirmed_top10(
    tmp_path: Path,
    monkeypatch,
):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)
    _seed_confirmed_top10(app_db, active_ids=["s9", "s7", "s3"])

    project_root = tmp_path / "project"
    _write_strategy_catalog(
        project_root / "config" / "strategy_catalog.json",
        [
            {
                "strategy_id": "s1",
                "strategy_name": "静态策略一",
                "buy_rule_text": "买一",
                "sell_rule_text": "卖一",
                "enabled": True,
                "priority_weight": 1.0,
            },
            {
                "strategy_id": "s2",
                "strategy_name": "静态策略二",
                "buy_rule_text": "买二",
                "sell_rule_text": "卖二",
                "enabled": True,
                "priority_weight": 0.9,
            },
            {
                "strategy_id": "s3",
                "strategy_name": "静态策略三",
                "buy_rule_text": "买三",
                "sell_rule_text": "卖三",
                "enabled": True,
                "priority_weight": 0.8,
            },
        ],
    )
    _write_strategy_catalog(
        project_root / "config" / "strategy_candidate_pool.json",
        [
            {
                "strategy_id": "s9",
                "strategy_name": "候选策略九",
                "buy_rule_text": "买九",
                "sell_rule_text": "卖九",
                "enabled": True,
                "priority_weight": 1.0,
            },
            {
                "strategy_id": "s7",
                "strategy_name": "候选策略七",
                "buy_rule_text": "买七",
                "sell_rule_text": "卖七",
                "enabled": True,
                "priority_weight": 0.95,
            },
            {
                "strategy_id": "s3",
                "strategy_name": "候选策略三",
                "buy_rule_text": "买三",
                "sell_rule_text": "卖三",
                "enabled": True,
                "priority_weight": 0.8,
            },
        ],
    )

    captured_catalog_ids: list[str] = []
    fake_settings = _settings(market_db=market_db, app_db=app_db)

    monkeypatch.setattr(mod, "PROJECT_ROOT", project_root)
    monkeypatch.setattr(mod, "fetch_latest_trade_date", lambda *_: "20260316")

    def fake_run_daily_strategy_scan(_market_db_path, strategy_catalog_path, _trade_date):
        payload = json.loads(Path(strategy_catalog_path).read_text(encoding="utf-8"))
        captured_catalog_ids.extend(item["strategy_id"] for item in payload)
        return []

    monkeypatch.setattr(mod, "run_daily_strategy_scan", fake_run_daily_strategy_scan)

    result = mod._prepare_recommendations(
        fake_settings,
        run_date="20260316",
        update_message="ok",
    )

    assert result["status"] == "prepared"
    assert captured_catalog_ids == ["s9", "s7", "s3"]


def test_prepare_recommendations_falls_back_to_static_catalog_without_decision(
    tmp_path: Path,
    monkeypatch,
):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    market_db = tmp_path / "market.db"
    app_db = tmp_path / "app.db"
    _build_market_db(market_db)
    init_db(app_db)

    project_root = tmp_path / "project"
    _write_strategy_catalog(
        project_root / "config" / "strategy_catalog.json",
        [
            {
                "strategy_id": "s1",
                "strategy_name": "静态策略一",
                "buy_rule_text": "买一",
                "sell_rule_text": "卖一",
                "enabled": True,
                "priority_weight": 1.0,
            },
            {
                "strategy_id": "s2",
                "strategy_name": "静态策略二",
                "buy_rule_text": "买二",
                "sell_rule_text": "卖二",
                "enabled": True,
                "priority_weight": 0.9,
            },
            {
                "strategy_id": "s3",
                "strategy_name": "静态策略三",
                "buy_rule_text": "买三",
                "sell_rule_text": "卖三",
                "enabled": True,
                "priority_weight": 0.8,
            },
        ],
    )
    _write_strategy_catalog(
        project_root / "config" / "strategy_candidate_pool.json",
        [
            {
                "strategy_id": "s9",
                "strategy_name": "候选策略九",
                "buy_rule_text": "买九",
                "sell_rule_text": "卖九",
                "enabled": True,
                "priority_weight": 1.0,
            }
        ],
    )

    captured_catalog_ids: list[str] = []
    fake_settings = _settings(market_db=market_db, app_db=app_db)

    monkeypatch.setattr(mod, "PROJECT_ROOT", project_root)
    monkeypatch.setattr(mod, "fetch_latest_trade_date", lambda *_: "20260316")

    def fake_run_daily_strategy_scan(_market_db_path, strategy_catalog_path, _trade_date):
        payload = json.loads(Path(strategy_catalog_path).read_text(encoding="utf-8"))
        captured_catalog_ids.extend(item["strategy_id"] for item in payload)
        return []

    monkeypatch.setattr(mod, "run_daily_strategy_scan", fake_run_daily_strategy_scan)

    result = mod._prepare_recommendations(
        fake_settings,
        run_date="20260316",
        update_message="ok",
    )

    assert result["status"] == "prepared"
    assert captured_catalog_ids == ["s1", "s2", "s3"]


def test_build_push_snapshot_uses_effective_catalog_strategy_names(
    tmp_path: Path,
    monkeypatch,
):
    from app.db.init_db import init_db
    from scripts import run_daily_job as mod

    app_db = tmp_path / "app.db"
    init_db(app_db)
    _seed_confirmed_top10(app_db, active_ids=["s9"])

    project_root = tmp_path / "project"
    _write_strategy_catalog(
        project_root / "config" / "strategy_catalog.json",
        [
            {
                "strategy_id": "s1",
                "strategy_name": "静态策略一",
                "buy_rule_text": "买一",
                "sell_rule_text": "卖一",
                "enabled": True,
                "priority_weight": 1.0,
            }
        ],
    )
    _write_strategy_catalog(
        project_root / "config" / "strategy_candidate_pool.json",
        [
            {
                "strategy_id": "s9",
                "strategy_name": "候选策略九",
                "buy_rule_text": "买九",
                "sell_rule_text": "卖九",
                "enabled": True,
                "priority_weight": 1.0,
            }
        ],
    )

    fake_settings = _settings(market_db=tmp_path / "market.db", app_db=app_db)
    monkeypatch.setattr(mod, "PROJECT_ROOT", project_root)

    snapshot = mod._build_push_snapshot(
        fake_settings,
        trade_date="20260316",
        rows=[
            {
                "trade_date": "20260316",
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "买入",
                "priority_rank": 1,
                "triggered_strategy_count": 1,
                "total_score": 88.0,
                "merge_reason": "测试原因",
                "risk_level": "medium",
                "triggered_strategy_ids": ["s9"],
            }
        ],
        status="ready",
    )

    assert snapshot["items"][0]["strategy_names"] == ["候选策略九"]
