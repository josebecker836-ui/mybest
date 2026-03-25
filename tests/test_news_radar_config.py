from __future__ import annotations

import json
from pathlib import Path

import pytest


def test_load_settings_exposes_news_radar_defaults(monkeypatch):
    from config.settings import load_settings

    monkeypatch.delenv("NEWS_RADAR_ENABLED", raising=False)
    monkeypatch.delenv("NEWS_RADAR_POLL_INTERVAL_MINUTES", raising=False)
    monkeypatch.delenv("NEWS_RADAR_SOURCE_CATALOG_PATH", raising=False)

    settings = load_settings()

    assert settings.news_radar_enabled is True
    assert settings.news_radar_poll_interval_minutes == 3
    assert settings.news_radar_source_catalog_path.endswith("news_source_catalog.json")


def test_load_settings_exposes_tushare_defaults(monkeypatch):
    from config.settings import load_settings

    monkeypatch.delenv("TUSHARE_TOKEN", raising=False)
    monkeypatch.delenv("TUSHARE_NEWS_ENABLED", raising=False)
    monkeypatch.delenv("TUSHARE_NEWS_CHANNELS", raising=False)

    settings = load_settings()

    assert settings.tushare_token == ""
    assert settings.tushare_news_enabled is True
    assert settings.tushare_news_channels == (
        "cls",
        "yicai",
        "wallstreetcn",
        "eastmoney",
        "10jqka",
        "sina",
    )


def test_load_settings_parses_tushare_channels_csv(monkeypatch):
    from config.settings import load_settings

    monkeypatch.setenv("TUSHARE_TOKEN", "demo-token")
    monkeypatch.setenv("TUSHARE_NEWS_ENABLED", "false")
    monkeypatch.setenv("TUSHARE_NEWS_CHANNELS", "cls, yicai, , eastmoney ,, sina ")

    settings = load_settings()

    assert settings.tushare_token == "demo-token"
    assert settings.tushare_news_enabled is False
    assert settings.tushare_news_channels == ("cls", "yicai", "eastmoney", "sina")


def test_load_settings_reads_news_summary_schedule_and_webhook(monkeypatch):
    from config.settings import load_settings

    monkeypatch.setenv("FEISHU_WEBHOOK", "https://fallback")
    monkeypatch.setenv("NEWS_SUMMARY_PRE_OPEN_TIME", "08:30")
    monkeypatch.setenv("NEWS_SUMMARY_POST_CLOSE_TIME", "15:30")
    monkeypatch.setenv("NEWS_SUMMARY_FEISHU_WEBHOOK", "")

    settings = load_settings()

    assert settings.news_summary_pre_open_time == "08:30"
    assert settings.news_summary_post_close_time == "15:30"
    assert settings.news_summary_feishu_webhook == "https://fallback"


def test_catalog_loads_mixed_source_types(tmp_path: Path):
    from engine.news_radar.catalog import load_source_catalog

    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(
        json.dumps(
            [
                {
                    "source_key": "rss-1",
                    "source_name": "RSS One",
                    "source_type": "rss",
                    "enabled": True,
                    "url": "https://example.com/rss.xml",
                },
                {
                    "source_key": "json-1",
                    "source_name": "JSON One",
                    "source_type": "json",
                    "enabled": True,
                    "url": "https://example.com/api/news",
                },
                {
                    "source_key": "html-1",
                    "source_name": "HTML One",
                    "source_type": "html",
                    "enabled": True,
                    "url": "https://example.com/news",
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    sources = load_source_catalog(catalog_path)

    assert {item.source_type for item in sources} == {"rss", "json", "html"}
    assert sources[0].source_key == "rss-1"


def test_catalog_loads_source_tier_region_and_access_mode(tmp_path: Path):
    from engine.news_radar.catalog import load_source_catalog

    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(
        json.dumps(
            [
                {
                    "source_key": "tushare-news",
                    "source_name": "Tushare News",
                    "source_type": "json",
                    "enabled": True,
                    "url": "https://api.tushare.pro",
                    "source_tier": "aggregated",
                    "region": "domestic",
                    "access_mode": "authenticated",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    sources = load_source_catalog(catalog_path)

    assert len(sources) == 1
    assert sources[0].source_tier == "aggregated"
    assert sources[0].region == "domestic"
    assert sources[0].access_mode == "authenticated"


def test_catalog_defaults_existing_public_sources_to_media_global_public(tmp_path: Path):
    from engine.news_radar.catalog import load_source_catalog

    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(
        json.dumps(
            [
                {
                    "source_key": "rss-legacy",
                    "source_name": "Legacy RSS",
                    "source_type": "rss",
                    "enabled": True,
                    "url": "https://example.com/rss.xml",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    sources = load_source_catalog(catalog_path)

    assert len(sources) == 1
    assert sources[0].source_tier == "media"
    assert sources[0].region == "global"
    assert sources[0].access_mode == "public"


def test_production_catalog_includes_domestic_official_and_authenticated_sources():
    from engine.news_radar.catalog import load_source_catalog

    sources = load_source_catalog(
        Path("D:/APP/G/a_share_daily_recommendation_web/.worktrees/codex/domestic-news-radar-expansion/config/news_source_catalog.json")
    )

    assert "csrc-news" in {item.source_key for item in sources}
    assert "tushare-news" in {item.source_key for item in sources}
    assert any(item.region == "domestic" and item.source_tier == "official" for item in sources)
    assert any(item.access_mode == "authenticated" for item in sources)
    assert all(
        item.source_tier in {"official", "aggregated", "media"}
        and item.region in {"domestic", "global"}
        and item.access_mode in {"public", "authenticated"}
        for item in sources
    )


@pytest.mark.parametrize(
    ("overrides", "expected_error"),
    [
        ({"source_tier": "unknown"}, "unsupported source tier"),
        ({"region": "cn"}, "unsupported region"),
        ({"access_mode": "private"}, "unsupported access mode"),
    ],
)
def test_news_source_rejects_invalid_metadata_values(overrides: dict[str, str], expected_error: str):
    from engine.news_radar.types import NewsSource

    with pytest.raises(ValueError, match=expected_error):
        NewsSource(
            source_key="invalid-source",
            source_name="Invalid Source",
            source_type="rss",
            enabled=True,
            url="https://example.com/rss.xml",
            **overrides,
        )
