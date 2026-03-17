from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.db.init_db import init_db
from config.settings import PROJECT_ROOT, load_settings
from app.web.presenters import (
    build_strategy_evaluation_detail_view,
    build_strategy_evaluation_overview_view,
    build_strategy_top10_decision_view,
    build_strategy_top10_history_view,
    build_dashboard_execution_view,
    build_dashboard_runtime_summary,
    build_history_page_view,
    build_reviews_page_view,
    build_runtime_ops_view,
    build_stock_detail_view,
    load_strategy_catalog,
)
from engine.quality_audit_store import QualityAuditStore
from engine.strategy_decision_review import build_decision_followups
from engine.strategy_evaluation_store import StrategyEvaluationStore


router = APIRouter()
templates = Jinja2Templates(directory=str(PROJECT_ROOT / "app" / "templates"))


def _open_app_db() -> sqlite3.Connection:
    settings = load_settings()
    db_path = init_db(settings.app_db_path)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def _strategy_store() -> StrategyEvaluationStore:
    settings = load_settings()
    db_path = init_db(settings.app_db_path)
    return StrategyEvaluationStore(db_path)


def _quality_audit_store() -> QualityAuditStore:
    settings = load_settings()
    db_path = init_db(settings.app_db_path)
    return QualityAuditStore(db_path)


def _load_strategy_management_catalog() -> list[dict[str, object]]:
    candidate_pool_path = PROJECT_ROOT / "config" / "strategy_candidate_pool.json"
    try:
        return load_strategy_catalog(candidate_pool_path)
    except TypeError:
        return load_strategy_catalog()


def _load_json_list(value: str | None) -> list[object]:
    if not value:
        return []
    try:
        loaded = json.loads(value)
    except json.JSONDecodeError:
        return []
    return loaded if isinstance(loaded, list) else []


def _latest_dashboard_inputs() -> tuple[str | None, list[dict[str, object]], list[sqlite3.Row]]:
    conn = _open_app_db()
    try:
        trade_date_row = conn.execute("select max(trade_date) from daily_merged_recommendations").fetchone()
        trade_date = trade_date_row[0] if trade_date_row and trade_date_row[0] else None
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
              mr.is_watch_only,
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
            order by stock_code asc, reason_score desc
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
        return trade_date, parsed_rows, list(signal_rows)
    finally:
        conn.close()


