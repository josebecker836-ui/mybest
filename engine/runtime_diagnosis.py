from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


JOB_MARKET_UPDATE = "market_data_update"
JOB_STRATEGY_SCAN = "daily_strategy_scan"
JOB_PUSH = "daily_recommendation_push"


def _int_value(value: object) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _text_value(value: object) -> str:
    return str(value or "")


def _load_job_fact(
    conn: sqlite3.Connection,
    *,
    run_date: str,
    job_name: str,
) -> dict[str, object]:
    try:
        row = conn.execute(
            """
            select status, trade_date, message, payload_json
            from daily_job_states
            where run_date = ? and job_name = ?
            order by id desc
            limit 1
            """,
            (run_date, job_name),
        ).fetchone()
    except sqlite3.OperationalError:
        return {"status": "", "trade_date": "", "message": "", "payload": {}}

    if row is None:
        return {"status": "", "trade_date": "", "message": "", "payload": {}}

    payload: dict[str, object]
    try:
        payload = json.loads(row[3] or "{}")
        if not isinstance(payload, dict):
            payload = {"value": payload}
    except json.JSONDecodeError:
        payload = {"raw_payload": row[3] or ""}

    return {
        "status": _text_value(row[0]),
        "trade_date": _text_value(row[1]),
        "message": _text_value(row[2]),
        "payload": payload,
    }


def _load_scalar(
    conn: sqlite3.Connection,
    query: str,
    params: tuple[object, ...] = (),
) -> object:
    try:
        row = conn.execute(query, params).fetchone()
    except sqlite3.OperationalError:
        return ""
    if row is None:
        return ""
    return row[0]


def _load_expected_trade_date(
    conn: sqlite3.Connection,
    *,
    run_date: str,
) -> tuple[str, str]:
    expected_trade_date = _text_value(
        _load_scalar(
            conn,
            """
            select max(cal_date)
            from trade_cal
            where is_open = 1 and cal_date <= ?
            """,
            (run_date,),
        )
    )
    if expected_trade_date:
        return expected_trade_date, "high"
    return "", "low"


def _load_recommendation_count(
    conn: sqlite3.Connection,
    *,
    trade_date: str,
) -> int:
    if not trade_date:
        return 0
    return _int_value(
        _load_scalar(
            conn,
            """
            select count(*)
            from daily_merged_recommendations
            where trade_date = ?
            """,
            (trade_date,),
        )
    )


def _load_push_batch_count(
    conn: sqlite3.Connection,
    *,
    trade_date: str,
) -> int:
    if not trade_date:
        return 0
    return _int_value(
        _load_scalar(
            conn,
            """
            select count(*)
            from push_batches
            where trade_date = ?
              and message_kind = 'detail'
              and push_status = 'success'
            """,
            (trade_date,),
        )
    )


def _expected_push_batches(recommendation_count: int) -> int:
    if recommendation_count <= 0:
        return 0
    return (recommendation_count + 4) // 5


def _recent_error(
    *,
    market_job: dict[str, object],
    scan_job: dict[str, object],
    push_job: dict[str, object],
) -> str:
    if _text_value(push_job.get("status")).lower() in {"failed", "partial"}:
        return _text_value(push_job.get("message"))
    if _text_value(scan_job.get("status")).lower() == "failed":
        return _text_value(scan_job.get("message"))
    if _text_value(market_job.get("status")).lower() == "failed":
        return _text_value(market_job.get("message"))
    return ""


def _build_response(
    facts: dict[str, object],
    *,
    diagnosis_code: str,
    diagnosis_label: str,
    severity: str,
    blocking_stage: str,
    recommended_action: str,
    can_retry_update: bool,
    can_retry_scan: bool,
    can_retry_push: bool,
) -> dict[str, object]:
    return {
        **facts,
        "diagnosis_code": diagnosis_code,
        "diagnosis_label": diagnosis_label,
        "severity": severity,
        "blocking_stage": blocking_stage,
        "recommended_action": recommended_action,
        "can_retry_update": can_retry_update,
        "can_retry_scan": can_retry_scan,
        "can_retry_push": can_retry_push,
    }


def load_runtime_diagnosis(
    *,
    app_db_path: str | Path,
    market_db_path: str | Path,
    run_date: str,
) -> dict[str, object]:
    app_conn = sqlite3.connect(str(app_db_path))
    market_conn = sqlite3.connect(str(market_db_path))
    try:
        market_job = _load_job_fact(
            app_conn,
            run_date=run_date,
            job_name=JOB_MARKET_UPDATE,
        )
        scan_job = _load_job_fact(
            app_conn,
            run_date=run_date,
            job_name=JOB_STRATEGY_SCAN,
        )
        push_job = _load_job_fact(
            app_conn,
            run_date=run_date,
            job_name=JOB_PUSH,
        )
        expected_trade_date, freshness_confidence = _load_expected_trade_date(
            market_conn,
            run_date=run_date,
        )
        market_latest_trade_date = _text_value(
            _load_scalar(market_conn, "select max(trade_date) from stock_daily")
        )
        prepared_trade_date = _text_value(scan_job.get("trade_date"))
        pushed_trade_date = _text_value(push_job.get("trade_date"))
        target_trade_date = prepared_trade_date or pushed_trade_date or expected_trade_date
        recommendation_count = _load_recommendation_count(
            app_conn,
            trade_date=target_trade_date,
        )
        expected_push_batches = _expected_push_batches(recommendation_count)
        actual_push_batches = _load_push_batch_count(
            app_conn,
            trade_date=pushed_trade_date or target_trade_date,
        )
    finally:
        app_conn.close()
        market_conn.close()

    facts = {
        "run_date": run_date,
        "market_update_status": _text_value(market_job.get("status")),
        "scan_status": _text_value(scan_job.get("status")),
        "push_status": _text_value(push_job.get("status")),
        "expected_trade_date": expected_trade_date,
        "market_latest_trade_date": market_latest_trade_date,
        "prepared_trade_date": prepared_trade_date,
        "pushed_trade_date": pushed_trade_date,
        "recommendation_count": recommendation_count,
        "expected_push_batches": expected_push_batches,
        "actual_push_batches": actual_push_batches,
        "recent_error": _recent_error(
            market_job=market_job,
            scan_job=scan_job,
            push_job=push_job,
        ),
        "freshness_confidence": freshness_confidence,
    }
    return build_runtime_diagnosis(facts=facts)


