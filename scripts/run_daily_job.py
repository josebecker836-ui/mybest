from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db.init_db import init_db
from config.settings import load_settings
from engine.action_merger import RawSignal, merge_signals
from engine.charts import build_stock_chart_payload
from engine.lifecycle import load_effective_open_positions, upsert_position
from engine.performance import (
    compute_window_snapshots,
    load_price_path,
    summarize_price_path,
    write_snapshots,
)
from engine.quality_audit_store import QualityAuditStore
from engine.recommendation_quality_enricher import enrich_recommendations
from engine.recommendation_snapshot import build_recommendation_snapshot
from engine.runtime_diagnosis import load_runtime_diagnosis
from engine.review_writer import write_review
from engine.signal_runner import fetch_latest_trade_date, run_daily_strategy_scan
from engine.signal_quality_evaluator import (
    DEFAULT_THRESHOLDS,
    quality_thresholds_from_settings,
)
from engine.strategy_evaluation_store import StrategyEvaluationStore
from engine.strategy_registry import resolve_effective_catalog
from integrations.feishu.client import FeishuClient
from integrations.feishu.formatter import DETAIL_BATCH_SIZE, build_push_plan
from integrations.market_data.update_adapter import run_market_update

JOB_MARKET_UPDATE = "market_data_update"
JOB_STRATEGY_SCAN = "daily_strategy_scan"
JOB_PUSH = "daily_recommendation_push"
DATA_MODE = "refresh_local_db_then_scan_local_db"


def _resolve_run_date(run_date: str | None = None) -> str:
    return run_date or datetime.now().strftime("%Y%m%d")


def _resolve_output_dir(project_root: Path, configured_path: str) -> Path:
    candidate = Path(configured_path)
    return candidate if candidate.is_absolute() else project_root / candidate


def _copied_update_script_path(project_root: Path) -> Path:
    return project_root / "integrations" / "market_data" / "copied_update_data.py"


def _current_timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _app_base_url(settings) -> str:
    return str(
        getattr(settings, "app_base_url", "http://localhost:8000")
        or "http://localhost:8000"
    ).rstrip("/")


def _ops_url(settings) -> str:
    return f"{_app_base_url(settings)}/ops"


def _load_strategy_catalog(project_root: Path) -> list[dict[str, Any]]:
    return resolve_effective_catalog(project_root, load_settings().app_db_path)


def _load_strategy_quality_lookup(
    app_db_path: str | Path,
) -> dict[str, dict[str, Any]]:
    store = StrategyEvaluationStore(app_db_path)
    run_id: int | None = None

    for decision in store.list_decisions(limit=20):
        if str(decision.get("decision_status") or "") != "confirmed":
            continue
        candidate = int(decision.get("evaluation_run_id") or 0)
        if candidate > 0:
            run_id = candidate
            break

    if run_id is None:
        latest_runs = store.list_runs(limit=1)
        if latest_runs:
            run_id = int(latest_runs[0].get("id") or 0) or None

    if run_id is None:
        return {}

    lookup: dict[str, dict[str, Any]] = {}
    for row in store.load_results(run_id):
        strategy_id = str(row.get("strategy_id") or "")
        if strategy_id:
            lookup[strategy_id] = row
    return lookup


def _write_effective_strategy_catalog(
    project_root: Path,
    *,
    app_db_path: str | Path,
) -> Path:
    catalog = resolve_effective_catalog(project_root, app_db_path)
    runtime_dir = project_root / "storage" / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    output_path = runtime_dir / "effective_strategy_catalog.json"
    output_path.write_text(
        json.dumps(catalog, ensure_ascii=False),
        encoding="utf-8",
    )
    return output_path


def _chunk_items(items: list[dict[str, Any]], size: int = DETAIL_BATCH_SIZE) -> list[list[dict[str, Any]]]:
    return [items[index:index + size] for index in range(0, len(items), size)]


def _build_push_snapshot(
    settings,
    *,
    trade_date: str | None,
    rows: list[dict[str, Any]],
    status: str,
    block_reason: str = "",
) -> dict[str, Any]:
    return build_recommendation_snapshot(
        trade_date=trade_date,
        rows=rows,
        strategy_catalog=resolve_effective_catalog(PROJECT_ROOT, settings.app_db_path),
        app_base_url=_app_base_url(settings),
        status=status,
        block_reason=block_reason,
    )


