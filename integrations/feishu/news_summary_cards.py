from __future__ import annotations


def _header_template(title: str) -> str:
    if "盘前" in title:
        return "orange"
    return "red"


def _event_markdown(index: int, event: dict[str, object]) -> str:
    stock_lines = "\n".join(f"- {line}" for line in event.get("core_stock_lines", []))
    source_names = str(event.get("source_names", "")).strip()
    source_tail = f"\n来源：{source_names}" if source_names else ""
    link = str(event.get("latest_url", "")).strip()
    link_tail = f"\n[查看原文]({link})" if link else ""
    return (
        f"**{index}. {event['title']}**\n"
        f"{event['level_label']} / {event['tag']} / {event['time_window']}\n"
        f"{event['reason_label']}\n"
        f"{event['source_summary']}{source_tail}\n"
        f"核心个股：\n{stock_lines}{link_tail}"
    )


def build_news_summary_card(payload: dict[str, object]) -> dict[str, object]:
    summary_date = str(payload["summary_date"])
    title = str(payload["title"])
    formatted_date = f"{summary_date[:4]}-{summary_date[4:6]}-{summary_date[6:8]}"
    elements: list[dict[str, object]] = [
        {
            "tag": "markdown",
            "content": f"**结论摘要**\n{payload['conclusion']}",
        }
    ]
    for index, event in enumerate(payload.get("events", []), start=1):
        elements.append({"tag": "hr"})
        elements.append({"tag": "markdown", "content": _event_markdown(index, event)})
    stock_spotlight = payload.get("stock_spotlight", [])
    if stock_spotlight:
        stock_lines = "\n".join(f"- {item['line']}" for item in stock_spotlight)
        elements.append({"tag": "hr"})
        elements.append({"tag": "markdown", "content": f"**个股辅助观察**\n{stock_lines}"})
    return {
        "msg_type": "interactive",
        "card": {
            "config": {
                "wide_screen_mode": True,
                "enable_forward": True,
            },
            "header": {
                "template": _header_template(title),
                "title": {
                    "tag": "plain_text",
                    "content": f"{title} | {formatted_date}",
                },
            },
            "elements": elements,
        },
    }
