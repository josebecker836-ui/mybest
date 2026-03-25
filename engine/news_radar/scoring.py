from __future__ import annotations

from datetime import datetime, timedelta

from engine.news_radar.types import AlertDecision


RED_KEYWORDS = {
    "停牌",
    "制裁",
    "召回",
    "监管处罚",
    "爆炸",
    "explosion",
    "halt",
    "sanction",
    "cyberattack",
    "网络攻击",
    "流动性危机",
}
IMPORTANT_KEYWORDS = {
    "regulator",
    "investigation",
    "recall",
    "warning",
    "penalty",
    "suspension",
    "监管",
    "处罚",
    "事故",
}
_LEVEL_ORDER = {"normal": 0, "important": 1, "red": 2}


def classify_importance(title: str, summary: str = "") -> str:
    text = f"{title} {summary}".lower()
    if any(keyword.lower() in text for keyword in RED_KEYWORDS):
        return "red"
    if any(keyword.lower() in text for keyword in IMPORTANT_KEYWORDS):
        return "important"
    return "normal"


def decide_alert(
    previous_level: str | None,
    current_level: str,
    cooldown_minutes: int,
    last_pushed_at: datetime | None,
    now: datetime,
) -> AlertDecision:
    if current_level not in {"important", "red"}:
        return AlertDecision(should_push=False, reason="below_threshold")
    if last_pushed_at is None:
        return AlertDecision(should_push=True, reason="first_push")
    if _LEVEL_ORDER.get(current_level, 0) > _LEVEL_ORDER.get(previous_level or "normal", 0):
        return AlertDecision(should_push=True, reason="severity_upgrade")
    if now - last_pushed_at >= timedelta(minutes=cooldown_minutes):
        return AlertDecision(should_push=True, reason="cooldown_elapsed")
    return AlertDecision(should_push=False, reason="cooldown_active")
