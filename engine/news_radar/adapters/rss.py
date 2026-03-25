from __future__ import annotations

from xml.etree import ElementTree as ET

from engine.news_radar.adapters.base import BaseNewsAdapter, parse_datetime
from engine.news_radar.types import NewsCandidate


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find_text(node: ET.Element, names: tuple[str, ...]) -> str:
    for child in node.iter():
        if child is node:
            continue
        if _local_name(child.tag) in names:
            return "".join(child.itertext()).strip()
    return ""


class RSSNewsAdapter(BaseNewsAdapter):
    def parse(self, payload: str) -> list[NewsCandidate]:
        root = ET.fromstring(payload)
        candidates: list[NewsCandidate] = []
        for item in root.iter():
            if _local_name(item.tag) not in {"item", "entry"}:
                continue
            title = _find_text(item, ("title",))
            link = _find_text(item, ("link",))
            summary = _find_text(item, ("description", "summary", "content"))
            published_at = parse_datetime(
                _find_text(item, ("pubDate", "published", "updated"))
            )
            if not title or not link:
                continue
            candidates.append(
                self.build_candidate(
                    title=title,
                    url=link,
                    summary=summary,
                    content=summary,
                    published_at=published_at,
                    raw_payload={"title": title, "link": link},
                )
            )
        return candidates