def _summarize_push_delivery(
    *,
    push_plan: dict[str, Any],
    delivery_results: list[dict[str, Any]],
) -> dict[str, Any]:
    overview_result = next(
        (item for item in delivery_results if str(item.get("message_kind")) == "overview"),
        None,
    )
    detail_results = [
        item for item in delivery_results if str(item.get("message_kind")) == "detail"
    ]
    detail_sent_count = sum(1 for item in detail_results if bool(item.get("success")))
    detail_failed_count = sum(1 for item in detail_results if not bool(item.get("success")))
    return {
        "overview_sent": bool(overview_result and overview_result.get("success")),
        "overview_content": str(push_plan.get("overview", {}).get("content") or ""),
        "detail_sent_count": detail_sent_count,
        "detail_failed_count": detail_failed_count,
    }


def _ensure_reference_price(market_db_path: str | Path, stock_code: str, trade_date: str) -> float:
    conn = sqlite3.connect(str(market_db_path))
    try:
        row = conn.execute(
            "select close from stock_daily where ts_code = ? and trade_date = ?",
            (stock_code, trade_date),
        ).fetchone()
        return float(row[0]) if row else 0.0
    finally:
        conn.close()


def _stock_name_map(market_db_path: str | Path) -> dict[str, str]:
    conn = sqlite3.connect(str(market_db_path))
    try:
        rows = conn.execute("select ts_code, name from stock_basic").fetchall()
        return {row[0]: row[1] for row in rows}
    finally:
        conn.close()


def _purge_same_day_outputs(app_db_path: str | Path, trade_date: str) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        conn.execute("delete from push_items where trade_date = ?", (trade_date,))
        conn.execute("delete from push_batches where trade_date = ?", (trade_date,))
        conn.execute(
            "delete from quality_rule_outcomes where trade_date = ?",
            (trade_date,),
        )
        conn.execute(
            "delete from recommendation_quality_audits where trade_date = ?",
            (trade_date,),
        )
        conn.execute("delete from daily_strategy_signals where trade_date = ?", (trade_date,))
        conn.execute(
            "delete from daily_merged_recommendations where trade_date = ?",
            (trade_date,),
        )
        conn.commit()
    finally:
        conn.close()


def _purge_same_day_push_records(app_db_path: str | Path, trade_date: str) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        conn.execute("delete from push_items where trade_date = ?", (trade_date,))
        conn.execute("delete from push_batches where trade_date = ?", (trade_date,))
        conn.commit()
    finally:
        conn.close()


