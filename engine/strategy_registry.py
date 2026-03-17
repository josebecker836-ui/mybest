from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass
class StrategyDefinition:
    strategy_id: str
    strategy_name: str
    buy_rule_text: str
    sell_rule_text: str
    enabled: bool
    priority_weight: float
    buy_kind: str = ""
    sell_kind: str = ""
    params: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class StrategyRegistry:
    def __init__(self, strategies: list[StrategyDefinition]) -> None:
        self._strategies = strategies

    @classmethod
    def load_from_file(cls, path: str | Path) -> "StrategyRegistry":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        strategies = [StrategyDefinition(**item) for item in payload]
        return cls(strategies)

    def enabled(self) -> list[StrategyDefinition]:
        return [strategy for strategy in self._strategies if strategy.enabled]

    def select_active(
        self, strategy_ids: list[str] | None = None
    ) -> list[StrategyDefinition]:
        enabled = self.enabled()
        if not strategy_ids:
            return enabled
        by_id = {strategy.strategy_id: strategy for strategy in enabled}
        ordered = [by_id[item] for item in strategy_ids if item in by_id]
        return ordered or enabled


def _load_catalog_payload(path: str | Path) -> list[dict[str, Any]]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    return payload if isinstance(payload, list) else []


def resolve_effective_catalog(
    project_root: str | Path,
    app_db_path: str | Path,
) -> list[dict[str, Any]]:
    project_root = Path(project_root)
    fallback_catalog = _load_catalog_payload(project_root / "config" / "strategy_catalog.json")

    if not Path(app_db_path).exists():
        return fallback_catalog

    from engine.strategy_evaluation_store import StrategyEvaluationStore

    active_ids = StrategyEvaluationStore(app_db_path).load_latest_confirmed_top10()
    if not active_ids:
        return fallback_catalog

    candidate_pool_path = project_root / "config" / "strategy_candidate_pool.json"
    if not candidate_pool_path.exists():
        return fallback_catalog

    registry = StrategyRegistry.load_from_file(candidate_pool_path)
    active_catalog = [item.to_dict() for item in registry.select_active(active_ids)]
    return active_catalog or fallback_catalog
