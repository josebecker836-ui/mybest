from __future__ import annotations

from bs4 import BeautifulSoup, Tag

from engine.news_radar.adapters.base import BaseNewsAdapter, parse_datetime
from engine.news_radar.types import NewsCandidate


def _text_content(element: Tag | None) -> str:
    if element is None:
        return ""
    return element.get_text(" ", strip=True)


class HTMLListNewsAdapter(BaseNewsAdapter):
    def parse(self, payload: str) -> list[NewsCandidate]:
        soup = BeautifulSoup(payload, "html.parser")
        item_selector = self.source.config.get("item_selector", "article")
        link_selector = self.source.config.get("link_selector", "a")
        summary_selector = self.source.config.get("summary_selector", "")
        time_selector = self.source.config.get("time_selector", "")

        candidates: list[NewsCandidate] = []
        for row in soup.select(item_selector):
            link_element = row.select_one(link_selector)
            title = _text_content(link_element)
            href = ""
            if link_element is not None:
                href = str(link_element.get("href", "")).strip()
            if not title or not href:
                continue
            summary_element = row.select_one(summary_selector) if summary_selector else None
            time_element = row.select_one(time_selector) if time_selector else None
            published_value = ""
            if time_element is not None:
                published_value = str(time_element.get("datetime", "")).strip() or _text_content(time_element)
            candidates.append(
                self.build_candidate(
                    title=title,
                    url=href,
                    summary=_text_content(summary_element),
                    content=_text_content(summary_element),
                    published_at=parse_datetime(published_value),
                    raw_payload={"title": title, "href": href},
                )
            )
        return candidates
