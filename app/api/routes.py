from __future__ import annotations

import json
from pathlib import Path
import sqlite3

from fastapi import APIRouter, Body, HTTPException

from app.web.presenters import (
    build_runtime_ops_view,
    build_runtime_snapshot,
    load_strategy_catalog,
)
from config.settings import load_settings
from engine.recommendation_snapshot import build_recommendation_snapshot
from engine.strategy_evaluation_store import StrategyEvaluationStore
from scripts.backfill_reviews import backfill_reviews
from scripts.run_daily_job import (
    DATA_MODE,
    run_daily_job,
    run_market_update_job,
    run_push_job,
    run_strategy_scan_job,
)
from scripts.run_weekly_strategy_evaluation import run_weekly_strategy_evaluation


router = APIRouter(prefix="/api", tags=["operations"])


def _load_json_list(value: str | None) -> list[object]:
    if not value:
        return []
    try:
        loaded = json.loads(value)
    except json.JSONDecodeError:
        return []
    return loaded if isinstance(loaded, list) else []


def _load_latest_recommendation_snapshot_inputs(
    app_db_path: str | Path,
) -> tuple[str | None, list[dict[str, object]], list[sqlite3.Row]]:
    conn = sqlite3.connect(str(app_db_path))
    try:
        conn.row_factory = sqlite3.Row
        trade_date_row = conn.execute(
            "select max(trade_date) as trade_date from daily_merged_recommendations"
        ).fetchone()
        trade_date = trade_date_row["trade_date"] if trade_date_row else None
        if not trade_date:
            return None, [], []

        recommendation_rows = conn.execute(
            """
            select
              mr.trade_date,
              mr.stock_code,
              coalesce(ds.stock_name, '') as stock_name,
              mr.final_action,
              mr.total_score,
              mr.merge_reason,
              mr.risk_level,
              mr.priority_rank,
              mr.triggered_strategy_count,
              mr.quality_status,
              mr.execution_score,
              mr.quality_summary,
              mr.quality_reasons_json,
              mr.risk_flags_json,
              mr.is_blocked
            from daily_merged_recommendations mr
            left join (
              select trade_date, stock_code, max(stock_name) as stock_name
              from daily_strategy_signals
              group by trade_date, stock_code
            ) ds
              on ds.trade_date = mr.trade_date and ds.stock_code = mr.stock_code
            where mr.trade_date = ?
            order by mr.priority_rank asc, mr.execution_score desc, mr.id asc
            """,
            (trade_date,),
        ).fetchall()
        signal_rows = conn.execute(
            """
            select
              trade_date,
              stock_code,
              stock_name,
              strategy_id,
              raw_action,
              reason_score,
              reason_text
            from daily_strategy_signals
            where trade_date = ?
            order by stock_code asc, reason_score desc, id asc
            """,
            (trade_date,),
        ).fetchall()

        parsed_rows: list[dict[str, object]] = []
        for row in recommendation_rows:
            row_dict = dict(row)
            row_dict["quality_reasons"] = _load_json_list(
                str(row_dict.pop("quality_reasons_json", "") or "")
            )
            row_dict["risk_flags"] = _load_json_list(
                str(row_dict.pop("risk_flags_json", "") or "")
            )
            parsed_rows.append(row_dict)
        return str(trade_date), parsed_rows, list(signal_rows)
    finally:
        conn.close()


def _build_runtime_snapshot(*, include_actions: bool = False) -> dict[str, object]:
    settings = load_settings()
    builder = build_runtime_ops_view if include_actions else build_runtime_snapshot
    return builder(
        app_db_path=settings.app_db_path,
        market_db_path=settings.market_db_path,
        market_update_time=settings.market_update_time,
        strategy_scan_time=settings.strategy_scan_time,
        daily_push_time=settings.daily_push_time,
        data_mode=DATA_MODE,
        ensure_app_db=False,
    )


def _wrap_action_result(action: str, result: dict[str, object]) -> dict[str, object]:
    return {
        "action": action,
        "status": "error" if str(result.get("status", "")).lower() == "failed" else "ok",
        "result": result,
    }


