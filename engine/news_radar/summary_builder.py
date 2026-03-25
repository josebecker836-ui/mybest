from __future__ import annotations

from engine.news_radar.types import NewsSummaryEvent, NewsSummarySnapshot, NewsSummaryStock


LEVEL_LABELS = {
    "important": "重要",
    "red": "标红",
}

SUMMARY_TITLES = {
    "pre_open": "新闻雷达盘前命中",
    "post_close": "新闻雷达盘后复盘",
}

HIGHLIGHT_REASON_LABELS = {
    "severity_upgrade": "风险等级升级，已立即推送",
    "matched_red_rules": "命中标红规则，建议优先关注",
    "matched_important_rules": "命中重要规则，已进入重点池",
    "captured_signal": "已捕获异动信号",
    "official_confirmation": "权威来源确认，已升级标红",
    "strong_corroboration": "多源交叉验证，已升级标红",
}


def _level_label(level: str) -> str:
    return LEVEL_LABELS.get(level, level or "未知")


def _event_tag(event: NewsSummaryEvent) -> str:
    if event.final_level == "red" and (
        event.previous_level not in {None, "red"} or event.first_level != "red"
    ):
        return "升级至标红"
    if event.previous_level in {None, "normal"}:
        return f"新命中{_level_label(event.final_level)}"
    return f"{_level_label(event.final_level)}持续跟踪"


def _reason_label(reason: str) -> str:
    return HIGHLIGHT_REASON_LABELS.get(reason, reason or "已进入重点观察")


def _time_window(event: NewsSummaryEvent) -> str:
    start_label = event.first_hit_at.strftime("%H:%M")
    end_label = event.latest_hit_at.strftime("%H:%M")
    if start_label == end_label:
        return start_label
    return f"{start_label} -> {end_label}"


def _core_stock_lines(stocks: tuple[NewsSummaryStock, ...]) -> list[str]:
    if not stocks:
        return ["未识别到当日核心个股"]
    return [f"{item.stock_name} {item.final_action} #{item.priority_rank}" for item in stocks]


def _stock_spotlight_lines(stocks: tuple[NewsSummaryStock, ...]) -> list[dict[str, str]]:
    lines: list[dict[str, str]] = []
    for item in stocks:
        lines.append(
            {
                "stock_code": item.stock_code,
                "stock_name": item.stock_name,
                "line": f"{item.stock_name} · {item.event_count}个事件 · 最高{_level_label(item.highest_level)}",
            }
        )
    return lines


def _conclusion(snapshot: NewsSummarySnapshot) -> str:
    prefix = f"当天命中 {snapshot.event_count} 个重点事件，其中标红 {snapshot.red_count} 个、重要 {snapshot.important_count} 个"
    if not snapshot.stock_spotlight:
        return prefix
    top_names = "、".join(item.stock_name for item in snapshot.stock_spotlight[:2])
    return f"{prefix}；核心个股先看 {top_names}"


def build_news_summary_payload(snapshot: NewsSummarySnapshot) -> dict[str, object]:
    events = []
    for event in snapshot.events:
        events.append(
            {
                "cluster_id": event.cluster_id,
                "title": event.title,
                "level_label": _level_label(event.final_level),
                "tag": _event_tag(event),
                "time_window": _time_window(event),
                "reason_label": _reason_label(event.latest_push_reason or event.highlight_reason),
                "source_summary": f"{event.source_count}个来源 / {event.item_count}条报道",
                "source_names": "、".join(event.source_names[:3]),
                "core_stock_lines": _core_stock_lines(event.core_stocks),
                "latest_url": event.latest_url,
            }
        )
    return {
        "summary_type": snapshot.summary_type,
        "summary_date": snapshot.summary_date,
        "title": SUMMARY_TITLES[snapshot.summary_type],
        "conclusion": _conclusion(snapshot),
        "events": events,
        "stock_spotlight": _stock_spotlight_lines(snapshot.stock_spotlight),
    }