def build_runtime_diagnosis(*, facts: dict[str, object]) -> dict[str, object]:
    market_update_status = _text_value(facts.get("market_update_status")).lower()
    scan_status = _text_value(facts.get("scan_status")).lower()
    push_status = _text_value(facts.get("push_status")).lower()
    expected_trade_date = _text_value(facts.get("expected_trade_date"))
    market_latest_trade_date = _text_value(facts.get("market_latest_trade_date"))
    recommendation_count = _int_value(facts.get("recommendation_count"))
    expected_push_batches = _int_value(facts.get("expected_push_batches"))
    actual_push_batches = _int_value(facts.get("actual_push_batches"))
    freshness_confidence = _text_value(facts.get("freshness_confidence")).lower() or "low"
    completed_push_statuses = {"ready", "pushed"}

    if market_update_status != "updated":
        if market_update_status == "failed":
            return _build_response(
                facts,
                diagnosis_code="update_failed",
                diagnosis_label="行情更新失败，今日流程已阻断",
                severity="error",
                blocking_stage="market_update",
                recommended_action="检查更新脚本、Token、网络后重新更新",
                can_retry_update=True,
                can_retry_scan=False,
                can_retry_push=False,
            )

        return _build_response(
            facts,
            diagnosis_code="waiting_update",
            diagnosis_label="等待今日行情更新",
            severity="info",
            blocking_stage="market_update",
            recommended_action="等待计划更新或手动执行行情更新",
            can_retry_update=True,
            can_retry_scan=False,
            can_retry_push=False,
        )

    if (
        freshness_confidence != "low"
        and expected_trade_date
        and market_latest_trade_date
        and market_latest_trade_date < expected_trade_date
    ):
        return _build_response(
            facts,
            diagnosis_code="market_data_stale",
            diagnosis_label="数据陈旧，今日推荐已阻断",
            severity="error",
            blocking_stage="market_update",
            recommended_action="先修复更新问题并重跑行情更新",
            can_retry_update=True,
            can_retry_scan=False,
            can_retry_push=False,
        )

    if scan_status == "failed":
        return _build_response(
            facts,
            diagnosis_code="scan_failed",
            diagnosis_label="策略扫描失败，未生成今日推荐",
            severity="error",
            blocking_stage="strategy_scan",
            recommended_action="查看异常并重跑策略扫描",
            can_retry_update=False,
            can_retry_scan=True,
            can_retry_push=False,
        )

    if scan_status == "prepared" and recommendation_count == 0:
        return _build_response(
            facts,
            diagnosis_code="no_signal_normal",
            diagnosis_label="今日无推荐，这是正常结果",
            severity="info",
            blocking_stage="none",
            recommended_action="无需补跑，可选推送今日无信号提示",
            can_retry_update=False,
            can_retry_scan=True,
            can_retry_push=False,
        )

    if push_status in {"failed", "partial"} or (
        expected_push_batches > 0 and actual_push_batches < expected_push_batches
    ):
        return _build_response(
            facts,
            diagnosis_code="push_failed",
            diagnosis_label="飞书推送未完成，需补推",
            severity="warning",
            blocking_stage="push",
            recommended_action="检查 webhook 与网络后补推",
            can_retry_update=False,
            can_retry_scan=False,
            can_retry_push=True,
        )

    if (
        scan_status == "prepared"
        and recommendation_count > 0
        and push_status not in completed_push_statuses
    ):
        return _build_response(
            facts,
            diagnosis_code="ready_to_push",
            diagnosis_label="推荐已生成，等待飞书推送",
            severity="warning",
            blocking_stage="push",
            recommended_action="等待计划推送或手动执行推送",
            can_retry_update=False,
            can_retry_scan=False,
            can_retry_push=True,
        )

    return _build_response(
        facts,
        diagnosis_code="ready",
        diagnosis_label="今日结果可用",
        severity="success",
        blocking_stage="none",
        recommended_action="直接查看推荐结果",
        can_retry_update=False,
        can_retry_scan=False,
        can_retry_push=False,
    )


__all__ = ["build_runtime_diagnosis", "load_runtime_diagnosis"]