@router.get("/health")
def health() -> dict[str, object]:
    settings = load_settings()
    market_db_path = Path(settings.market_db_path)
    app_db_path = Path(settings.app_db_path)
    market_db_exists = market_db_path.exists()
    app_db_exists = app_db_path.exists()
    runtime_snapshot = _build_runtime_snapshot()
    diagnosis = runtime_snapshot.get("diagnosis") or {}
    return {
        "status": "ok" if market_db_exists and app_db_exists else "degraded",
        "market_db_exists": market_db_exists,
        "app_db_exists": app_db_exists,
        "market_db_path": str(market_db_path),
        "app_db_path": str(app_db_path),
        "data_mode": DATA_MODE,
        "schedule": {
            "market_update_time": settings.market_update_time,
            "strategy_scan_time": settings.strategy_scan_time,
            "daily_push_time": settings.daily_push_time,
        },
        "data_source": {
            "provider": "tushare",
            "market_storage": "local_sqlite",
            "app_storage": "local_sqlite",
            "update_script": "integrations/market_data/copied_update_data.py",
        },
        "latest_run_date": runtime_snapshot["overview"]["latest_run_date"],
        "latest_trade_date": runtime_snapshot["overview"]["latest_trade_date"],
        "today_recommendation_count": runtime_snapshot["outputs"]["today_recommendation_count"],
        "today_push_batch_count": runtime_snapshot["outputs"]["today_push_batch_count"],
        "recent_error": runtime_snapshot["recent_error"],
        "job_states": runtime_snapshot["job_states"],
        "diagnosis_summary": diagnosis.get("diagnosis_label", ""),
        "freshness_confidence": diagnosis.get("freshness_confidence", ""),
        "expected_trade_date": diagnosis.get("expected_trade_date", ""),
        "market_latest_trade_date": diagnosis.get("market_latest_trade_date", ""),
        "blocking_stage": diagnosis.get("blocking_stage", ""),
    }


@router.get("/ops/runtime")
def runtime_ops() -> dict[str, object]:
    return _build_runtime_snapshot(include_actions=True)


@router.get("/recommendations/latest")
def latest_recommendations() -> dict[str, object]:
    settings = load_settings()
    trade_date, recommendation_rows, signal_rows = _load_latest_recommendation_snapshot_inputs(
        settings.app_db_path
    )
    return build_recommendation_snapshot(
        trade_date=trade_date,
        rows=recommendation_rows,
        strategy_catalog=load_strategy_catalog(),
        signal_rows=signal_rows,
        status="ready" if trade_date else "empty",
    )


@router.post("/jobs/daily-run")
def daily_run() -> dict[str, object]:
    return run_daily_job()


@router.post("/jobs/market-update")
def market_update() -> dict[str, object]:
    return _wrap_action_result("market_update", run_market_update_job())


@router.post("/jobs/strategy-scan")
def strategy_scan() -> dict[str, object]:
    return _wrap_action_result("strategy_scan", run_strategy_scan_job())


@router.post("/jobs/push")
def push() -> dict[str, object]:
    return _wrap_action_result("push", run_push_job())


@router.post("/jobs/backfill-reviews")
def backfill() -> dict[str, object]:
    settings = load_settings()
    return _wrap_action_result(
        "backfill_reviews",
        backfill_reviews(
            market_db_path=settings.market_db_path,
            app_db_path=settings.app_db_path,
        ),
    )


@router.post("/strategy-evaluations/run")
def strategy_evaluation_run() -> dict[str, object]:
    result = run_weekly_strategy_evaluation()
    result_status = str(result.get("status") or "").lower()
    response_status = "error" if result_status == "failed" else "ok"
    if result_status == "blocked":
        response_status = "blocked"
    return {
        "status": response_status,
        "run_id": result.get("run_id"),
        "snapshot_id": result.get("snapshot_id"),
        "result": result,
    }


@router.post("/strategy-top10/decisions/{snapshot_id}/confirm")
def confirm_strategy_top10_snapshot(
    snapshot_id: int,
    payload: dict[str, object] | None = Body(default=None),
) -> dict[str, object]:
    settings = load_settings()
    store = StrategyEvaluationStore(settings.app_db_path)
    snapshot = store.load_snapshot(snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="strategy top10 snapshot not found")

    payload = payload or {}
    effective_top10 = list(
        payload.get("effective_top10") or snapshot.get("candidate_top10") or []
    )
    decision_note = str(payload.get("decision_note") or "")
    decision_id = store.confirm_snapshot(
        snapshot_id,
        effective_top10=effective_top10,
        decision_note=decision_note,
    )
    return {
        "status": "ok",
        "snapshot_id": snapshot_id,
        "decision_id": decision_id,
        "effective_top10": effective_top10,
        "decision_note": decision_note,
    }
