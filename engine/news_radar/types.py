from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


VALID_SOURCE_TYPES = {"rss", "json", "html"}
VALID_SOURCE_TIERS = {"official", "aggregated", "media"}
VALID_REGIONS = {"domestic", "global"}
VALID_ACCESS_MODES = {"public", "authenticated"}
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
    source_tier: str = "media"
    region: str = "global"
    access_mode: str = "public"

    def __post_init__(self) -> None:
        if self.source_type not in VALID_SOURCE_TYPES:
            raise ValueError(f"unsupported source type: {self.source_type}")
        if self.source_tier not in VALID_SOURCE_TIERS:
            raise ValueError(f"unsupported source tier: {self.source_tier}")
        if self.region not in VALID_REGIONS:
            raise ValueError(f"unsupported region: {self.region}")
        if self.access_mode not in VALID_ACCESS_MODES:
            raise ValueError(f"unsupported access mode: {self.access_mode}")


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

