from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class StrategyDefinition:
    strategy_id: str
    strategy_name: str
    buy_rule_text: str
    sell_rule_text: str
    enabled: bool
    priority_weight: float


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
