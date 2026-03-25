from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


DEFAULT_MONTHLY_BUY_KINDS = ("month_trigger",)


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


class StrategyRegistry:
    def __init__(
        self,
        strategies: list[StrategyDefinition],
        monthly_buy_kinds: Iterable[str] | None = None,
    ) -> None:
        self._strategies = strategies
        self._monthly_buy_kinds = tuple(monthly_buy_kinds or DEFAULT_MONTHLY_BUY_KINDS)

    @classmethod
    def load_from_file(
        cls,
        path: str | Path,
        monthly_buy_kinds: Iterable[str] | None = None,
    ) -> "StrategyRegistry":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        strategies = [StrategyDefinition(**item) for item in payload]
        return cls(strategies, monthly_buy_kinds=monthly_buy_kinds)

    def enabled(self) -> list[StrategyDefinition]:
        return [strategy for strategy in self._strategies if strategy.enabled]

    def top_ranked(self, limit: int | None = None) -> list[StrategyDefinition]:
        ranked = sorted(
            self.enabled(),
            key=lambda strategy: (-strategy.priority_weight, strategy.strategy_id),
        )
        if limit is None:
            return ranked
        return ranked[: max(limit, 0)]

    def monthly_portfolio(self, limit: int | None = None) -> list[StrategyDefinition]:
        monthly_buy_kinds = set(self._monthly_buy_kinds)
        return [
            strategy
            for strategy in self.top_ranked(limit=limit)
            if strategy.buy_kind in monthly_buy_kinds
        ]

    def daily_pool(self, limit: int | None = None) -> list[StrategyDefinition]:
        monthly_buy_kinds = set(self._monthly_buy_kinds)
        return [
            strategy
            for strategy in self.top_ranked(limit=limit)
            if strategy.buy_kind not in monthly_buy_kinds
        ]
