from __future__ import annotations

from math import ceil


def chunked(items: list[dict], size: int = 5) -> list[list[dict]]:
    return [items[index:index + size] for index in range(0, len(items), size)]


def render_text_batches(recommendations: list[dict]) -> list[str]:
    batches = []
    for batch_no, batch in enumerate(chunked(recommendations, 5), start=1):
        lines = [f"每日推荐 第{batch_no}批"]
        for item in batch:
            lines.append(
                f"{item['priority_rank']}. {item['stock_code']} {item['stock_name']} | "
                f"{item['final_action']} | 命中{item['triggered_strategy_count']}策略 | 分数 {item['total_score']:.2f}"
            )
            lines.append("原因: " + item["merge_reason"])
            lines.append("风险等级: " + item.get("risk_level", "unknown"))
            strategy_names = item.get("strategy_names", [])
            if strategy_names:
                lines.append("触发策略: " + " / ".join(strategy_names))
            if item.get("detail_path"):
                lines.append("详情: " + item["detail_path"])
        batches.append("\n".join(lines))
    return batches
