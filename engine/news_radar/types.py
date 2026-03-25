from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


VALID_SOURCE_TYPES = {"rss", "json", "html"}
VALID_IMPORTANCE_LEVELS = {"normal", "important", "red"}


@dataclass(slots=True)
class NewsSource:
    source_key: str
    source_name: str
    source_type: str
    url: str
    enabled: bool
    config: dict[str, Any] = field(default_factory=dict)
    category: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        if self.source_type not in VALID_SOURCE_TYPES:
            raise ValueError(f"unsupported source type: {self.source_type}")


@dataclass(slots=True)
class NewsCandidate:
    source_key: str
    source_name: str
    source_type: str
    title: str
    summary: str
    content: str
    url: str
    published_at: datetime | None
    fetched_at: datetime
    raw_payload: dict[str, Any]


@dataclass(slots=True)
class AlertDecision:
    should_push: bool
    reason: str


@dataclass(slots=True)
class NewsRadarRunResult:
    run_id: int
    run_status: str
    fetched_source_count: int
    error_count: int
    new_item_count: int
    new_cluster_count: int
    push_count: int

