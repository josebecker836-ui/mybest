from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from app.db.init_db import init_db
from engine.analytics import (
    build_history_page_analytics,
    build_review_overview_metrics,
    build_stock_detail_analytics,
)
from engine.recommendation_snapshot import build_recommendation_snapshot
from engine.runtime_diagnosis import load_runtime_diagnosis


CATALOG_PATH = Path("config/strategy_catalog.json")
RUNTIME_JOB_ORDER = [
    "market_data_update",
    "daily_strategy_scan",
    "daily_recommendation_push",
]
RUNTIME_JOB_LABELS = {
    "market_data_update": "行情更新",
    "daily_strategy_scan": "策略扫描",
    "daily_recommendation_push": "飞书推送",
}
RUNTIME_STATUS_LABELS = {
    "updated": "已更新",
    "prepared": "已生成待推送结果",
    "pushed": "已推送到飞书",
    "partial": "部分推送完成",
    "blocked": "已阻断",
    "failed": "失败",
    "skipped": "已跳过",
}
RUNTIME_STATUS_CLASSES = {
    "updated": "success",
    "prepared": "success",
    "pushed": "success",
    "partial": "warning",
    "blocked": "danger",
    "failed": "danger",
    "skipped": "muted",
}
DIAGNOSIS_SEVERITY_LABELS = {
    "success": "可用",
    "info": "提示",
    "warning": "注意",
    "error": "阻断",
}
DIAGNOSIS_STAGE_LABELS = {
    "market_update": "行情更新",
    "strategy_scan": "策略扫描",
    "push": "飞书推送",
    "none": "无",
}
BUY_LIKE_ACTIONS = {"买入", "加仓"}
SELL_LIKE_ACTIONS = {"卖出", "减仓"}
ACTION_ORDER = ["买入", "加仓", "持有", "减仓", "卖出", "观察"]
ACTION_CLASS_BY_LABEL = {
    "买入": "action-buy",
    "加仓": "action-add",
    "持有": "action-hold",
    "减仓": "action-reduce",
    "卖出": "action-sell",
    "观察": "action-watch",
}
QUALITY_STATUS_LABELS = {
    "pass": "放行",
    "watch": "观察",
    "blocked": "拦截",
}
HISTORY_STATUS_LABELS = {
    "tracking": "跟踪中",
    "closed": "已平仓",
    "pending_snapshot": "待补算",
    "pending_review": "待复盘",
}
HISTORY_STATUS_CLASSES = {
    "tracking": "success",
    "closed": "idle",
    "pending_snapshot": "warning",
    "pending_review": "danger",
}


def load_strategy_catalog(path: str | Path = CATALOG_PATH) -> list[dict[str, Any]]:
    catalog_path = Path(path)
    if not catalog_path.exists():
        return []

    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    return [item for item in catalog if item.get("enabled", True)]


def build_strategy_evaluation_overview_view(
    *,
    snapshot: dict[str, Any],
    results: list[dict[str, Any]],
    strategy_catalog: list[dict[str, Any]],
) -> dict[str, Any]:
    catalog_by_id = _catalog_by_id(strategy_catalog)
    results_by_id = _results_by_id(results)
    add_list = list(snapshot.get("add_list") or [])
    drop_list = list(snapshot.get("drop_list") or [])
    change_count = max(len(add_list), len(drop_list))

    return {
        "headline": f"本周建议调整 {change_count} 条策略",
        "summary_text": str(snapshot.get("summary_text") or ""),
        "active_top10": [
            _present_strategy_catalog_row(strategy_id, catalog_by_id, results_by_id)
            for strategy_id in snapshot.get("active_top10") or []
        ],
        "candidate_top10": [
            _present_strategy_catalog_row(strategy_id, catalog_by_id, results_by_id)
            for strategy_id in snapshot.get("candidate_top10") or []
        ],
        "risk_alerts": _collect_strategy_risk_alerts(results),
        "change_summary": (
            f"建议保留 {len(snapshot.get('keep_list') or [])} 条，"
            f"换入 {len(add_list)} 条，换出 {len(drop_list)} 条"
        ),
    }


