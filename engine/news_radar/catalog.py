from __future__ import annotations

import json
from pathlib import Path

from engine.news_radar.types import NewsSource


def load_source_catalog(path: str | Path) -> list[NewsSource]:
    catalog_path = Path(path)
    payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("source catalog must be a list")

    seen_keys: set[str] = set()
    sources: list[NewsSource] = []
    for item in payload:
        source = NewsSource(
            source_key=item["source_key"],
            source_name=item.get("source_name", item["source_key"]),
            source_type=item["source_type"],
            enabled=bool(item.get("enabled", True)),
            url=item["url"],
            config=dict(item.get("config", {})),
            category=item.get("category", ""),
            description=item.get("description", ""),
            source_tier=item.get("source_tier", "media"),
            region=item.get("region", "global"),
            access_mode=item.get("access_mode", "public"),
        )
        if source.source_key in seen_keys:
            raise ValueError(f"duplicate source key: {source.source_key}")
        seen_keys.add(source.source_key)
        sources.append(source)
    return sources