def _stock_detail(stock_code: str):
    conn = _open_app_db()
    try:
        merged = conn.execute(
            """
            select
              mr.trade_date,
              mr.stock_code,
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
              mr.is_watch_only,
              mr.is_blocked,
              coalesce(ds.stock_name, rp.stock_name, '') as stock_name
            from daily_merged_recommendations mr
            left join (
              select stock_code, max(stock_name) as stock_name
              from daily_strategy_signals
              group by stock_code
            ) ds
              on ds.stock_code = mr.stock_code
            left join (
              select stock_code, max(stock_name) as stock_name
              from recommendation_positions
              group by stock_code
            ) rp
              on rp.stock_code = mr.stock_code
            where mr.stock_code = ?
            order by mr.trade_date desc
            limit 1
            """,
            (stock_code,),
        ).fetchone()
        merged_row = dict(merged) if merged is not None else None
        if merged_row is not None:
            merged_row["quality_reasons"] = _load_json_list(
                str(merged_row.pop("quality_reasons_json", "") or "")
            )
            merged_row["risk_flags"] = _load_json_list(
                str(merged_row.pop("risk_flags_json", "") or "")
            )
        raw_rows = conn.execute(
            """
            select trade_date, stock_code, stock_name, strategy_id, raw_action, reason_score, reason_text, chart_payload_path
            from daily_strategy_signals
            where stock_code = ?
            order by trade_date desc, reason_score desc
            """,
            (stock_code,),
        ).fetchall()
        history_rows = conn.execute(
            """
            select trade_date, stock_code, final_action, total_score, merge_reason, triggered_strategy_count
            from daily_merged_recommendations
            where stock_code = ?
            order by trade_date desc
            """,
            (stock_code,),
        ).fetchall()
        position_rows = conn.execute(
            """
            select
              id,
              stock_code,
              stock_name,
              strategy_bundle,
              open_trade_date,
              open_action,
              open_price,
              current_status,
              close_trade_date,
              close_action,
              close_price,
              close_reason,
              is_closed
            from recommendation_positions
            where stock_code = ?
            order by open_trade_date desc, id desc
            """,
            (stock_code,),
        ).fetchall()
        snapshot_rows = conn.execute(
            """
            select
              ps.position_id,
              ps.window_tag,
              ps.holding_days,
              ps.return_pct,
              ps.max_runup_pct,
              ps.max_drawdown_pct
            from recommendation_performance_snapshots ps
            join recommendation_positions rp
              on rp.id = ps.position_id
            where rp.stock_code = ?
            order by rp.open_trade_date desc, ps.holding_days asc, ps.id asc
            """,
            (stock_code,),
        ).fetchall()
        review_rows = conn.execute(
            """
            select
              rr.position_id,
              rr.review_status,
              rr.outcome_label,
              rr.summary_text,
              rr.open_trade_date,
              rr.close_trade_date,
              rr.holding_days,
              rr.return_pct,
              rr.open_action,
              rr.close_action,
              rr.strategy_bundle,
              rr.close_reason,
              rr.max_drawdown_pct,
              rr.max_runup_pct
            from recommendation_reviews rr
            join recommendation_positions rp
              on rp.id = rr.position_id
            where rp.stock_code = ?
            order by rr.id desc
            """,
            (stock_code,),
        ).fetchall()
        chart_payload = {}
        chart_path = next((row["chart_payload_path"] for row in raw_rows if row["chart_payload_path"]), "")
        if chart_path:
            payload_path = Path(chart_path)
            if payload_path.exists():
                chart_payload = json.loads(payload_path.read_text(encoding="utf-8"))
        quality_audit = _quality_audit_store().load_latest_audit(stock_code)
        return build_stock_detail_view(
            stock_code=stock_code,
            merged_row=merged_row,
            signal_rows=list(raw_rows),
            chart_payload=chart_payload,
            history_rows=list(history_rows),
            position_rows=list(position_rows),
            snapshot_rows=list(snapshot_rows),
            review_rows=list(review_rows),
            strategy_catalog=load_strategy_catalog(),
            quality_audit=quality_audit,
        )
    finally:
        conn.close()


def _history_page_view():
    conn = _open_app_db()
    try:
        merged_rows = conn.execute(
            """
            select
              mr.trade_date,
              mr.stock_code,
              coalesce(ds.stock_name, rp.stock_name, '') as stock_name,
              mr.final_action,
              mr.total_score,
              mr.priority_rank,
              mr.triggered_strategy_count,
              mr.quality_status,
              mr.execution_score,
              mr.quality_summary
            from daily_merged_recommendations mr
            left join (
              select stock_code, max(stock_name) as stock_name
              from daily_strategy_signals
              group by stock_code
            ) ds
              on ds.stock_code = mr.stock_code
            left join (
              select stock_code, max(stock_name) as stock_name
              from recommendation_positions
              group by stock_code
            ) rp
              on rp.stock_code = mr.stock_code
            order by mr.trade_date desc, mr.priority_rank asc
            """
        ).fetchall()
        signal_rows = conn.execute(
            """
            select trade_date, stock_code, strategy_id, reason_score
            from daily_strategy_signals
            order by trade_date desc, reason_score desc
            """
        ).fetchall()
        position_rows = conn.execute(
            """
            select id, stock_code, stock_name, strategy_bundle, open_trade_date, current_status, close_trade_date, is_closed
            from recommendation_positions
            order by id desc
            """
        ).fetchall()
        snapshot_rows = conn.execute(
            """
            select position_id, window_tag, holding_days, return_pct, max_drawdown_pct, max_runup_pct
            from recommendation_performance_snapshots
            order by id asc
            """
        ).fetchall()
        review_rows = conn.execute(
            """
            select position_id, review_status, outcome_label, summary_text, holding_days, return_pct, max_drawdown_pct, max_runup_pct
            from recommendation_reviews
            order by id desc
            """
        ).fetchall()
        return build_history_page_view(
            merged_rows=list(merged_rows),
            signal_rows=list(signal_rows),
            position_rows=list(position_rows),
            snapshot_rows=list(snapshot_rows),
            review_rows=list(review_rows),
            strategy_catalog=load_strategy_catalog(),
        )
    finally:
        conn.close()


