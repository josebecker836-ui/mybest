from __future__ import annotations

import hashlib
import re


_NOISE_TOKENS = {
    "alert",
    "alerts",
    "breaking",
    "flash",
    "urgent",
    "update",
    "快讯",
}


def normalize_title(title: str) -> str:
    normalized = title.strip().lower()
    normalized = re.sub(r"[【\[\(（].*?(快讯|breaking|flash|urgent).*?[】\]\)）]", " ", normalized)
    normalized = re.sub(r"[-:：|/]", " ", normalized)
    normalized = re.sub(r"[^\w\u4e00-\u9fff]+", " ", normalized)
    tokens = [token for token in normalized.split() if token and token not in _NOISE_TOKENS]
    return " ".join(tokens)


def similarity_key(title: str) -> str:
    return normalize_title(title)


def canonical_hash(title: str, url: str = "") -> str:
    basis = f"{similarity_key(title)}|{url.strip()}"
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()