def build_strategy_evaluation_detail_view(
    *,
    strategy_catalog: list[dict[str, Any]],
    strategy_result: dict[str, Any],
    strategy_id: str,
    recent_hits: list[dict[str, Any]] | None = None,
    peer_results: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    catalog_by_id = _catalog_by_id(strategy_catalog)
    strategy = dict(catalog_by_id.get(strategy_id) or {})
    result = dict(strategy_result)
    strategy_name = str(
        strategy.get("strategy_name") or result.get("strategy_name") or strategy_id
    )

    return {
        "strategy_id": strategy_id,
        "strategy_name": strategy_name,
        "buy_rule_text": str(strategy.get("buy_rule_text") or "-"),
        "sell_rule_text": str(strategy.get("sell_rule_text") or "-"),
        "rank_summary": _describe_rank_movement(
            rank_no=int(result.get("rank_no") or 0),
            rank_delta=int(result.get("rank_delta") or 0),
        ),
        "metrics": _present_strategy_metrics(result),
        "warning_badges": [
            _humanize_strategy_warning(flag)
            for flag in _coerce_warning_flags(result.get("warning_flags"))
        ],
        "recent_hits": [
            {
                **dict(item),
                "return_pct_label": format_display_percent(item.get("return_pct")),
            }
            for item in (recent_hits or [])
        ],
        "peer_comparisons": [
            _present_peer_result(item) for item in (peer_results or [])
        ],
    }


def build_strategy_top10_decision_view(
    *,
    snapshot: dict[str, Any],
    results: list[dict[str, Any]],
    strategy_catalog: list[dict[str, Any]],
) -> dict[str, Any]:
    catalog_by_id = _catalog_by_id(strategy_catalog)
    results_by_id = _results_by_id(results)
    add_list = list(snapshot.get("add_list") or [])
    drop_list = list(snapshot.get("drop_list") or [])

    return {
        "snapshot_id": int(snapshot.get("id") or 0),
        "headline": f"建议本周确认 {max(len(add_list), len(drop_list))} 条策略调整",
        "summary_text": str(snapshot.get("summary_text") or ""),
        "keep_rows": [
            _present_strategy_change_row(
                strategy_id,
                catalog_by_id=catalog_by_id,
                results_by_id=results_by_id,
                kind="keep",
            )
            for strategy_id in snapshot.get("keep_list") or []
        ],
        "add_rows": [
            _present_strategy_change_row(
                strategy_id,
                catalog_by_id=catalog_by_id,
                results_by_id=results_by_id,
                kind="add",
            )
            for strategy_id in add_list
        ],
        "drop_rows": [
            _present_strategy_change_row(
                strategy_id,
                catalog_by_id=catalog_by_id,
                results_by_id=results_by_id,
                kind="drop",
            )
            for strategy_id in drop_list
        ],
    }


def build_strategy_top10_history_view(
    *,
    decisions: list[dict[str, Any]],
    strategy_catalog: list[dict[str, Any]],
) -> dict[str, Any]:
    catalog_by_id = _catalog_by_id(strategy_catalog)
    return {
        "decision_rows": [
            {
                "snapshot_id": int(item.get("snapshot_id") or 0),
                "decision_status": str(item.get("decision_status") or ""),
                "decision_status_label": _humanize_decision_status(
                    item.get("decision_status")
                ),
                "confirmed_at": str(item.get("confirmed_at") or ""),
                "decision_note": str(item.get("decision_note") or ""),
                "keep_names": _strategy_names(
                    item.get("keep_list") or [],
                    catalog_by_id=catalog_by_id,
                ),
                "add_names": _strategy_names(
                    item.get("add_list") or [],
                    catalog_by_id=catalog_by_id,
                ),
                "drop_names": _strategy_names(
                    item.get("drop_list") or [],
                    catalog_by_id=catalog_by_id,
                ),
                "change_summary": (
                    f"保留 {len(item.get('keep_list') or [])} 条，"
                    f"换入 {len(item.get('add_list') or [])} 条，"
                    f"换出 {len(item.get('drop_list') or [])} 条"
                ),
                "followups": [dict(followup) for followup in item.get("followups") or []],
            }
            for item in decisions
        ]
    }


def format_percent(value: Any) -> str:
    if value in (None, ""):
        return "-"
    return f"{float(value):.2f}%"


def format_display_percent(value: Any) -> str:
    if value in (None, ""):
        return "-"
    numeric = float(value)
    if abs(numeric) <= 1:
        numeric *= 100
    return format_percent(numeric)


def _catalog_by_id(strategy_catalog: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        str(item.get("strategy_id") or ""): dict(item)
        for item in strategy_catalog
        if str(item.get("strategy_id") or "")
    }


def _results_by_id(results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        str(item.get("strategy_id") or ""): dict(item)
        for item in results
        if str(item.get("strategy_id") or "")
    }


def _present_strategy_catalog_row(
    strategy_id: str,
    catalog_by_id: dict[str, dict[str, Any]],
    results_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    strategy = dict(catalog_by_id.get(strategy_id) or {})
    result = dict(results_by_id.get(strategy_id) or {})
    rank_no = int(result.get("rank_no") or 0)
    return {
        "strategy_id": strategy_id,
        "strategy_name": str(
            strategy.get("strategy_name") or result.get("strategy_name") or strategy_id
        ),
        "buy_rule_text": str(strategy.get("buy_rule_text") or "-"),
        "sell_rule_text": str(strategy.get("sell_rule_text") or "-"),
        "composite_score": float(result.get("composite_score") or 0.0),
        "rank_no": rank_no,
        "rank_summary": f"第 {rank_no} 名" if rank_no > 0 else "-",
    }


def _collect_strategy_risk_alerts(results: list[dict[str, Any]]) -> list[str]:
    alerts: list[str] = []
    for item in results:
        strategy_name = str(item.get("strategy_name") or item.get("strategy_id") or "-")
        for flag in _coerce_warning_flags(item.get("warning_flags")):
            alerts.append(f"{strategy_name}：{_humanize_strategy_warning(flag)}")
    return alerts


def _coerce_warning_flags(raw_value: Any) -> list[str]:
    if raw_value in (None, ""):
        return []
    if isinstance(raw_value, str):
        return [raw_value]
    return [str(item) for item in raw_value if str(item)]


def _humanize_strategy_warning(flag: str) -> str:
    normalized = str(flag or "").strip().lower()
    mapping = {
        "low_sample": "样本不足，仅建议继续观察",
        "outlier_heavy": "异常值偏高，需要人工复核",
    }
    return mapping.get(normalized, normalized or "-")


def _describe_rank_movement(*, rank_no: int, rank_delta: int) -> str:
    if rank_no <= 0:
        return "当前暂无排名"
    if rank_delta > 0:
        return f"当前第 {rank_no} 名，较上周上升 {rank_delta} 名"
    if rank_delta < 0:
        return f"当前第 {rank_no} 名，较上周下降 {abs(rank_delta)} 名"
    return f"当前第 {rank_no} 名，较上周持平"


def _present_strategy_metrics(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "return_pct_label": format_display_percent(result.get("return_pct")),
        "win_rate_label": format_display_percent(result.get("win_rate")),
        "max_drawdown_pct_label": format_display_percent(result.get("max_drawdown_pct")),
        "trade_count": int(result.get("trade_count") or 0),
        "avg_holding_days": float(result.get("avg_holding_days") or 0.0),
        "confidence_score": float(result.get("confidence_score") or 0.0),
        "composite_score": float(result.get("composite_score") or 0.0),
    }


def _present_peer_result(item: dict[str, Any]) -> dict[str, Any]:
    row = dict(item)
    return {
        "strategy_id": str(row.get("strategy_id") or ""),
        "strategy_name": str(row.get("strategy_name") or row.get("strategy_id") or "-"),
        "rank_no": int(row.get("rank_no") or 0),
        "composite_score": float(row.get("composite_score") or 0.0),
        "rank_summary": f"第 {int(row.get('rank_no') or 0)} 名",
    }


def _present_strategy_change_row(
    strategy_id: str,
    *,
    catalog_by_id: dict[str, dict[str, Any]],
    results_by_id: dict[str, dict[str, Any]],
    kind: str,
) -> dict[str, Any]:
    strategy = dict(catalog_by_id.get(strategy_id) or {})
    result = dict(results_by_id.get(strategy_id) or {})
    strategy_name = str(
        strategy.get("strategy_name") or result.get("strategy_name") or strategy_id
    )
    if kind == "add":
        reason_summary = (
            f"综合分 {float(result.get('composite_score') or 0.0):.2f}，"
            f"收益 {format_display_percent(result.get('return_pct'))}，"
            f"胜率 {format_display_percent(result.get('win_rate'))}"
        )
    elif kind == "drop":
        reason_summary = "本周未进入候选 Top10，建议暂时移出。"
    else:
        reason_summary = "当前仍在候选 Top10，建议继续保留。"
    return {
        "strategy_id": strategy_id,
        "strategy_name": strategy_name,
        "buy_rule_text": str(strategy.get("buy_rule_text") or "-"),
        "sell_rule_text": str(strategy.get("sell_rule_text") or "-"),
        "reason_summary": reason_summary,
    }


def _strategy_names(
    strategy_ids: list[str],
    *,
    catalog_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    return [
        str(
            (catalog_by_id.get(strategy_id) or {}).get("strategy_name") or strategy_id
        )
        for strategy_id in strategy_ids
    ]


def _humanize_decision_status(status: Any) -> str:
    normalized = str(status or "").strip().lower()
    mapping = {
        "confirmed": "已确认",
        "pending": "待确认",
        "rejected": "未采纳",
    }
    return mapping.get(normalized, normalized or "-")


def humanize_runtime_status(status: Any) -> str:
    normalized = str(status or "").lower()
    if not normalized:
        return "暂无记录"
    return RUNTIME_STATUS_LABELS.get(normalized, normalized)


def runtime_status_class(status: Any) -> str:
    normalized = str(status or "").lower()
    if not normalized:
        return "muted"
    return RUNTIME_STATUS_CLASSES.get(normalized, "muted")


def _build_diagnosis_view(
    *,
    app_db_path: str | Path,
    market_db_path: str | Path,
    latest_run_date: str,
) -> dict[str, Any]:
    if not latest_run_date:
        return {}

    diagnosis = load_runtime_diagnosis(
        app_db_path=app_db_path,
        market_db_path=market_db_path,
        run_date=latest_run_date,
    )
    severity = str(diagnosis.get("severity") or "info").lower()
    blocking_stage = str(diagnosis.get("blocking_stage") or "none").lower()
    expected_push_batches = int(diagnosis.get("expected_push_batches") or 0)
    actual_push_batches = int(diagnosis.get("actual_push_batches") or 0)
    diagnosis_label = str(diagnosis.get("diagnosis_label") or "")
    recommended_action = str(diagnosis.get("recommended_action") or "")

    push_progress = "-"
    if expected_push_batches or actual_push_batches:
        push_progress = f"{actual_push_batches}/{expected_push_batches}"

    return {
        **diagnosis,
        "diagnosis_summary": diagnosis_label,
        "severity_label": DIAGNOSIS_SEVERITY_LABELS.get(severity, severity or "-"),
        "severity_class": severity,
        "blocking_stage_label": DIAGNOSIS_STAGE_LABELS.get(
            blocking_stage, blocking_stage or "-"
        ),
        "freshness_confidence_label": str(diagnosis.get("freshness_confidence") or "-"),
        "push_progress": push_progress,
        "recommended_action": recommended_action,
        "diagnosis_label": diagnosis_label,
    }


def _open_runtime_db(app_db_path: str | Path, *, ensure_app_db: bool) -> sqlite3.Connection | None:
    db_path = Path(app_db_path)
    if ensure_app_db:
        db_path = init_db(db_path)
    if not db_path.exists():
        return None

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def _read_scalar(conn: sqlite3.Connection, query: str, params: tuple[Any, ...] = ()) -> Any:
    row = conn.execute(query, params).fetchone()
    if row is None:
        return None
    return row[0]


def _read_recent_error(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        """
        select message
        from daily_job_states
        where lower(status) = 'failed'
        order by updated_at desc, id desc
        limit 1
        """
    ).fetchone()
    return str(row["message"] or "") if row is not None else ""


def _read_job_rows(conn: sqlite3.Connection, run_date: str) -> dict[str, sqlite3.Row]:
    if not run_date:
        return {}

    rows = conn.execute(
        """
        select run_date, job_name, status, trade_date, message, updated_at
        from daily_job_states
        where run_date = ?
        order by updated_at asc, id asc
        """,
        (run_date,),
    ).fetchall()
    return {str(row["job_name"]): row for row in rows}


def build_runtime_snapshot(
    *,
    app_db_path: str | Path,
    market_db_path: str | Path,
    market_update_time: str,
    strategy_scan_time: str,
    daily_push_time: str,
    data_mode: str,
    ensure_app_db: bool = False,
) -> dict[str, Any]:
    app_db = Path(app_db_path)
    market_db = Path(market_db_path)
    market_db_exists = market_db.exists()
    app_db_exists = app_db.exists()
    latest_run_date = ""
    latest_trade_date = ""
    today_recommendation_count = 0
    today_push_batch_count = 0
    recent_error = ""
    job_rows_by_name: dict[str, sqlite3.Row] = {}
    diagnosis: dict[str, Any] = {}

    conn = _open_runtime_db(app_db, ensure_app_db=ensure_app_db)
    if conn is not None:
        try:
            try:
                latest_run_date = str(
                    _read_scalar(conn, "select max(run_date) from daily_job_states") or ""
                )
                latest_trade_date = str(
                    _read_scalar(conn, "select max(trade_date) from daily_merged_recommendations") or ""
                )
                if not latest_trade_date and latest_run_date:
                    latest_trade_date = str(
                        _read_scalar(
                            conn,
                            "select max(trade_date) from daily_job_states where run_date = ?",
                            (latest_run_date,),
                        )
                        or ""
                    )
                if latest_trade_date:
                    today_recommendation_count = int(
                        _read_scalar(
                            conn,
                            "select count(*) from daily_merged_recommendations where trade_date = ?",
                            (latest_trade_date,),
                        )
                        or 0
                    )
                    today_push_batch_count = int(
                        _read_scalar(
                            conn,
                            "select count(*) from push_batches where trade_date = ?",
                            (latest_trade_date,),
                        )
                        or 0
                    )
                recent_error = _read_recent_error(conn)
                job_rows_by_name = _read_job_rows(conn, latest_run_date)
            except sqlite3.OperationalError:
                latest_run_date = ""
                latest_trade_date = ""
                today_recommendation_count = 0
                today_push_batch_count = 0
                recent_error = ""
                job_rows_by_name = {}
        finally:
            conn.close()

    if market_db_exists and app_db_exists and latest_run_date:
        diagnosis = _build_diagnosis_view(
            app_db_path=app_db,
            market_db_path=market_db,
            latest_run_date=latest_run_date,
        )

    today_jobs: list[dict[str, Any]] = []
    job_states: dict[str, dict[str, Any]] = {}
    for job_name in RUNTIME_JOB_ORDER:
        row = job_rows_by_name.get(job_name)
        job_item = {
            "job_name": job_name,
            "job_label": RUNTIME_JOB_LABELS[job_name],
            "run_date": str(row["run_date"] or "") if row is not None else latest_run_date,
            "trade_date": str(row["trade_date"] or "") if row is not None else "",
            "status": str(row["status"] or "") if row is not None else "",
            "label": humanize_runtime_status(row["status"] if row is not None else ""),
            "status_class": runtime_status_class(row["status"] if row is not None else ""),
            "message": str(row["message"] or "") if row is not None else "",
            "updated_at": str(row["updated_at"] or "") if row is not None else "",
        }
        today_jobs.append(job_item)
        job_states[job_name] = job_item

    return {
        "overview": {
            "service_status": "ok" if market_db_exists and app_db_exists else "degraded",
            "data_mode": data_mode,
            "latest_run_date": latest_run_date,
            "latest_trade_date": latest_trade_date,
            "schedule": {
                "market_update_time": market_update_time,
                "strategy_scan_time": strategy_scan_time,
                "daily_push_time": daily_push_time,
            },
        },
        "today_jobs": today_jobs,
        "job_states": job_states,
        "outputs": {
            "today_recommendation_count": today_recommendation_count,
            "today_push_batch_count": today_push_batch_count,
        },
        "paths": {
            "market_db_path": str(market_db),
            "app_db_path": str(app_db),
            "market_db_exists": market_db_exists,
            "app_db_exists": app_db_exists,
        },
        "recent_error": recent_error,
        "diagnosis": diagnosis,
    }


def build_dashboard_runtime_summary(
    *,
    app_db_path: str | Path,
    market_db_path: str | Path,
    market_update_time: str,
    strategy_scan_time: str,
    daily_push_time: str,
    data_mode: str,
    ensure_app_db: bool = False,
) -> dict[str, Any]:
    snapshot = build_runtime_snapshot(
        app_db_path=app_db_path,
        market_db_path=market_db_path,
        market_update_time=market_update_time,
        strategy_scan_time=strategy_scan_time,
        daily_push_time=daily_push_time,
        data_mode=data_mode,
        ensure_app_db=ensure_app_db,
    )
    return {
        "cards": snapshot["today_jobs"],
        "latest_trade_date": snapshot["overview"]["latest_trade_date"],
        "latest_run_date": snapshot["overview"]["latest_run_date"],
        "today_recommendation_count": snapshot["outputs"]["today_recommendation_count"],
        "today_push_batch_count": snapshot["outputs"]["today_push_batch_count"],
        "recent_error": snapshot["recent_error"],
        "service_status": snapshot["overview"]["service_status"],
        "diagnosis": snapshot["diagnosis"],
    }


def build_dashboard_execution_view(
    *,
    trade_date: str | None,
    recommendation_rows: list[dict[str, Any]],
    signal_rows: list[Any],
    runtime_summary: dict[str, Any],
    strategy_catalog: list[dict[str, Any]],
    app_base_url: str = "",
) -> dict[str, Any]:
    status = _resolve_dashboard_status(
        trade_date=trade_date,
        recommendation_rows=recommendation_rows,
        runtime_summary=runtime_summary,
    )
    snapshot = build_recommendation_snapshot(
        trade_date=trade_date,
        rows=recommendation_rows,
        strategy_catalog=strategy_catalog,
        signal_rows=signal_rows,
        app_base_url=app_base_url,
        status=_snapshot_status_code(status["code"]),
        block_reason=_dashboard_block_reason(runtime_summary),
    )
    quality_sections = _build_dashboard_quality_sections(
        status=status,
        snapshot=snapshot,
    )
    return {
        "trade_date": trade_date or "",
        "hero_summary": _build_dashboard_hero_summary(
            status=status,
            recommendation_rows=recommendation_rows,
        ),
        "top_actions": _build_top_actions(
            status=status,
            snapshot=snapshot,
        ),
        "action_groups": _build_action_groups(
            status=status,
            snapshot=snapshot,
        ),
        "runtime_digest": _build_dashboard_runtime_digest(
            status=status,
            runtime_summary=runtime_summary,
        ),
        "quick_links": _build_dashboard_quick_links(),
        **quality_sections,
    }


def build_runtime_ops_view(
    *,
    app_db_path: str | Path,
    market_db_path: str | Path,
    market_update_time: str,
    strategy_scan_time: str,
    daily_push_time: str,
    data_mode: str,
    ensure_app_db: bool = False,
) -> dict[str, Any]:
    snapshot = build_runtime_snapshot(
        app_db_path=app_db_path,
        market_db_path=market_db_path,
        market_update_time=market_update_time,
        strategy_scan_time=strategy_scan_time,
        daily_push_time=daily_push_time,
        data_mode=data_mode,
        ensure_app_db=ensure_app_db,
    )
    snapshot["manual_actions"] = [
        {
            "label": "执行行情更新",
            "endpoint": "/api/jobs/market-update",
            "method": "POST",
        },
        {
            "label": "执行策略扫描",
            "endpoint": "/api/jobs/strategy-scan",
            "method": "POST",
        },
        {
            "label": "推送今日结果",
            "endpoint": "/api/jobs/push",
            "method": "POST",
        },
        {
            "label": "回补收益与复盘",
            "endpoint": "/api/jobs/backfill-reviews",
            "method": "POST",
        },
    ]
    return snapshot


def _resolve_dashboard_status(
    *,
    trade_date: str | None,
    recommendation_rows: list[dict[str, Any]],
    runtime_summary: dict[str, Any],
) -> dict[str, str]:
    del trade_date

    diagnosis = runtime_summary.get("diagnosis") or {}
    severity = str(diagnosis.get("severity_class") or "").lower()
    push_statuses = {
        str(item.get("status") or "").lower()
        for item in runtime_summary.get("cards") or []
        if str(item.get("job_name") or "") == "daily_recommendation_push"
    }
    if severity == "error":
        return {"code": "blocked", "label": "数据异常，今日阻断"}
    if not recommendation_rows:
        return {"code": "empty", "label": "暂无数据"}
    if push_statuses.intersection({"prepared", "partial"}):
        return {"code": "push_pending", "label": "结果已生成，推送未完成"}
    return {"code": "ready", "label": "正常可执行"}


def _build_dashboard_hero_summary(
    *,
    status: dict[str, str],
    recommendation_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    recommendation_count = len(recommendation_rows)
    buy_like_count = sum(
        1 for row in recommendation_rows if str(row.get("final_action") or "") in BUY_LIKE_ACTIONS
    )
    sell_like_count = sum(
        1 for row in recommendation_rows if str(row.get("final_action") or "") in SELL_LIKE_ACTIONS
    )
    top_focus_count = min(recommendation_count, 6)

    headline_by_status = {
        "ready": f"正常可执行，优先处理 {top_focus_count} 只股票。",
        "push_pending": "结果已生成，推送未完成，建议先人工确认再执行。",
        "blocked": "数据异常，今日结果已阻断，请先查看运行控制台。",
        "empty": "暂无数据，请先检查今日任务是否已经完成。",
    }
    cta_label = "跳到今日先处理"
    cta_url = "#top-actions"
    if status["code"] in {"blocked", "empty"}:
        cta_label = "查看运行控制台"
        cta_url = "/ops"

    return {
        "page_title": "今日盘前执行台",
        "status_code": status["code"],
        "status_label": status["label"],
        "headline": headline_by_status.get(status["code"], status["label"]),
        "subheadline": f"今日买入/加仓 {buy_like_count} 只，卖出/减仓 {sell_like_count} 只。",
        "recommendation_count": recommendation_count,
        "buy_like_count": buy_like_count,
        "sell_like_count": sell_like_count,
        "cta_label": cta_label,
        "cta_url": cta_url,
    }


def _build_dashboard_runtime_digest(
    *,
    status: dict[str, str],
    runtime_summary: dict[str, Any],
) -> dict[str, Any]:
    diagnosis = runtime_summary.get("diagnosis") or {}
    return {
        "status_code": status["code"],
        "status_label": status["label"],
        "headline": str(diagnosis.get("diagnosis_label") or status["label"]),
        "blocking_stage_label": str(diagnosis.get("blocking_stage_label") or "无"),
        "latest_trade_date": str(runtime_summary.get("latest_trade_date") or ""),
        "latest_run_date": str(runtime_summary.get("latest_run_date") or ""),
        "today_recommendation_count": int(runtime_summary.get("today_recommendation_count") or 0),
        "today_push_batch_count": int(runtime_summary.get("today_push_batch_count") or 0),
        "recent_error": str(runtime_summary.get("recent_error") or ""),
        "ops_url": "/ops",
    }


def _build_dashboard_quick_links() -> list[dict[str, str]]:
    return [
        {
            "label": "查看历史推荐",
            "description": "回看历史交易日的推荐与跟踪状态。",
            "url": "/history",
        },
        {
            "label": "查看平仓复盘",
            "description": "查看已结束推荐的收益、回撤和总结。",
            "url": "/reviews",
        },
        {
            "label": "查看运行控制台",
            "description": "检查今日任务状态、阻塞阶段和异常信息。",
            "url": "/ops",
        },
    ]


def _build_top_actions(
    *,
    status: dict[str, str],
    snapshot: dict[str, Any],
) -> list[dict[str, Any]]:
    if status["code"] in {"blocked", "empty"}:
        return []

    return [_present_dashboard_snapshot_item(item) for item in snapshot["items"][:6]]


def _build_action_groups(
    *,
    status: dict[str, str],
    snapshot: dict[str, Any],
) -> list[dict[str, Any]]:
    if status["code"] in {"blocked", "empty"}:
        return []

    grouped: dict[str, list[dict[str, Any]]] = {label: [] for label in ACTION_ORDER}
    for item in snapshot["items"]:
        action_label = str(item.get("action_label") or "观察")
        if action_label not in grouped:
            action_label = "观察"
        grouped[action_label].append(_present_dashboard_snapshot_item(item))

    return [
        {
            "action_code": action_label,
            "action_label": action_label,
            "count": len(items),
            "group_summary": f"今日 {action_label} 信号 {len(items)} 只。",
            "items": items,
        }
        for action_label, items in grouped.items()
        if items
    ]


def _present_dashboard_snapshot_item(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "priority_rank": int(item.get("priority_rank") or 0),
        "stock_code": str(item.get("stock_code") or ""),
        "stock_name": str(item.get("stock_name") or ""),
        "final_action": str(item.get("final_action") or "观察"),
        "action_class": str(item.get("action_class") or "action-watch"),
        "triggered_strategy_count": int(item.get("triggered_strategy_count") or 0),
        "total_score": float(item.get("total_score") or 0.0),
        "risk_level": str(item.get("risk_level") or "-"),
        "summary_reason": str(item.get("summary_reason") or ""),
        "primary_reason": str(item.get("primary_reason") or ""),
        "quality_status": str(item.get("quality_status") or "watch"),
        "quality_status_label": str(item.get("quality_status_label") or "观察"),
        "execution_score": float(item.get("execution_score") or 0.0),
        "quality_summary": str(item.get("quality_summary") or ""),
        "quality_reasons": list(item.get("quality_reasons") or []),
        "risk_flags": list(item.get("risk_flags") or []),
        "is_blocked": bool(item.get("is_blocked")),
        "strategy_tags": list(item.get("strategy_tags") or []),
        "detail_url": str(item.get("detail_url") or item.get("detail_path") or ""),
    }


def _build_dashboard_quality_sections(
    *,
    status: dict[str, str],
    snapshot: dict[str, Any],
) -> dict[str, Any]:
    empty_sections = {
        "formal_recommendations": [],
        "watch_pool": [],
        "blocked_summary": {"count": 0, "items": []},
    }
    if status["code"] in {"blocked", "empty"}:
        return empty_sections

    formal_recommendations: list[dict[str, Any]] = []
    watch_pool: list[dict[str, Any]] = []
    blocked_items: list[dict[str, Any]] = []
    for item in snapshot["items"]:
        presented = _present_dashboard_snapshot_item(item)
        quality_status = str(item.get("quality_status") or "watch")
        if bool(item.get("is_blocked")) or quality_status == "blocked":
            blocked_items.append(presented)
        elif quality_status == "pass":
            formal_recommendations.append(presented)
        else:
            watch_pool.append(presented)

    return {
        "formal_recommendations": formal_recommendations,
        "watch_pool": watch_pool,
        "blocked_summary": {
            "count": len(blocked_items),
            "items": blocked_items,
        },
    }


def _snapshot_status_code(status_code: str) -> str:
    if status_code == "blocked":
        return "blocked"
    if status_code == "empty":
        return "empty"
    return "ready"


def _dashboard_block_reason(runtime_summary: dict[str, Any]) -> str:
    diagnosis = runtime_summary.get("diagnosis") or {}
    return str(diagnosis.get("diagnosis_label") or runtime_summary.get("recent_error") or "")


def _sort_dashboard_recommendations(
    recommendation_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return sorted(
        recommendation_rows,
        key=lambda row: int(row.get("priority_rank") or 9999),
    )


def _present_dashboard_row(
    row: dict[str, Any],
    *,
    strategy_names_by_code: dict[str, list[str]],
) -> dict[str, Any]:
    stock_code = str(row.get("stock_code") or "")
    final_action = str(row.get("final_action") or "观察")
    return {
        "priority_rank": int(row.get("priority_rank") or 0),
        "stock_code": stock_code,
        "stock_name": str(row.get("stock_name") or ""),
        "final_action": final_action,
        "action_class": ACTION_CLASS_BY_LABEL.get(final_action, "action-watch"),
        "triggered_strategy_count": int(row.get("triggered_strategy_count") or 0),
        "total_score": float(row.get("total_score") or 0.0),
        "risk_level": str(row.get("risk_level") or "-"),
        "summary_reason": _summarize_dashboard_reason(row),
        "strategy_tags": strategy_names_by_code.get(stock_code, []),
        "detail_url": f"/stocks/{stock_code}",
    }


def _collect_dashboard_strategy_tags(
    *,
    trade_date: str | None,
    signal_rows: list[Any],
    strategy_catalog: list[dict[str, Any]],
) -> dict[str, list[str]]:
    strategy_name_map = _build_strategy_name_map(strategy_catalog)
    tags_by_code: dict[str, list[str]] = {}
    for row in signal_rows:
        row_trade_date = str(_row_value(row, "trade_date") or "")
        if trade_date and row_trade_date and row_trade_date != str(trade_date):
            continue
        stock_code = str(_row_value(row, "stock_code") or "")
        strategy_id = str(_row_value(row, "strategy_id") or "")
        if not stock_code or not strategy_id:
            continue
        strategy_name = strategy_name_map.get(strategy_id, strategy_id)
        names = tags_by_code.setdefault(stock_code, [])
        if strategy_name not in names:
            names.append(strategy_name)
    return tags_by_code


def _build_strategy_name_map(strategy_catalog: list[dict[str, Any]]) -> dict[str, str]:
    return {
        str(item.get("strategy_id") or ""): str(
            item.get("strategy_name") or item.get("strategy_id") or "-"
        )
        for item in strategy_catalog
    }


def _row_value(row: Any, key: str) -> Any:
    if hasattr(row, "keys") and key in row.keys():
        return row[key]
    if isinstance(row, dict):
        return row.get(key)
    return getattr(row, key, None)


def _summarize_dashboard_reason(row: dict[str, Any]) -> str:
    action = str(row.get("final_action") or "")
    strategy_count = int(row.get("triggered_strategy_count") or 0)
    total_score = float(row.get("total_score") or 0.0)
    risk_level = str(row.get("risk_level") or "-")
    merge_reason = str(row.get("merge_reason") or "")
    if action in {"卖出", "减仓"}:
        return f"动作明确，应优先处理，当前综合分 {total_score:.1f}。{merge_reason}".strip()
    if strategy_count >= 2:
        return f"同时命中 {strategy_count} 条策略，综合分 {total_score:.1f}，优先级更高。"
    if risk_level == "high":
        return f"信号已出现，但风险偏高，需要谨慎确认。{merge_reason}".strip()
    return merge_reason or f"综合分 {total_score:.1f}，可纳入今日重点观察。"


def build_stock_detail_view(
    stock_code: str,
    merged_row: Any,
    signal_rows: list[Any],
    chart_payload: dict[str, Any],
    history_rows: list[Any],
    position_rows: list[Any],
    snapshot_rows: list[Any],
    review_rows: list[Any],
    strategy_catalog: list[dict[str, Any]],
    quality_audit: dict[str, Any] | None = None,
) -> dict[str, Any]:
    latest_trade_date = ""
    if merged_row is not None:
        latest_trade_date = str(merged_row["trade_date"] or "")
    elif signal_rows:
        latest_trade_date = str(signal_rows[0]["trade_date"] or "")

    current_signals = [
        row for row in signal_rows if str(row["trade_date"] or "") == latest_trade_date
    ]
    stock_name = ""
    if current_signals:
        stock_name = current_signals[0]["stock_name"] or ""
    elif merged_row is not None:
        stock_name = merged_row["stock_name"] or ""

    analytics = build_stock_detail_analytics(
        position_rows=position_rows,
        snapshot_rows=snapshot_rows,
        review_rows=review_rows,
    )

    return {
        "stock_code": stock_code,
        "stock_name": stock_name,
        "summary": build_stock_summary(merged_row),
        "quality_panel": _build_quality_panel(
            merged_row=merged_row,
            quality_audit=quality_audit,
        ),
        "lifecycle_summary": _present_lifecycle_summary(analytics["lifecycle_summary"]),
        "strategies": build_strategy_rows(strategy_catalog, current_signals),
        "chart_explanations": build_chart_explanations(chart_payload),
        "chart_payload_json": json.dumps(chart_payload, ensure_ascii=False),
        "related_history": build_related_history_rows(history_rows, latest_trade_date),
        "recommendation_history": _present_same_stock_history(analytics["recommendation_history"]),
    }


def build_stock_summary(merged_row: Any) -> dict[str, Any]:
    if merged_row is None:
        return {
            "trade_date": "-",
            "final_action": "-",
            "total_score": "-",
            "risk_level": "-",
            "priority_rank": "-",
            "triggered_strategy_count": 0,
            "merge_reason": "-",
        }

    return {
        "trade_date": merged_row["trade_date"] or "-",
        "final_action": merged_row["final_action"] or "-",
        "total_score": f'{float(merged_row["total_score"] or 0):.2f}',
        "risk_level": merged_row["risk_level"] or "-",
        "priority_rank": merged_row["priority_rank"] or "-",
        "triggered_strategy_count": merged_row["triggered_strategy_count"] or 0,
        "merge_reason": merged_row["merge_reason"] or "-",
    }


def build_strategy_rows(
    strategy_catalog: list[dict[str, Any]],
    signal_rows: list[Any],
) -> list[dict[str, Any]]:
    signal_map = {row["strategy_id"]: row for row in signal_rows}
    rows: list[dict[str, Any]] = []

    for item in sorted(
        strategy_catalog,
        key=lambda value: float(value.get("priority_weight") or 0),
        reverse=True,
    ):
        signal_row = signal_map.get(item.get("strategy_id"))
        is_triggered = signal_row is not None
        rows.append(
            {
                "strategy_id": item.get("strategy_id", ""),
                "strategy_name": item.get("strategy_name", ""),
                "buy_rule_text": item.get("buy_rule_text", "-"),
                "sell_rule_text": item.get("sell_rule_text", "-"),
                "priority_weight": float(item.get("priority_weight") or 0),
                "status": signal_row["raw_action"] if is_triggered else "今日未出信号",
                "status_class": "triggered" if is_triggered else "idle",
                "reason_text": (
                    signal_row["reason_text"] if is_triggered else "今日未出信号"
                ),
                "reason_score": (
                    f'{float(signal_row["reason_score"] or 0):.2f}' if is_triggered else "-"
                ),
                "is_triggered": is_triggered,
            }
        )

    return rows


def build_chart_explanations(chart_payload: dict[str, Any]) -> list[str]:
    candles = chart_payload.get("candles") or []
    ma20 = chart_payload.get("ma20") or []
    ma60 = chart_payload.get("ma60") or []
    if not candles or not ma20 or not ma60:
        return []

    latest_candle = candles[-1]
    if not isinstance(latest_candle, list) or len(latest_candle) < 2:
        return []

    latest_close = float(latest_candle[1])
    latest_ma20 = float(ma20[-1])
    latest_ma60 = float(ma60[-1])
    lines = []

    if latest_close >= latest_ma20 and latest_close >= latest_ma60:
        lines.append(
            f"最新收盘 {latest_close:.2f}，高于 MA20 {latest_ma20:.2f} 与 MA60 {latest_ma60:.2f}"
        )
    elif latest_close <= latest_ma20 and latest_close <= latest_ma60:
        lines.append(
            f"最新收盘 {latest_close:.2f}，低于 MA20 {latest_ma20:.2f} 与 MA60 {latest_ma60:.2f}"
        )
    else:
        lines.append(
            f"最新收盘 {latest_close:.2f}，位于 MA20 {latest_ma20:.2f} 与 MA60 {latest_ma60:.2f} 之间"
        )

    if latest_ma20 >= latest_ma60:
        lines.append(f"MA20 {latest_ma20:.2f} 高于 MA60 {latest_ma60:.2f}，趋势仍偏强。")
    else:
        lines.append(f"MA20 {latest_ma20:.2f} 低于 MA60 {latest_ma60:.2f}，均线趋势偏弱。")

    return lines


def build_related_history_rows(history_rows: list[Any], latest_trade_date: str) -> list[dict[str, Any]]:
    related_rows = []
    for row in history_rows:
        if str(row["trade_date"] or "") == latest_trade_date:
            continue
        related_rows.append(
            {
                "trade_date": row["trade_date"] or "-",
                "final_action": row["final_action"] or "-",
                "total_score": f'{float(row["total_score"] or 0):.2f}',
                "triggered_strategy_count": row["triggered_strategy_count"] or 0,
                "merge_reason": row["merge_reason"] or "-",
            }
        )
    return related_rows


def build_history_page_view(
    *,
    merged_rows: list[Any],
    signal_rows: list[Any],
    position_rows: list[Any],
    snapshot_rows: list[Any],
    review_rows: list[Any],
    strategy_catalog: list[dict[str, Any]],
) -> dict[str, Any]:
    analytics = build_history_page_analytics(
        merged_rows=merged_rows,
        position_rows=position_rows,
        snapshot_rows=snapshot_rows,
        review_rows=review_rows,
    )
    return {
        "overview_cards": _present_history_overview_cards(analytics["overview"]),
        "window_metrics": _present_window_metrics(analytics["overview"]["window_metrics"]),
        "history_rows": _present_history_rows(
            analytics["history_items"],
            signal_rows=signal_rows,
            strategy_catalog=strategy_catalog,
        ),
    }


def build_history_rows(
    merged_rows: list[Any],
    signal_rows: list[Any],
    position_rows: list[Any],
    snapshot_rows: list[Any],
    strategy_catalog: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    page_view = build_history_page_view(
        merged_rows=merged_rows,
        signal_rows=signal_rows,
        position_rows=position_rows,
        snapshot_rows=snapshot_rows,
        review_rows=[],
        strategy_catalog=strategy_catalog,
    )
    return list(page_view["history_rows"])


def build_review_rows(review_rows: list[Any]) -> list[dict[str, Any]]:
    review_view = build_reviews_page_view(review_rows)
    return list(review_view["review_rows"])


def build_reviews_page_view(
    review_rows: list[Any],
    *,
    opening_quality_map: dict[tuple[str, str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    reviews = []
    for row in review_rows:
        summary_text = row["summary_text"] or build_review_summary(row)
        stock_code = str(row["stock_code"] or "-")
        open_trade_date = str(row["open_trade_date"] or "-")
        reviews.append(
            {
                "stock_code": stock_code,
                "stock_name": row["stock_name"] or "",
                "open_trade_date": open_trade_date,
                "close_trade_date": row["close_trade_date"] or "-",
                "holding_days": row["holding_days"] or 0,
                "open_action": row["open_action"] or "-",
                "close_action": row["close_action"] or "-",
                "return_pct": format_display_percent(row["return_pct"]),
                "max_drawdown_pct": format_display_percent(row["max_drawdown_pct"]),
                "max_runup_pct": format_display_percent(row["max_runup_pct"]),
                "strategy_bundle": row["strategy_bundle"] or "-",
                "close_reason": row["close_reason"] or "-",
                "outcome_label": row["outcome_label"] or "-",
                "summary_text": summary_text,
                "opening_quality": _build_quality_panel(
                    merged_row=None,
                    quality_audit=(opening_quality_map or {}).get(
                        (stock_code, open_trade_date)
                    ),
                ),
            }
        )

    overview = build_review_overview_metrics([dict(row) for row in review_rows])
    return {
        "overview_cards": _present_review_overview_cards(overview),
        "review_rows": reviews,
    }


def humanize_position_status(position_row: Any) -> str:
    if position_row is None:
        return "未跟踪"

    current_status = (position_row["current_status"] or "").lower()
    if current_status == "closed" or position_row["is_closed"]:
        return "已平仓"
    if current_status == "open":
        return "跟踪中"
    return current_status or "未跟踪"


def build_review_summary(review_row: Any) -> str:
    holding_days = review_row["holding_days"] or 0
    close_reason = review_row["close_reason"] or "未记录原因"
    return_pct = format_display_percent(review_row["return_pct"])
    return f"持有 {holding_days} 天，收益 {return_pct}，{close_reason}"


def _present_history_overview_cards(overview: dict[str, Any]) -> list[dict[str, Any]]:
    status_counts = overview["status_counts"]
    return [
        {
            "label": "跟踪中数量",
            "value": status_counts["tracking"],
            "hint": "仍在跟踪、持有或观察中的推荐。",
        },
        {
            "label": "已平仓数量",
            "value": status_counts["closed"],
            "hint": "已有完整结果并可直接回看结论。",
        },
        {
            "label": "待补算数量",
            "value": status_counts["pending_snapshot"],
            "hint": "还没有拿到足够的收益快照，先别急着下结论。",
        },
        {
            "label": "待复盘数量",
            "value": status_counts["pending_review"],
            "hint": "已经结束但还没补写复盘总结的记录。",
        },
    ]


def _present_window_metrics(window_metrics: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for tag, metric in window_metrics.items():
        rows.append(
            {
                "label": tag,
                "sample_count": int(metric["sample_count"]),
                "win_rate": format_percent(float(metric["win_rate"]) * 100),
                "average_return_pct": format_display_percent(float(metric["average_return_pct"])),
                "average_max_drawdown_pct": format_display_percent(
                    float(metric["average_max_drawdown_pct"])
                ),
            }
        )
    return rows


def _present_history_rows(
    history_items: list[dict[str, Any]],
    *,
    signal_rows: list[Any],
    strategy_catalog: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    catalog_by_id = {
        item.get("strategy_id", ""): item.get("strategy_name", item.get("strategy_id", ""))
        for item in strategy_catalog
    }
    strategy_names_by_key: dict[tuple[str, str], list[str]] = {}
    for row in signal_rows:
        key = (str(row["trade_date"] or ""), row["stock_code"] or "")
        strategy_name = catalog_by_id.get(row["strategy_id"], row["strategy_id"] or "-")
        names = strategy_names_by_key.setdefault(key, [])
        if strategy_name not in names:
            names.append(strategy_name)

    history: list[dict[str, Any]] = []
    for row in history_items:
        stock_code = str(row.get("stock_code") or "")
        strategy_names = strategy_names_by_key.get((str(row.get("trade_date") or ""), stock_code), [])
        strategy_summary = " / ".join(strategy_names) if strategy_names else "-"
        snapshot_map = row.get("snapshot_map") or {}
        status_code = str(row.get("current_status_code") or "pending_snapshot")
        history.append(
            {
                "trade_date": row.get("trade_date") or "-",
                "stock_code": stock_code,
                "stock_name": row.get("stock_name") or "",
                "final_action": row.get("final_action") or "-",
                "total_score": f'{float(row.get("total_score") or 0):.2f}',
                "priority_rank": row.get("priority_rank") or "-",
                "triggered_strategy_count": row.get("triggered_strategy_count") or 0,
                "quality_status": _normalize_quality_status(row.get("quality_status")),
                "quality_status_label": _quality_status_label(
                    row.get("quality_status")
                ),
                "execution_score": float(row.get("execution_score") or 0.0),
                "quality_summary": str(row.get("quality_summary") or ""),
                "strategy_summary": strategy_summary,
                "recommendation_status": HISTORY_STATUS_LABELS.get(status_code, status_code or "-"),
                "status_class": HISTORY_STATUS_CLASSES.get(status_code, "muted"),
                "snapshot_items": [
                    {"label": "1d", "value": format_display_percent((snapshot_map.get("1d") or {}).get("return_pct"))},
                    {"label": "3d", "value": format_display_percent((snapshot_map.get("3d") or {}).get("return_pct"))},
                    {"label": "5d", "value": format_display_percent((snapshot_map.get("5d") or {}).get("return_pct"))},
                    {"label": "10d", "value": format_display_percent((snapshot_map.get("10d") or {}).get("return_pct"))},
                    {"label": "20d", "value": format_display_percent((snapshot_map.get("20d") or {}).get("return_pct"))},
                ],
            }
        )
    return history


def _present_lifecycle_summary(summary: dict[str, Any]) -> dict[str, Any]:
    status_code = str(summary.get("current_status_code") or "pending_snapshot")
    return {
        "status_label": HISTORY_STATUS_LABELS.get(status_code, status_code or "-"),
        "status_class": HISTORY_STATUS_CLASSES.get(status_code, "muted"),
        "holding_days": int(summary.get("holding_days") or 0),
        "return_pct": format_display_percent(float(summary.get("current_or_final_return_pct") or 0.0)),
        "max_runup_pct": format_display_percent(float(summary.get("max_runup_pct") or 0.0)),
        "max_drawdown_pct": format_display_percent(float(summary.get("max_drawdown_pct") or 0.0)),
        "review_outcome_label": summary.get("review_outcome_label") or "未复盘",
        "has_review": bool(summary.get("has_review")),
    }


def _present_same_stock_history(recommendation_history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for item in recommendation_history:
        position = item["position"]
        lifecycle_summary = _present_lifecycle_summary(item["lifecycle_summary"])
        rows.append(
            {
                "open_trade_date": position.get("open_trade_date") or "-",
                "open_action": position.get("open_action") or "-",
                "strategy_bundle": position.get("strategy_bundle") or "-",
                "status_label": lifecycle_summary["status_label"],
                "status_class": lifecycle_summary["status_class"],
                "holding_days": lifecycle_summary["holding_days"],
                "return_pct": lifecycle_summary["return_pct"],
                "max_drawdown_pct": lifecycle_summary["max_drawdown_pct"],
                "review_outcome_label": lifecycle_summary["review_outcome_label"],
            }
        )
    return rows


def _present_review_overview_cards(overview: dict[str, Any]) -> list[dict[str, Any]]:
    outcome_counts = overview["outcome_counts"]
    return [
        {
            "label": "复盘总数",
            "value": overview["review_count"],
            "hint": "已经完成平仓并写入复盘的推荐。",
        },
        {
            "label": "成功笔数",
            "value": outcome_counts["positive"],
            "hint": "结果标签为 positive 的记录数。",
        },
        {
            "label": "平均收益",
            "value": format_display_percent(float(overview["average_return_pct"])),
            "hint": "所有已复盘记录的平均收益率。",
        },
        {
            "label": "平均最大回撤",
            "value": format_display_percent(float(overview["average_max_drawdown_pct"])),
            "hint": "持仓过程中平均最深回撤。",
        },
    ]


def _build_quality_panel(
    *,
    merged_row: Any,
    quality_audit: dict[str, Any] | None,
) -> dict[str, Any]:
    source: dict[str, Any] = {}
    if merged_row is not None:
        source.update(dict(merged_row))
    if quality_audit:
        source.update(dict(quality_audit))

    quality_status = _normalize_quality_status(source.get("quality_status"))
    rule_outcomes = list(source.get("rule_outcomes") or source.get("quality_reasons") or [])
    return {
        "quality_status": quality_status,
        "quality_status_label": _quality_status_label(quality_status),
        "execution_score": float(source.get("execution_score") or 0.0),
        "quality_summary": str(source.get("quality_summary") or ""),
        "rule_outcomes": [
            {
                "rule_code": str(item.get("rule_code") or ""),
                "rule_title": str(item.get("rule_title") or item.get("rule_code") or "-"),
                "decision_effect": str(item.get("decision_effect") or ""),
                "score_delta": float(item.get("score_delta") or 0.0),
                "severity": str(item.get("severity") or ""),
                "message": str(item.get("message") or ""),
            }
            for item in rule_outcomes
        ],
        "risk_flags": [str(flag) for flag in source.get("risk_flags") or [] if flag],
        "has_quality_context": bool(
            quality_status or source.get("quality_summary") or rule_outcomes
        ),
    }


def _normalize_quality_status(value: Any) -> str:
    normalized = str(value or "").strip().lower()
    if normalized in QUALITY_STATUS_LABELS:
        return normalized
    return "watch" if normalized else ""


def _quality_status_label(value: Any) -> str:
    normalized = _normalize_quality_status(value)
    if not normalized:
        return "-"
    return QUALITY_STATUS_LABELS.get(normalized, normalized)