def _review_rows():
    conn = _open_app_db()
    try:
        rows = conn.execute(
            """
            select
              rr.position_id,
              rr.review_status,
              rr.outcome_label,
              rr.summary_text,
              rr.open_trade_date,
              rr.close_trade_date,
              rr.holding_days,
              rr.return_pct,
              rr.open_action,
              rr.close_action,
              rr.strategy_bundle,
              rr.close_reason,
              rr.max_drawdown_pct,
              rr.max_runup_pct,
              coalesce(rp.stock_code, '') as stock_code,
              coalesce(rp.stock_name, '') as stock_name
            from recommendation_reviews rr
            left join recommendation_positions rp
              on rp.id = rr.position_id
            order by rr.id desc
            """
        ).fetchall()
        review_rows = list(rows)
        opening_quality_map: dict[tuple[str, str], dict[str, object]] = {}
        quality_store = _quality_audit_store()
        for row in review_rows:
            stock_code = str(row["stock_code"] or "")
            open_trade_date = str(row["open_trade_date"] or "")
            if not stock_code or not open_trade_date:
                continue
            key = (stock_code, open_trade_date)
            if key in opening_quality_map:
                continue
            quality_audit = quality_store.load_opening_audit_for_position(
                stock_code=stock_code,
                open_trade_date=open_trade_date,
            )
            if quality_audit is not None:
                opening_quality_map[key] = quality_audit
        return build_reviews_page_view(
            review_rows,
            opening_quality_map=opening_quality_map,
        )
    finally:
        conn.close()


def _strategy_evaluation_overview_page() -> dict[str, object]:
    store = _strategy_store()
    snapshot = store.load_latest_snapshot()
    recent_runs = store.list_runs()
    if snapshot is None:
        return {
            "run": None,
            "snapshot": None,
            "overview_view": None,
            "recent_runs": recent_runs,
        }

    run = store.load_run(int(snapshot["evaluation_run_id"]))
    results = store.load_results(int(snapshot["evaluation_run_id"]))
    return {
        "run": run,
        "snapshot": snapshot,
        "overview_view": build_strategy_evaluation_overview_view(
            snapshot=snapshot,
            results=results,
            strategy_catalog=_load_strategy_management_catalog(),
        ),
        "recent_runs": recent_runs,
    }


def _load_recent_strategy_hits(strategy_id: str) -> list[dict[str, object]]:
    conn = _open_app_db()
    try:
        rows = conn.execute(
            """
            select trade_date, stock_code, stock_name, raw_action, reason_text, reason_score
            from daily_strategy_signals
            where strategy_id = ?
            order by trade_date desc, reason_score desc, id desc
            limit 5
            """,
            (strategy_id,),
        ).fetchall()
        return [
            {
                "trade_date": str(row["trade_date"] or ""),
                "stock_code": str(row["stock_code"] or ""),
                "stock_name": str(row["stock_name"] or ""),
                "raw_action": str(row["raw_action"] or ""),
                "reason_text": str(row["reason_text"] or ""),
                "reason_score": float(row["reason_score"] or 0.0),
                "return_pct": None,
            }
            for row in rows
        ]
    finally:
        conn.close()


def _strategy_evaluation_detail_page(
    run_id: int,
    *,
    strategy_id: str | None = None,
) -> dict[str, object] | None:
    store = _strategy_store()
    run = store.load_run(run_id)
    results = store.load_results(run_id)
    snapshot = store.load_snapshot_by_run(run_id)
    if run is None or not results:
        return None

    selected_result = next(
        (item for item in results if item["strategy_id"] == strategy_id),
        results[0],
    )
    selected_strategy_id = str(selected_result["strategy_id"])
    peer_results = [
        item for item in results if item["strategy_id"] != selected_strategy_id
    ][:3]
    return {
        "run": run,
        "snapshot": snapshot,
        "ranked_results": results,
        "detail_view": build_strategy_evaluation_detail_view(
            strategy_catalog=_load_strategy_management_catalog(),
            strategy_result=selected_result,
            strategy_id=selected_strategy_id,
            recent_hits=_load_recent_strategy_hits(selected_strategy_id),
            peer_results=peer_results,
        ),
    }


def _strategy_top10_decision_page(snapshot_id: int) -> dict[str, object] | None:
    store = _strategy_store()
    snapshot = store.load_snapshot(snapshot_id)
    if snapshot is None:
        return None
    run = store.load_run(int(snapshot["evaluation_run_id"]))
    results = store.load_results(int(snapshot["evaluation_run_id"]))
    decision = store.load_decision(snapshot_id)
    return {
        "run": run,
        "snapshot": snapshot,
        "decision": decision,
        "decision_view": build_strategy_top10_decision_view(
            snapshot=snapshot,
            results=results,
            strategy_catalog=_load_strategy_management_catalog(),
        ),
    }


