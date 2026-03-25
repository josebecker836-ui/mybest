from __future__ import annotations

import json
from pathlib import Path


def test_load_settings_exposes_news_radar_defaults(monkeypatch):
    from config.settings import load_settings

    monkeypatch.delenv("NEWS_RADAR_ENABLED", raising=False)
    monkeypatch.delenv("NEWS_RADAR_POLL_INTERVAL_MINUTES", raising=False)
    monkeypatch.delenv("NEWS_RADAR_SOURCE_CATALOG_PATH", raising=False)

    settings = load_settings()

    assert settings.news_radar_enabled is True
    assert settings.news_radar_poll_interval_minutes == 3
    assert settings.news_radar_source_catalog_path.endswith("news_source_catalog.json")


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
