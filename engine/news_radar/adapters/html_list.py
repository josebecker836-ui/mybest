from __future__ import annotations

from xml.etree import ElementTree as ET

from engine.news_radar.adapters.base import BaseNewsAdapter, parse_datetime
from engine.news_radar.types import NewsCandidate


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _class_list(element: ET.Element) -> set[str]:
    return set(element.attrib.get("class", "").split())


def _matches_simple_selector(element: ET.Element, token: str) -> bool:
    if token.startswith("."):
        return token[1:] in _class_list(element)
    return _local_name(element.tag) == token


def _select_all(root: ET.Element, selector: str) -> list[ET.Element]:
    tokens = [token for token in selector.split() if token]
    if not tokens:
        return []
    current = [root]
    for token in tokens:
        next_nodes: list[ET.Element] = []
        for node in current:
            for descendant in node.iter():
                if descendant is node:
                    continue
                if _matches_simple_selector(descendant, token):
                    next_nodes.append(descendant)
        current = next_nodes
    return current


def _first(root: ET.Element, selector: str) -> ET.Element | None:
    matches = _select_all(root, selector)
    return matches[0] if matches else None


def _text_content(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return "".join(element.itertext()).strip()


class HTMLListNewsAdapter(BaseNewsAdapter):
    def parse(self, payload: str) -> list[NewsCandidate]:
        root = ET.fromstring(payload)
        item_selector = self.source.config.get("item_selector", "article")
        link_selector = self.source.config.get("link_selector", "a")
        summary_selector = self.source.config.get("summary_selector", "")
        time_selector = self.source.config.get("time_selector", "")

        candidates: list[NewsCandidate] = []
        for row in _select_all(root, item_selector):
            link_element = _first(row, link_selector)
            title = _text_content(link_element)
            href = link_element.attrib.get("href", "") if link_element is not None else ""
            if not title or not href:
                continue
            summary_element = _first(row, summary_selector) if summary_selector else None
            time_element = _first(row, time_selector) if time_selector else None
            published_value = ""
            if time_element is not None:
                published_value = time_element.attrib.get("datetime", "") or _text_content(time_element)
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
