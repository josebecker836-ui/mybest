from __future__ import annotations

from math import ceil
from typing import Any


DETAIL_BATCH_SIZE = 5
ACTION_ORDER = ["买入", "加仓", "持有", "观察", "减仓", "卖出"]
QUALITY_ORDER = ["pass", "watch", "blocked"]
QUALITY_LABELS = {"pass": "放行", "watch": "观察", "blocked": "拦截"}
RISK_HINTS = {
    "low": "当前风险相对可控，但仍建议按计划观察执行。",
    "medium": "风险可控，但开盘后仍需结合量价确认。",
    "high": "风险偏高，建议先确认再执行，不宜机械追单。",
}


def chunked(items: list[dict[str, Any]], size: int = DETAIL_BATCH_SIZE) -> list[list[dict[str, Any]]]:
    return [items[index:index + size] for index in range(0, len(items), size)]


def build_push_plan(*, snapshot: dict[str, Any], ops_url: str) -> dict[str, Any]:
    return {
        "overview": {
            "message_kind": "overview",
            "batch_no": 0,
            "content": _render_overview(snapshot=snapshot, ops_url=ops_url),
        },
        "details": _render_detail_batches(snapshot=snapshot),
    }


def render_text_batches(recommendations: list[dict[str, Any]]) -> list[str]:
    snapshot = {
        "status": {"code": "ready", "block_reason": ""},
        "summary": {
            "recommendation_count": len(recommendations),
            "detail_batch_count": ceil(len(recommendations) / DETAIL_BATCH_SIZE) if recommendations else 0,
            "action_counts": _action_counts_from_rows(recommendations),
            "quality_counts": _quality_counts_from_rows(recommendations),
        },
        "items": [
            {
                "priority_rank": int(item.get("priority_rank") or 0),
                "stock_code": str(item.get("stock_code") or ""),
                "stock_name": str(item.get("stock_name") or ""),
                "action_label": str(item.get("action_label") or item.get("final_action") or "观察"),
                "triggered_strategy_count": int(item.get("triggered_strategy_count") or 0),
                "total_score": float(item.get("total_score") or 0.0),
                "primary_reason": str(item.get("primary_reason") or item.get("merge_reason") or ""),
                "risk_level": str(item.get("risk_level") or ""),
                "quality_status": _quality_status(item),
                "quality_status_label": _quality_status_label(item),
                "execution_score": float(item.get("execution_score") or 0.0),
                "quality_summary": str(item.get("quality_summary") or ""),
                "risk_flags": [str(flag) for flag in item.get("risk_flags") or [] if flag],
                "strategy_names": list(item.get("strategy_names") or []),
                "detail_url": str(item.get("detail_url") or item.get("detail_path") or ""),
            }
            for item in recommendations
        ],
    }
    return [batch["content"] for batch in _render_detail_batches(snapshot=snapshot)]


def _render_overview(*, snapshot: dict[str, Any], ops_url: str) -> str:
    status = str(snapshot.get("status", {}).get("code") or "ready")
    block_reason = str(snapshot.get("status", {}).get("block_reason") or "")
    summary = snapshot.get("summary", {})
    recommendation_count = int(summary.get("recommendation_count") or 0)
    detail_batch_count = int(summary.get("detail_batch_count") or 0)
    lines = [f"盘前总览｜{_display_trade_date(snapshot.get('trade_date'))}"]

    if status == "blocked":
        lines.append("执行状态：暂不执行")
        if block_reason:
            lines.append(f"阻断原因：{block_reason}")
        lines.append("处理建议：先检查数据更新任务和运行控制台，确认后再重新生成推荐。")
        lines.append(f"运行控制台：{ops_url}")
        return "\n".join(lines)

    if status == "empty":
        lines.append("执行状态：今日无新增可执行标的")
        lines.append("数据状态：数据和策略运行正常")
        lines.append("推荐结果：0 只")
        lines.append("说明：今日没有达到推送阈值的新增信号，建议以观察为主。")
        lines.append(f"执行台：{_dashboard_url(ops_url)}")
        return "\n".join(lines)

    lines.append("执行状态：今日可执行")
    lines.append(f"推荐结果：共 {recommendation_count} 只，分 {detail_batch_count} 条推送发送")
    lines.append(f"动作分布：{_render_action_counts(summary.get('action_counts') or {})}")
    lines.append(f"质量分层：{_render_quality_counts(summary.get('quality_counts') or {}, snapshot.get('items') or [])}")
    lines.append(f"优先级提示：{_priority_hint(snapshot.get('items') or [])}")
    lines.append(f"执行台：{_dashboard_url(ops_url)}")
    return "\n".join(lines)


