from __future__ import annotations

from difflib import SequenceMatcher

from engine.news_radar.text import similarity_key


def titles_match(left_title: str, right_title: str, threshold: float = 0.72) -> bool:
    left_key = similarity_key(left_title)
    right_key = similarity_key(right_title)
    if not left_key or not right_key:
        return False
    if left_key == right_key:
        return True
    if left_key in right_key or right_key in left_key:
        return True
    return SequenceMatcher(None, left_key, right_key).ratio() >= threshold