def _strategy_top10_history_page() -> dict[str, object]:
    store = _strategy_store()
    decisions = []
    for row in store.list_decisions():
        effective_top10 = list(row.get("effective_top10") or row.get("candidate_top10") or [])
        decisions.append(
            {
                **row,
                "followups": build_decision_followups(
                    effective_top10=effective_top10,
                ),
            }
        )
    return {
        "history_view": build_strategy_top10_history_view(
            decisions=decisions,
            strategy_catalog=_load_strategy_management_catalog(),
        ),
        "decision_rows": decisions,
    }


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    trade_date, recommendation_rows, signal_rows = _latest_dashboard_inputs()
    settings = load_settings()
    runtime_summary = build_dashboard_runtime_summary(
        app_db_path=settings.app_db_path,
        market_db_path=settings.market_db_path,
        market_update_time=settings.market_update_time,
        strategy_scan_time=settings.strategy_scan_time,
        daily_push_time=settings.daily_push_time,
        data_mode="refresh_local_db_then_scan_local_db",
        ensure_app_db=True,
    )
    dashboard_view = build_dashboard_execution_view(
        trade_date=trade_date,
        recommendation_rows=recommendation_rows,
        signal_rows=signal_rows,
        runtime_summary=runtime_summary,
        strategy_catalog=load_strategy_catalog(),
    )
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "dashboard_view": dashboard_view,
        },
    )


@router.get("/stocks/{stock_code}", response_class=HTMLResponse)
def stock_detail(request: Request, stock_code: str):
    detail = _stock_detail(stock_code)
    return templates.TemplateResponse(
        request,
        "stock_detail.html",
        {
            "detail": detail,
        },
    )


@router.get("/history", response_class=HTMLResponse)
def history_page(request: Request):
    return templates.TemplateResponse(
        request,
        "history.html",
        {
            "history_view": _history_page_view(),
        },
    )


@router.get("/reviews", response_class=HTMLResponse)
def reviews_page(request: Request):
    return templates.TemplateResponse(
        request,
        "reviews.html",
        {
            "review_view": _review_rows(),
        },
    )


@router.get("/ops", response_class=HTMLResponse)
def ops_page(request: Request):
    settings = load_settings()
    runtime_view = build_runtime_ops_view(
        app_db_path=settings.app_db_path,
        market_db_path=settings.market_db_path,
        market_update_time=settings.market_update_time,
        strategy_scan_time=settings.strategy_scan_time,
        daily_push_time=settings.daily_push_time,
        data_mode="refresh_local_db_then_scan_local_db",
        ensure_app_db=True,
    )
    return templates.TemplateResponse(
        request,
        "ops.html",
        {
            "runtime_view": runtime_view,
        },
    )


@router.get("/strategy-evaluations", response_class=HTMLResponse)
def strategy_evaluations_page(request: Request):
    return templates.TemplateResponse(
        request,
        "strategy_evaluations.html",
        _strategy_evaluation_overview_page(),
    )


@router.get("/strategy-evaluations/{run_id}", response_class=HTMLResponse)
def strategy_evaluation_detail_page(
    request: Request,
    run_id: int,
    strategy_id: str | None = None,
):
    page = _strategy_evaluation_detail_page(run_id, strategy_id=strategy_id)
    if page is None:
        raise HTTPException(status_code=404, detail="strategy evaluation run not found")
    return templates.TemplateResponse(
        request,
        "strategy_evaluation_detail.html",
        page,
    )


@router.get("/strategy-top10/decisions/{snapshot_id}", response_class=HTMLResponse)
def strategy_top10_decision_page(request: Request, snapshot_id: int):
    page = _strategy_top10_decision_page(snapshot_id)
    if page is None:
        raise HTTPException(status_code=404, detail="strategy top10 snapshot not found")
    return templates.TemplateResponse(
        request,
        "strategy_top10_decision.html",
        page,
    )


@router.get("/strategy-top10/history", response_class=HTMLResponse)
def strategy_top10_history_page(request: Request):
    return templates.TemplateResponse(
        request,
        "strategy_top10_history.html",
        _strategy_top10_history_page(),
    )