def _render_detail_batches(*, snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    items = list(snapshot.get("items") or [])
    if str(snapshot.get("status", {}).get("code") or "ready") != "ready":
        return []

    rendered_batches: list[dict[str, Any]] = []
    for batch_no, batch in enumerate(chunked(items, DETAIL_BATCH_SIZE), start=1):
        lines = [f"每日推荐 第 {batch_no} 批"]
        for item in batch:
            lines.extend(_render_stock_card(item))
        rendered_batches.append(
            {
                "message_kind": "detail",
                "batch_no": batch_no,
                "content": "\n".join(lines),
            }
        )
    return rendered_batches


def _render_stock_card(item: dict[str, Any]) -> list[str]:
    action_label = str(item.get("action_label") or item.get("final_action") or "观察")
    quality_summary = str(item.get("quality_summary") or "").strip()
    lines = [
        f"[{action_label}] #{int(item.get('priority_rank') or 0)} {item.get('stock_code', '')} {item.get('stock_name', '')}",
        (
            f"信号强度：命中 {int(item.get('triggered_strategy_count') or 0)} 个策略 | "
            f"综合分 {float(item.get('total_score') or 0.0):.1f}"
        ),
        (
            f"执行判断：{_quality_status_label(item)} | "
            f"执行分 {float(item.get('execution_score') or 0.0):.1f}"
        ),
        f"主要理由：{str(item.get('primary_reason') or '-')}",
        f"风险提示：{_risk_hint(item)}",
    ]
    if quality_summary:
        lines.append(f"质量说明：{quality_summary}")
    strategy_names = [str(name) for name in item.get("strategy_names") or [] if name]
    if strategy_names:
        lines.append("触发策略：" + "、".join(strategy_names))
    detail_url = str(item.get("detail_url") or "")
    if detail_url:
        lines.append(f"详情分析：{detail_url}")
    return lines


def _action_counts_from_rows(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = {action: 0 for action in ACTION_ORDER}
    for row in rows:
        action = str(row.get("action_label") or row.get("final_action") or "观察")
        if action not in counts:
            action = "观察"
        counts[action] += 1
    return counts


def _quality_counts_from_rows(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts = {status: 0 for status in QUALITY_ORDER}
    for row in rows:
        status = _quality_status(row)
        counts[status] += 1
    return counts


def _render_action_counts(action_counts: dict[str, Any]) -> str:
    return " / ".join(f"{action} {int(action_counts.get(action) or 0)}" for action in ACTION_ORDER)


def _render_quality_counts(
    quality_counts: dict[str, Any],
    items: list[dict[str, Any]],
) -> str:
    counts = {status: int(quality_counts.get(status) or 0) for status in QUALITY_ORDER}
    if not any(counts.values()) and items:
        counts = _quality_counts_from_rows(items)
    return " / ".join(
        f"{QUALITY_LABELS[status]} {counts[status]}"
        for status in QUALITY_ORDER
    )


def _priority_hint(items: list[dict[str, Any]]) -> str:
    multi_strategy_count = sum(
        1 for item in items if int(item.get("triggered_strategy_count") or 0) >= 2
    )
    if multi_strategy_count <= 0:
        return "今日以单策略信号为主，建议优先查看前 5 名。"
    return f"其中 {multi_strategy_count} 只出现多策略共振，建议优先查看前 5 名。"


def _risk_hint(item: dict[str, Any]) -> str:
    risk_prompt = str(item.get("risk_prompt") or item.get("risk_reason") or "").strip()
    if risk_prompt:
        return risk_prompt
    risk_level = str(item.get("risk_level") or "").lower()
    if risk_level in RISK_HINTS:
        return RISK_HINTS[risk_level]
    return "请结合开盘后的量价表现再决定是否执行。"


def _quality_status(item: dict[str, Any]) -> str:
    status = str(item.get("quality_status") or "watch")
    if status not in QUALITY_LABELS:
        return "watch"
    return status


def _quality_status_label(item: dict[str, Any]) -> str:
    label = str(item.get("quality_status_label") or "").strip()
    if label:
        return label
    return QUALITY_LABELS[_quality_status(item)]


def _dashboard_url(ops_url: str) -> str:
    normalized = str(ops_url or "").rstrip("/")
    if normalized.endswith("/ops"):
        return normalized[:-4] + "/"
    if normalized:
        return normalized + "/"
    return "/"


def _display_trade_date(trade_date: Any) -> str:
    text = str(trade_date or "")
    if len(text) == 8 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    return text or "-"
