from __future__ import annotations

from pathlib import Path


def test_strategy_registry_loads_top_ten_strategies():
    from engine.strategy_registry import StrategyRegistry

    registry = StrategyRegistry.load_from_file(
        Path("config") / "strategy_catalog.json"
    )
    enabled = registry.enabled()
    assert len(enabled) == 10
    assert enabled[0].strategy_id
    assert enabled[0].strategy_name