def _persist_raw_signals(app_db_path: str | Path, signals) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        for signal in signals:
            conn.execute(
                """
                insert into daily_strategy_signals
                (trade_date, stock_code, stock_name, strategy_id, raw_action, reason_score, reason_text, chart_payload_path, features_json)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    signal.trade_date,
                    signal.stock_code,
                    signal.stock_name,
                    signal.strategy_id,
                    signal.raw_action,
                    signal.reason_score,
                    signal.reason_text,
                    signal.chart_payload_path,
                    signal.features_json,
                ),
            )
        conn.commit()
    finally:
        conn.close()


def _merge_for_day(signals, market_db_path: str | Path, app_db_path: str | Path):
    if not signals:
        return []

    trade_date = signals[0].trade_date
    names = _stock_name_map(market_db_path)
    effective_positions = load_effective_open_positions(app_db_path, trade_date)
    grouped: dict[str, list] = {}
    for signal in signals:
        grouped.setdefault(signal.stock_code, []).append(signal)

    merged_rows: list[dict[str, Any]] = []
    for stock_code, group in grouped.items():
        raw = [
            RawSignal(
                stock_code=item.stock_code,
                strategy_id=item.strategy_id,
                raw_action=item.raw_action,
                reason_score=item.reason_score,
            )
            for item in group
        ]
        merged = merge_signals(raw)
        has_position = stock_code in effective_positions
        final_action = merged.final_action
        if has_position:
            if final_action == "买入":
                final_action = "加仓" if merged.direction_count >= 2 else "持有"
            elif final_action == "观察":
                final_action = "持有"
        elif final_action in {"卖出", "减仓"}:
            final_action = "观察"

        strategy_names = list(dict.fromkeys(item.strategy_id for item in group))
        merged_rows.append(
            {
                "trade_date": trade_date,
                "stock_code": stock_code,
                "stock_name": names.get(stock_code, stock_code),
                "final_action": final_action,
                "priority_rank": 0,
                "triggered_strategy_count": merged.triggered_strategy_count,
                "total_score": merged.total_score,
                "merge_reason": "；".join(sorted({item.reason_text for item in group})),
                "risk_level": (
                    "high"
                    if final_action in {"卖出", "减仓"}
                    else "medium"
                    if final_action in {"买入", "加仓"}
                    else "low"
                ),
                "strategy_bundle": json.dumps(strategy_names, ensure_ascii=False),
                "strategy_names": strategy_names,
                "detail_path": f"/stocks/{stock_code}",
            }
        )

    merged_rows.sort(
        key=lambda item: (item["triggered_strategy_count"], item["total_score"]),
        reverse=True,
    )
    for index, item in enumerate(merged_rows, start=1):
        item["priority_rank"] = index
    return merged_rows


def _persist_merged(app_db_path: str | Path, merged_rows: list[dict[str, Any]]) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        for item in merged_rows:
            conn.execute(
                """
                insert into daily_merged_recommendations
                (
                    trade_date, stock_code, final_action, total_score, merge_reason,
                    risk_level, priority_rank, triggered_strategy_count, quality_status,
                    execution_score, quality_summary, quality_reasons_json,
                    risk_flags_json, score_components_json, is_watch_only, is_blocked
                )
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["trade_date"],
                    item["stock_code"],
                    item["final_action"],
                    item["total_score"],
                    item["merge_reason"],
                    item["risk_level"],
                    item["priority_rank"],
                    item["triggered_strategy_count"],
                    str(item.get("quality_status") or "watch"),
                    float(item.get("execution_score") or 0.0),
                    str(item.get("quality_summary") or ""),
                    json.dumps(item.get("quality_reasons") or [], ensure_ascii=False),
                    json.dumps(item.get("risk_flags") or [], ensure_ascii=False),
                    json.dumps(item.get("score_components") or {}, ensure_ascii=False),
                    int(bool(item.get("is_watch_only"))),
                    int(bool(item.get("is_blocked"))),
                ),
            )
        conn.commit()
    finally:
        conn.close()


def _persist_push_records(
    app_db_path: str | Path,
    *,
    trade_date: str,
    snapshot: dict[str, Any],
    push_plan: dict[str, Any],
    delivery_results: list[dict[str, Any]],
) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        message_map = {
            (str(message.get("message_kind") or "detail"), int(message.get("batch_no") or 0)): message
            for message in [push_plan.get("overview", {}), *list(push_plan.get("details") or [])]
        }
        detail_batches = {
            batch_no: batch_rows
            for batch_no, batch_rows in enumerate(
                _chunk_items(list(snapshot.get("items") or [])),
                start=1,
            )
        }
        for result in delivery_results:
            message_kind = str(result.get("message_kind") or "detail")
            batch_no = int(result.get("batch_no") or 0)
            batch_rows = detail_batches.get(batch_no, []) if message_kind == "detail" else []
            message = message_map.get((message_kind, batch_no), {})
            payload = {
                "message_kind": message_kind,
                "batch_no": batch_no,
                "content": str(message.get("content") or ""),
                "items": batch_rows,
            }
            cur = conn.execute(
                """
                insert into push_batches
                (trade_date, batch_no, message_kind, message_count, push_channel, push_status, payload_snapshot)
                values (?, ?, ?, ?, 'feishu', ?, ?)
                """,
                (
                    trade_date,
                    batch_no,
                    message_kind,
                    1 if message_kind == "overview" else len(batch_rows),
                    "success" if bool(result.get("success")) else "failed",
                    json.dumps(payload, ensure_ascii=False),
                ),
            )
            batch_id = cur.lastrowid
            if message_kind != "detail":
                continue
            for item in batch_rows:
                conn.execute(
                    """
                    insert into push_items (batch_id, trade_date, stock_code, final_action, priority_rank, summary_text)
                    values (?, ?, ?, ?, ?, ?)
                    """,
                        (
                            batch_id,
                            trade_date,
                            item["stock_code"],
                            item["final_action"],
                            item["priority_rank"],
                            str(item.get("primary_reason") or item.get("summary_reason") or ""),
                        ),
                    )
        conn.commit()
    finally:
        conn.close()


