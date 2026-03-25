from __future__ import annotations


def render_news_alert(cluster_payload: dict) -> str:
    level_label = {
        "red": "标红",
        "important": "重要",
        "normal": "普通",
    }.get(cluster_payload.get("level", "normal"), "普通")
    lines = [
        f"新闻雷达 {level_label}",
        f"标题: {cluster_payload.get('title', '')}",
        f"原因: {cluster_payload.get('highlight_reason', '')}",
        f"来源: {cluster_payload.get('source_count', 0)}个来源",
    ]
    latest_url = cluster_payload.get("latest_url", "")
    if latest_url:
        lines.append(f"链接: {latest_url}")
    return "\n".join(lines)
