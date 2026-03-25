from __future__ import annotations

from datetime import datetime, timezone

from engine.news_radar.types import NewsCandidate


def build_candidate(title: str, summary: str = "") -> NewsCandidate:
    return NewsCandidate(
        source_key="rss-1",
        source_name="RSS One",
        source_type="rss",
        title=title,
        summary=summary,
        content=summary,
        url="https://example.com/news/1",
        published_at=datetime(2026, 3, 25, 10, 0, tzinfo=timezone.utc),
        fetched_at=datetime(2026, 3, 25, 10, 1, tzinfo=timezone.utc),
        raw_payload={"title": title},
    )


def test_duplicate_titles_share_similarity_key():
    from engine.news_radar.text import similarity_key

    left = build_candidate(title="【快讯】监管发布新规")
    right = build_candidate(title="监管发布新规 - 快讯")

    assert similarity_key(left.title) == similarity_key(right.title)


def test_related_titles_match_same_cluster():
    from engine.news_radar.clustering import titles_match

    left = build_candidate(title="Factory explosion update")
    right = build_candidate(title="Factory explosion update: authorities respond")

    assert titles_match(left.title, right.title) is True


def test_red_keywords_force_red_classification():
    from engine.news_radar.scoring import classify_importance

    level = classify_importance("监管处罚导致停牌", "市场关注升温")

    assert level == "red"


def test_severity_upgrade_allows_one_red_push():
    from engine.news_radar.scoring import decide_alert

    decision = decide_alert(
        previous_level="important",
        current_level="red",
        cooldown_minutes=30,
        last_pushed_at=datetime(2026, 3, 25, 10, 0, tzinfo=timezone.utc),
        now=datetime(2026, 3, 25, 10, 5, tzinfo=timezone.utc),
    )

    assert decision.should_push is True
    assert decision.reason == "severity_upgrade"
