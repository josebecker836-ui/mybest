from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin

from engine.news_radar.types import NewsCandidate, NewsSource


class BaseNewsAdapter(ABC):
    def __init__(self, source: NewsSource):
        self.source = source

    @abstractmethod
    def parse(self, payload: str) -> list[NewsCandidate]:
        raise NotImplementedError

    def build_candidate(
        self,
        *,
        title: str,
        url: str,
        summary: str = "",
        content: str = "",
        published_at: datetime | None = None,
        raw_payload: dict | None = None,
    ) -> NewsCandidate:
        absolute_url = urljoin(self.source.url, url)
        return NewsCandidate(
            source_key=self.source.source_key,
            source_name=self.source.source_name,
            source_type=self.source.source_type,
            title=title.strip(),
            summary=summary.strip(),
            content=content.strip() or summary.strip(),
            url=absolute_url,
            published_at=published_at,
            fetched_at=datetime.now(timezone.utc),
            raw_payload=raw_payload or {},
        )


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    candidate = value.strip()
    if not candidate:
        return None
    if candidate.isdigit() and len(candidate) == 14:
        parsed = datetime.strptime(candidate, "%Y%m%d%H%M%S")
        return parsed.replace(tzinfo=timezone.utc)
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        try:
            parsed = parsedate_to_datetime(candidate)
        except (TypeError, ValueError, IndexError):
            return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)
