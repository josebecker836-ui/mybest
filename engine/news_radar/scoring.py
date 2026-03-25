from __future__ import annotations

from datetime import datetime, timedelta

from engine.news_radar.types import AlertDecision, NewsSource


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
_DOMESTIC_RED_CORROBORATION_THRESHOLD = 3
_SOFT_CORROBORATION_INTERFACES = {"major_news", "cctv_news"}


def _matches_keywords(text: str, keywords: set[str]) -> bool:
    return any(keyword.lower() in text for keyword in keywords)


def _is_soft_corroborator(source: NewsSource) -> bool:
    provider = str(source.config.get("provider", "")).strip().lower()
    interface = str(source.config.get("interface", "")).strip().lower()
    return provider == "tushare" and interface in _SOFT_CORROBORATION_INTERFACES


def classify_importance(
    *,
    source: NewsSource,
    title: str,
    summary: str = "",
    corroborated_source_tiers: tuple[str, ...] = (),
    corroborated_source_count: int = 1,
) -> str:
    text = f"{title} {summary}".lower()
    if _matches_keywords(text, RED_KEYWORDS):
        if source.region != "domestic":
            return "red"
        if source.source_tier == "official":
            return "red"
        if _is_soft_corroborator(source):
            return "important"
        effective_source_count = max(corroborated_source_count, len(corroborated_source_tiers))
        if effective_source_count >= _DOMESTIC_RED_CORROBORATION_THRESHOLD:
            return "red"
        return "important"
    if _matches_keywords(text, IMPORTANT_KEYWORDS):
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