def _update_positions_and_snapshots(settings, merged_rows: list[dict[str, Any]]) -> None:
    for item in merged_rows:
        price = _ensure_reference_price(
            settings.market_db_path,
            item["stock_code"],
            item["trade_date"],
        )
        position = upsert_position(
            settings.app_db_path,
            stock_code=item["stock_code"],
            stock_name=item["stock_name"],
            strategy_bundle=item["strategy_bundle"],
            trade_date=item["trade_date"],
            action=item["final_action"],
            reference_price=price,
            merge_reason=item["merge_reason"],
        )
        if position.id is None:
            continue

        price_rows = load_price_path(
            market_db_path=settings.market_db_path,
            stock_code=item["stock_code"],
            start_date=position.open_trade_date,
            end_date=item["trade_date"],
        )
        snapshot_metrics = compute_window_snapshots(
            price_rows=price_rows,
            open_price=position.open_price,
        )
        write_snapshots(
            settings.app_db_path,
            position_id=position.id,
            snapshots=snapshot_metrics,
        )

        if not position.is_closed:
            continue

        summary = summarize_price_path(
            price_rows=price_rows,
            open_price=position.open_price,
        )
        if summary is None:
            continue
        write_review(
            settings.app_db_path,
            position_id=position.id,
            review_status="closed",
            outcome_label="positive" if summary.return_pct >= 0 else "negative",
            summary_text=(
                f"{item['stock_code']} 在 {item['trade_date']} 因 {item['final_action']} 信号结束跟踪，"
                f"区间收益 {summary.return_pct * 100:.2f}%。"
            ),
            open_trade_date=position.open_trade_date,
            close_trade_date=position.close_trade_date or summary.snapshot_date,
            holding_days=summary.holding_days,
            return_pct=summary.return_pct,
            open_action=position.open_action,
            close_action=position.close_action,
            strategy_bundle=position.strategy_bundle,
            close_reason=position.close_reason,
            max_drawdown_pct=summary.max_drawdown_pct,
            max_runup_pct=summary.max_runup_pct,
        )


