from __future__ import annotations

import json

from engine.news_radar.adapters.base import BaseNewsAdapter, parse_datetime
from engine.news_radar.types import NewsCandidate


def _extract_path(payload: dict, path: str) -> object:
    current: object = payload
    for part in path.split("."):
        if not part:
            continue
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


class JSONFeedNewsAdapter(BaseNewsAdapter):
    def parse(self, payload: str) -> list[NewsCandidate]:
        document = json.loads(payload)
        items_path = self.source.config.get("items_path", "items")
        rows = _extract_path(document, items_path)
        if not isinstance(rows, list):
            return []

        title_field = self.source.config.get("title_field", "title")
        url_field = self.source.config.get("url_field", "url")
        summary_field = self.source.config.get("summary_field", "summary")
        content_field = self.source.config.get("content_field", summary_field)
        published_at_field = self.source.config.get("published_at_field", "published_at")

        candidates: list[NewsCandidate] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            title = str(row.get(title_field, "")).strip()
            url = str(row.get(url_field, "")).strip()
            if not title or not url:
                continue
            summary = str(row.get(summary_field, "")).strip()
            content = str(row.get(content_field, summary)).strip()
            candidates.append(
                self.build_candidate(
                    title=title,
                    url=url,
                    summary=summary,
                    content=content,
                    published_at=parse_datetime(str(row.get(published_at_field, "")).strip()),
                    raw_payload=row,
                )
            )
        return candidates
