from __future__ import annotations

from datetime import datetime, timezone

from engine.news_radar.types import NewsCandidate, NewsSource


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


def build_source(
    *,
    source_key: str = "rss-1",
    source_name: str = "RSS One",
    source_type: str = "rss",
    url: str = "https://example.com/rss.xml",
    source_tier: str = "media",
    region: str = "global",
    access_mode: str = "public",
    config: dict | None = None,
) -> NewsSource:
    return NewsSource(
        source_key=source_key,
        source_name=source_name,
        source_type=source_type,
        enabled=True,
        url=url,
        source_tier=source_tier,
        region=region,
        access_mode=access_mode,
        config=config or {},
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

    source = build_source(
        source_key="global-rss",
        source_name="Global RSS",
        source_tier="media",
        region="global",
        access_mode="public",
    )

    level = classify_importance(source=source, title="Factory explosion update", summary="Authorities respond")

    assert level == "red"


def test_tushare_only_regulatory_headline_caps_at_important():
    from engine.news_radar.scoring import classify_importance

    source = build_source(
        source_key="tushare-news",
        source_name="Tushare News",
        source_type="json",
        url="https://api.tushare.pro",
        source_tier="aggregated",
        region="domestic",
        access_mode="authenticated",
        config={"provider": "tushare", "interface": "news"},
    )

    level = classify_importance(source=source, title="监管处罚导致停牌", summary="快讯")

    assert level == "important"


def test_official_domestic_regulatory_headline_can_be_red():
    from engine.news_radar.scoring import classify_importance

    source = build_source(
        source_key="csrc-news",
        source_name="CSRC",
        source_type="html",
        url="https://www.csrc.gov.cn",
        source_tier="official",
        region="domestic",
        access_mode="public",
    )

    level = classify_importance(source=source, title="监管处罚导致停牌", summary="正式公告")

    assert level == "red"


def test_major_news_and_cctv_news_only_raise_corroboration_not_red():
    from engine.news_radar.scoring import classify_importance

    major_news_source = build_source(
        source_key="tushare-major-news",
        source_name="Tushare Major News",
        source_type="json",
        url="https://api.tushare.pro",
        source_tier="aggregated",
        region="domestic",
        access_mode="authenticated",
        config={"provider": "tushare", "interface": "major_news"},
    )
    cctv_source = build_source(
        source_key="tushare-cctv-news",
        source_name="Tushare CCTV News",
        source_type="json",
        url="https://api.tushare.pro",
        source_tier="aggregated",
        region="domestic",
        access_mode="authenticated",
        config={"provider": "tushare", "interface": "cctv_news"},
    )

    assert classify_importance(source=major_news_source, title="监管处罚导致停牌", summary="长文") == "important"
    assert classify_importance(source=cctv_source, title="宏观政策观察", summary="晚间综述") != "red"


def test_domestic_media_red_signal_upgrades_after_strong_corroboration():
    from engine.news_radar.scoring import classify_importance

    source = build_source(
        source_key="cnstock",
        source_name="中国证券网",
        source_type="html",
        url="https://www.cnstock.com",
        source_tier="media",
        region="domestic",
        access_mode="public",
    )

    level = classify_importance(
        source=source,
        title="监管处罚导致停牌",
        summary="多方媒体持续跟进",
        corroborated_source_tiers=("media", "aggregated", "media"),
        corroborated_source_count=3,
    )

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