def _save_job_state(
    app_db_path: str | Path,
    *,
    run_date: str,
    job_name: str,
    status: str,
    trade_date: str = "",
    message: str = "",
    payload: dict[str, Any] | None = None,
) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        conn.execute(
            """
            insert into daily_job_states
            (run_date, job_name, status, trade_date, message, payload_json, updated_at)
            values (?, ?, ?, ?, ?, ?, ?)
            on conflict(run_date, job_name) do update set
              status = excluded.status,
              trade_date = excluded.trade_date,
              message = excluded.message,
              payload_json = excluded.payload_json,
              updated_at = excluded.updated_at
            """,
            (
                run_date,
                job_name,
                status,
                trade_date,
                message,
                json.dumps(payload or {}, ensure_ascii=False),
                _current_timestamp(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def _load_job_state(app_db_path: str | Path, *, run_date: str, job_name: str) -> dict[str, Any] | None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        row = conn.execute(
            """
            select run_date, job_name, status, trade_date, message, payload_json, updated_at
            from daily_job_states
            where run_date = ? and job_name = ?
            """,
            (run_date, job_name),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    payload: dict[str, Any]
    try:
        payload = json.loads(row[5] or "{}")
    except json.JSONDecodeError:
        payload = {"raw_payload": row[5]}

    return {
        "run_date": row[0],
        "job_name": row[1],
        "status": row[2],
        "trade_date": row[3],
        "message": row[4],
        "payload": payload,
        "updated_at": row[6],
    }


def _load_prepared_recommendations(app_db_path: str | Path, trade_date: str) -> list[dict[str, Any]]:
    conn = sqlite3.connect(str(app_db_path))
    try:
        merged_rows = conn.execute(
            """
            select
              trade_date, stock_code, final_action, total_score, merge_reason,
              risk_level, priority_rank, triggered_strategy_count, quality_status,
              execution_score, quality_summary, quality_reasons_json, risk_flags_json,
              score_components_json, is_watch_only, is_blocked
            from daily_merged_recommendations
            where trade_date = ?
            order by priority_rank asc, stock_code asc
            """,
            (trade_date,),
        ).fetchall()
        signal_rows = conn.execute(
            """
            select stock_code, stock_name, strategy_id
            from daily_strategy_signals
            where trade_date = ?
            order by id asc
            """,
            (trade_date,),
        ).fetchall()
    finally:
        conn.close()

    stock_names: dict[str, str] = {}
    strategy_map: dict[str, list[str]] = {}
    for stock_code, stock_name, strategy_id in signal_rows:
        stock_names.setdefault(stock_code, stock_name or stock_code)
        strategy_map.setdefault(stock_code, [])
        if strategy_id not in strategy_map[stock_code]:
            strategy_map[stock_code].append(strategy_id)

    recommendations: list[dict[str, Any]] = []
    for row in merged_rows:
        stock_code = row[1]
        triggered_strategy_ids = strategy_map.get(stock_code, [])
        quality_reasons = []
        risk_flags = []
        score_components: dict[str, Any] = {}
        if row[11]:
            try:
                quality_reasons = list(json.loads(row[11]))
            except json.JSONDecodeError:
                quality_reasons = []
        if row[12]:
            try:
                risk_flags = list(json.loads(row[12]))
            except json.JSONDecodeError:
                risk_flags = []
        if row[13]:
            try:
                payload = json.loads(row[13])
            except json.JSONDecodeError:
                payload = {}
            if isinstance(payload, dict):
                score_components = payload
        recommendations.append(
            {
                "trade_date": row[0],
                "stock_code": stock_code,
                "stock_name": stock_names.get(stock_code, stock_code),
                "final_action": row[2],
                "total_score": row[3],
                "merge_reason": row[4],
                "risk_level": row[5],
                "priority_rank": row[6],
                "triggered_strategy_count": row[7],
                "triggered_strategy_ids": triggered_strategy_ids,
                "strategy_names": triggered_strategy_ids,
                "detail_path": f"/stocks/{stock_code}",
                "quality_status": row[8],
                "execution_score": float(row[9] or 0.0),
                "quality_summary": str(row[10] or ""),
                "quality_reasons": quality_reasons,
                "risk_flags": risk_flags,
                "score_components": score_components,
                "is_watch_only": bool(row[14]),
                "is_blocked": bool(row[15]),
            }
        )
    return recommendations


def _build_blocked_result(
    *,
    run_date: str,
    trade_date: str | None,
    update_message: str,
    reason: str,
    diagnosis: dict[str, Any],
) -> dict[str, Any]:
    return {
        "status": "blocked",
        "run_date": run_date,
        "update_ok": True,
        "update_message": update_message,
        "trade_date": trade_date,
        "raw_signal_count": 0,
        "merged_count": 0,
        "push_batches": 0,
        "reason": reason,
        "diagnosis": diagnosis,
        "data_mode": DATA_MODE,
    }


def _save_blocked_scan_and_push(
    app_db_path: str | Path,
    *,
    run_date: str,
    trade_date: str | None,
    reason: str,
    result: dict[str, Any],
) -> None:
    for job_name in (JOB_STRATEGY_SCAN, JOB_PUSH):
        _save_job_state(
            app_db_path,
            run_date=run_date,
            job_name=job_name,
            status="blocked",
            trade_date=trade_date or "",
            message=reason,
            payload=result,
        )


def _prepare_recommendations(settings, *, run_date: str, update_message: str) -> dict[str, Any]:
    project_root = PROJECT_ROOT
    trade_date = fetch_latest_trade_date(settings.market_db_path)
    _purge_same_day_outputs(settings.app_db_path, trade_date)
    effective_catalog_path = _write_effective_strategy_catalog(
        project_root,
        app_db_path=settings.app_db_path,
    )

    signals = run_daily_strategy_scan(
        settings.market_db_path,
        effective_catalog_path,
        trade_date,
    )
    chart_dir = _resolve_output_dir(
        project_root,
        getattr(settings, "chart_storage_dir", "storage/charts"),
    )
    chart_cache: dict[str, str] = {}
    for signal in signals:
        if signal.stock_code not in chart_cache:
            chart_cache[signal.stock_code] = build_stock_chart_payload(
                settings.market_db_path,
                trade_date=signal.trade_date,
                stock_code=signal.stock_code,
                output_dir=chart_dir,
            )
        signal.chart_payload_path = chart_cache[signal.stock_code]

    _persist_raw_signals(settings.app_db_path, signals)
    merged_rows = _merge_for_day(signals, settings.market_db_path, settings.app_db_path)
    if all(
        hasattr(
            settings,
            field_name,
        )
        for field_name in (
            "quality_min_pass_execution_score",
            "quality_min_triggered_strategy_count_for_pass",
            "quality_max_pass_weak_strategy_count",
            "quality_watch_hot_return_3d",
            "quality_blocked_hot_return_3d",
            "quality_watch_volume_ratio_high",
            "quality_blocked_volume_ratio_high",
            "quality_watch_volume_ratio_low",
            "quality_blocked_volume_ratio_low",
            "quality_watch_conflicting_action_count",
            "quality_blocked_conflicting_action_count",
        )
    ):
        thresholds = quality_thresholds_from_settings(settings)
    else:
        thresholds = DEFAULT_THRESHOLDS
    quality_result = enrich_recommendations(
        merged_rows=merged_rows,
        signal_rows=list(signals),
        strategy_quality_lookup=_load_strategy_quality_lookup(settings.app_db_path),
        thresholds=thresholds,
    )
    _persist_merged(settings.app_db_path, quality_result.ordered_rows)
    QualityAuditStore(settings.app_db_path).replace_trade_date_audits(
        trade_date=trade_date,
        audits=quality_result.audit_rows,
    )
    _update_positions_and_snapshots(settings, quality_result.main_rows)

    result = {
        "status": "prepared",
        "run_date": run_date,
        "update_ok": True,
        "update_message": update_message,
        "trade_date": trade_date,
        "raw_signal_count": len(signals),
        "merged_count": len(quality_result.ordered_rows),
        "push_batches": 0,
        "data_mode": DATA_MODE,
    }
    _save_job_state(
        settings.app_db_path,
        run_date=run_date,
        job_name=JOB_STRATEGY_SCAN,
        status="prepared",
        trade_date=trade_date,
        message=f"prepared {len(quality_result.ordered_rows)} recommendations",
        payload=result,
    )
    return result


def run_market_update_job(run_date: str | None = None) -> dict[str, Any]:
    settings = load_settings()
    init_db(settings.app_db_path)
    effective_run_date = _resolve_run_date(run_date)
    copied_script = _copied_update_script_path(PROJECT_ROOT)
    update_ok, update_message = run_market_update(copied_script)

    if not update_ok:
        alert_sent = FeishuClient(getattr(settings, "feishu_webhook", "")).send_text(
            f"A股推荐任务失败：行情数据更新失败，原因：{update_message}"
        )
        result = {
            "status": "failed",
            "run_date": effective_run_date,
            "update_ok": False,
            "update_message": update_message,
            "trade_date": None,
            "raw_signal_count": 0,
            "merged_count": 0,
            "push_batches": 0,
            "alert_sent": alert_sent,
            "data_mode": DATA_MODE,
        }
        _save_job_state(
            settings.app_db_path,
            run_date=effective_run_date,
            job_name=JOB_MARKET_UPDATE,
            status="failed",
            message=update_message,
            payload=result,
        )
        return result

    trade_date: str | None
    try:
        trade_date = fetch_latest_trade_date(settings.market_db_path)
    except Exception:
        trade_date = None

    result = {
        "status": "updated",
        "run_date": effective_run_date,
        "update_ok": True,
        "update_message": update_message,
        "trade_date": trade_date,
        "raw_signal_count": 0,
        "merged_count": 0,
        "push_batches": 0,
        "data_mode": DATA_MODE,
    }
    _save_job_state(
        settings.app_db_path,
        run_date=effective_run_date,
        job_name=JOB_MARKET_UPDATE,
        status="updated",
        trade_date=trade_date or "",
        message=update_message,
        payload=result,
    )
    return result


def run_strategy_scan_job(run_date: str | None = None) -> dict[str, Any]:
    settings = load_settings()
    init_db(settings.app_db_path)
    effective_run_date = _resolve_run_date(run_date)
    update_state = _load_job_state(
        settings.app_db_path,
        run_date=effective_run_date,
        job_name=JOB_MARKET_UPDATE,
    )

    if update_state is None or update_state["status"] != "updated":
        update_result = run_market_update_job(run_date=effective_run_date)
        if not update_result["update_ok"]:
            _save_job_state(
                settings.app_db_path,
                run_date=effective_run_date,
                job_name=JOB_STRATEGY_SCAN,
                status="failed",
                message=update_result["update_message"],
                payload=update_result,
            )
            return update_result
        update_message = update_result["update_message"]
    else:
        update_message = str(update_state["payload"].get("update_message", update_state["message"]))

    diagnosis = load_runtime_diagnosis(
        app_db_path=settings.app_db_path,
        market_db_path=settings.market_db_path,
        run_date=effective_run_date,
    )
    if diagnosis["diagnosis_code"] == "market_data_stale":
        trade_date = (
            diagnosis.get("market_latest_trade_date")
            or update_state.get("trade_date")
            or None
        )
        result = _build_blocked_result(
            run_date=effective_run_date,
            trade_date=trade_date,
            update_message=update_message,
            reason="market_data_stale",
            diagnosis=diagnosis,
        )
        _save_blocked_scan_and_push(
            settings.app_db_path,
            run_date=effective_run_date,
            trade_date=trade_date,
            reason="market_data_stale",
            result=result,
        )
        return result

    try:
        return _prepare_recommendations(
            settings,
            run_date=effective_run_date,
            update_message=update_message,
        )
    except Exception as exc:
        result = {
            "status": "failed",
            "run_date": effective_run_date,
            "update_ok": True,
            "update_message": update_message,
            "trade_date": None,
            "raw_signal_count": 0,
            "merged_count": 0,
            "push_batches": 0,
            "reason": "scan_failed",
            "message": repr(exc),
            "data_mode": DATA_MODE,
        }
        _save_job_state(
            settings.app_db_path,
            run_date=effective_run_date,
            job_name=JOB_STRATEGY_SCAN,
            status="failed",
            message=repr(exc),
            payload=result,
        )
        return result


def run_push_job(run_date: str | None = None) -> dict[str, Any]:
    settings = load_settings()
    init_db(settings.app_db_path)
    effective_run_date = _resolve_run_date(run_date)
    scan_state = _load_job_state(
        settings.app_db_path,
        run_date=effective_run_date,
        job_name=JOB_STRATEGY_SCAN,
    )
    diagnosis = load_runtime_diagnosis(
        app_db_path=settings.app_db_path,
        market_db_path=settings.market_db_path,
        run_date=effective_run_date,
    )
    if diagnosis["diagnosis_code"] == "market_data_stale":
        trade_date = str(
            diagnosis.get("market_latest_trade_date")
            or (scan_state or {}).get("trade_date")
            or ""
        )
        snapshot = _build_push_snapshot(
            settings,
            trade_date=trade_date or None,
            rows=[],
            status="blocked",
            block_reason=str(diagnosis.get("diagnosis_label") or "market_data_stale"),
        )
        push_plan = build_push_plan(snapshot=snapshot, ops_url=_ops_url(settings))
        messages = [push_plan["overview"]]
        if trade_date:
            _purge_same_day_push_records(settings.app_db_path, trade_date)
        delivery_results = FeishuClient(
            getattr(settings, "feishu_webhook", "")
        ).send_batches(messages)
        _persist_push_records(
            settings.app_db_path,
            trade_date=trade_date,
            snapshot=snapshot,
            push_plan=push_plan,
            delivery_results=delivery_results,
        )
        push_summary = _summarize_push_delivery(
            push_plan=push_plan,
            delivery_results=delivery_results,
        )
        result = {
            "status": "blocked",
            "run_date": effective_run_date,
            "update_ok": bool((scan_state or {}).get("payload", {}).get("update_ok", True)),
            "update_message": str((scan_state or {}).get("payload", {}).get("update_message", "")),
            "trade_date": trade_date or None,
            "raw_signal_count": int((scan_state or {}).get("payload", {}).get("raw_signal_count", 0)),
            "merged_count": 0,
            "push_batches": 0,
            "expected_push_batches": 0,
            "reason": "market_data_stale",
            "diagnosis": diagnosis,
            "push": push_summary,
            "data_mode": DATA_MODE,
        }
        _save_job_state(
            settings.app_db_path,
            run_date=effective_run_date,
            job_name=JOB_PUSH,
            status="blocked",
            trade_date=trade_date,
            message="market_data_stale",
            payload=result,
        )
        return result

    if scan_state is None or scan_state["status"] != "prepared" or not scan_state["trade_date"]:
        result = {
            "status": "skipped",
            "run_date": effective_run_date,
            "trade_date": None,
            "raw_signal_count": 0,
            "merged_count": 0,
            "push_batches": 0,
            "reason": "no_prepared_recommendations",
            "data_mode": DATA_MODE,
        }
        _save_job_state(
            settings.app_db_path,
            run_date=effective_run_date,
            job_name=JOB_PUSH,
            status="skipped",
            message=result["reason"],
            payload=result,
        )
        return result

    trade_date = str(scan_state["trade_date"])
    merged_rows = _load_prepared_recommendations(settings.app_db_path, trade_date)
    snapshot_status = "empty" if not merged_rows else "ready"
    snapshot = _build_push_snapshot(
        settings,
        trade_date=trade_date,
        rows=merged_rows,
        status=snapshot_status,
    )
    push_plan = build_push_plan(snapshot=snapshot, ops_url=_ops_url(settings))
    messages = [push_plan["overview"], *list(push_plan.get("details") or [])]
    _purge_same_day_push_records(settings.app_db_path, trade_date)
    delivery_results = FeishuClient(
        getattr(settings, "feishu_webhook", "")
    ).send_batches(messages)
    _persist_push_records(
        settings.app_db_path,
        trade_date=trade_date,
        snapshot=snapshot,
        push_plan=push_plan,
        delivery_results=delivery_results,
    )
    push_summary = _summarize_push_delivery(
        push_plan=push_plan,
        delivery_results=delivery_results,
    )
    expected_push_batches = len(push_plan["details"])
    detail_sent_count = int(push_summary["detail_sent_count"])
    detail_failed_count = int(push_summary["detail_failed_count"])
    if snapshot_status == "empty":
        push_status = "empty"
        push_message = "overview only; no recommendations"
    elif detail_failed_count > 0:
        push_status = "partial"
        push_message = f"detail delivered {detail_sent_count}/{expected_push_batches} batches"
    else:
        push_status = "ready"
        push_message = f"detail delivered {detail_sent_count}/{expected_push_batches} batches"

    result = {
        "status": push_status,
        "run_date": effective_run_date,
        "update_ok": bool(scan_state["payload"].get("update_ok", True)),
        "update_message": str(scan_state["payload"].get("update_message", "")),
        "trade_date": trade_date,
        "raw_signal_count": int(scan_state["payload"].get("raw_signal_count", 0)),
        "merged_count": len(merged_rows),
        "push_batches": detail_sent_count,
        "expected_push_batches": expected_push_batches,
        "push": push_summary,
        "data_mode": DATA_MODE,
    }
    _save_job_state(
        settings.app_db_path,
        run_date=effective_run_date,
        job_name=JOB_PUSH,
        status=push_status,
        trade_date=trade_date,
        message=push_message,
        payload=result,
    )
    return result


def run_daily_job(run_date: str | None = None) -> dict[str, Any]:
    effective_run_date = _resolve_run_date(run_date)
    prepared = run_strategy_scan_job(run_date=effective_run_date)
    if prepared["status"] == "failed":
        return {
            key: value
            for key, value in prepared.items()
            if key not in {"run_date", "data_mode"}
        }

    pushed = run_push_job(run_date=effective_run_date)
    return {
        **pushed,
        "update_ok": prepared.get("update_ok", pushed.get("update_ok", False)),
        "update_message": prepared.get("update_message", pushed.get("update_message", "")),
        "trade_date": prepared.get("trade_date", pushed.get("trade_date")),
        "raw_signal_count": prepared.get("raw_signal_count", 0),
        "merged_count": prepared.get("merged_count", 0),
    }


if __name__ == "__main__":
    print(json.dumps(run_daily_job(), ensure_ascii=False, indent=2))
