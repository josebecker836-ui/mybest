from __future__ import annotations

from math import ceil
from typing import Any


DETAIL_BATCH_SIZE = 5
ACTION_ORDER = ["买入", "加仓", "持有", "减仓", "卖出", "观察"]
QUALITY_ORDER = ["pass", "watch", "blocked"]
QUALITY_LABELS = {"pass": "放行", "watch": "观察", "blocked": "拦截"}
ACTION_CLASS_BY_LABEL = {
    "买入": "action-buy",
    "加仓": "action-add",
    "持有": "action-hold",
    "减仓": "action-reduce",
    "卖出": "action-sell",
    "观察": "action-watch",
}


def build_recommendation_snapshot(
    *,
    trade_date: str | None,
    rows: list[dict[str, Any]],
    strategy_catalog: list[dict[str, Any]],
    app_base_url: str = "",
    status: str,
    block_reason: str = "",
    signal_rows: list[Any] | None = None,
) -> dict[str, Any]:
    ranked_rows = sorted(rows, key=lambda row: int(row.get("priority_rank") or 9999))
    strategy_name_map = {
        str(item.get("strategy_id") or ""): str(
            item.get("strategy_name") or item.get("strategy_id") or "-"
        )
        for item in strategy_catalog
    }
    strategy_ids_by_code = _build_strategy_ids_by_code(
        trade_date=trade_date,
        signal_rows=signal_rows or [],
    )
    items = [
        _snapshot_item(
            row=row,
            strategy_name_map=strategy_name_map,
            strategy_ids_by_code=strategy_ids_by_code,
            app_base_url=app_base_url,
        )
        for row in ranked_rows
    ]
    return {
        "trade_date": trade_date or "",
        "status": {"code": status, "block_reason": block_reason},
        "summary": _snapshot_summary(items=items),
        "items": items,
    }


def _snapshot_summary(*, items: list[dict[str, Any]]) -> dict[str, Any]:
    action_counts = {action: 0 for action in ACTION_ORDER}
    quality_counts = {status: 0 for status in QUALITY_ORDER}
    for item in items:
        action_label = str(item.get("action_label") or "观察")
        if action_label not in action_counts:
            action_label = "观察"
        action_counts[action_label] += 1
        quality_status = str(item.get("quality_status") or "watch")
        if quality_status not in quality_counts:
            quality_status = "watch"
        quality_counts[quality_status] += 1
    return {
        "recommendation_count": len(items),
        "detail_batch_count": ceil(len(items) / DETAIL_BATCH_SIZE) if items else 0,
        "action_counts": action_counts,
        "quality_counts": quality_counts,
    }


def _snapshot_item(
    *,
    row: dict[str, Any],
    strategy_name_map: dict[str, str],
    strategy_ids_by_code: dict[str, list[str]],
    app_base_url: str,
) -> dict[str, Any]:
    stock_code = str(row.get("stock_code") or "")
    final_action = str(row.get("final_action") or "观察")
    primary_reason = str(row.get("merge_reason") or "")
    quality_status = str(row.get("quality_status") or "watch")
    if quality_status not in QUALITY_LABELS:
        quality_status = "watch"
    strategy_ids = _resolve_strategy_ids(
        row=row,
        stock_code=stock_code,
        strategy_ids_by_code=strategy_ids_by_code,
    )
    strategy_names = [
        strategy_name_map.get(strategy_id, strategy_id)
        for strategy_id in strategy_ids
        if strategy_id
    ]
    detail_path = str(row.get("detail_path") or "")
    if not detail_path:
        detail_path = f"/stocks/{stock_code}" if stock_code else "/stocks"
    return {
        "priority_rank": int(row.get("priority_rank") or 0),
        "stock_code": stock_code,
        "stock_name": str(row.get("stock_name") or ""),
        "final_action": final_action,
        "action_label": final_action,
        "action_class": ACTION_CLASS_BY_LABEL.get(final_action, "action-watch"),
        "triggered_strategy_count": int(row.get("triggered_strategy_count") or 0),
        "total_score": float(row.get("total_score") or 0.0),
        "risk_level": str(row.get("risk_level") or "-"),
        "primary_reason": primary_reason,
        "summary_reason": _summarize_reason(row),
        "quality_status": quality_status,
        "quality_status_label": QUALITY_LABELS[quality_status],
        "execution_score": float(row.get("execution_score") or 0.0),
        "quality_summary": str(row.get("quality_summary") or ""),
        "quality_reasons": list(row.get("quality_reasons") or []),
        "risk_flags": [str(flag) for flag in row.get("risk_flags") or [] if flag],
        "is_blocked": bool(
            row.get("is_blocked") or row.get("blocked_from_main_list")
        ),
        "strategy_ids": strategy_ids,
        "strategy_names": strategy_names,
        "strategy_tags": list(strategy_names),
        "detail_path": detail_path,
        "detail_url": _absolute_url(app_base_url, detail_path),
    }


def _resolve_strategy_ids(
    *,
    row: dict[str, Any],
    stock_code: str,
    strategy_ids_by_code: dict[str, list[str]],
) -> list[str]:
    strategy_ids = row.get("triggered_strategy_ids") or []
    if strategy_ids:
        return [str(strategy_id) for strategy_id in strategy_ids if strategy_id]
    return list(strategy_ids_by_code.get(stock_code, []))


def _build_strategy_ids_by_code(
    *,
    trade_date: str | None,
    signal_rows: list[Any],
) -> dict[str, list[str]]:
    ids_by_code: dict[str, list[str]] = {}
    for row in signal_rows:
        row_trade_date = str(_row_value(row, "trade_date") or "")
        if trade_date and row_trade_date and row_trade_date != str(trade_date):
            continue
        stock_code = str(_row_value(row, "stock_code") or "")
        strategy_id = str(_row_value(row, "strategy_id") or "")
        if not stock_code or not strategy_id:
            continue
        ids = ids_by_code.setdefault(stock_code, [])
        if strategy_id not in ids:
            ids.append(strategy_id)
    return ids_by_code


def _row_value(row: Any, key: str) -> Any:
    if hasattr(row, "keys") and key in row.keys():
        return row[key]
    if isinstance(row, dict):
        return row.get(key)
    return getattr(row, key, None)


def _summarize_reason(row: dict[str, Any]) -> str:
    quality_summary = str(row.get("quality_summary") or "").strip()
    if quality_summary:
        return quality_summary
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


def _absolute_url(app_base_url: str, path: str) -> str:
    normalized_base_url = str(app_base_url or "").rstrip("/")
    if not normalized_base_url:
        return path
    return f"{normalized_base_url}{path}"
