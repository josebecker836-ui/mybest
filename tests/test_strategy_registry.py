from __future__ import annotations

import json
from pathlib import Path


def test_strategy_registry_sorts_truncates_and_splits_top_twenty(tmp_path: Path):
    from engine.strategy_registry import StrategyRegistry

    payload = []
    for index in range(25):
        payload.append(
            {
                "strategy_id": f"strategy_{index:02d}",
                "strategy_name": f"Strategy {index:02d}",
                "buy_rule_text": "rule",
                "sell_rule_text": "rule",
                "enabled": True,
                "priority_weight": float(100 - index),
                "buy_kind": "month_trigger" if index % 4 == 0 else "two_day",
                "sell_kind": "double_ma",
                "params": {},
            }
        )

    catalog = tmp_path / "strategy_catalog.json"
    catalog.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    registry = StrategyRegistry.load_from_file(catalog)

    top_twenty = registry.top_ranked(limit=20)
    monthly = registry.monthly_portfolio(limit=20)
    daily = registry.daily_pool(limit=20)

    assert len(top_twenty) == 20
    assert all(item.enabled for item in top_twenty)
    assert [item.strategy_id for item in top_twenty[:3]] == [
        "strategy_00",
        "strategy_01",
        "strategy_02",
    ]
    assert all(item.buy_kind == "month_trigger" for item in monthly)
    assert all(item.buy_kind != "month_trigger" for item in daily)
    assert len(monthly) + len(daily) == 20


def test_production_strategy_catalog_builds_top_twenty_with_monthly_split():
    from engine.strategy_registry import StrategyRegistry

    registry = StrategyRegistry.load_from_file(Path("config") / "strategy_catalog.json")

    top_twenty = registry.top_ranked(limit=20)
    monthly = registry.monthly_portfolio(limit=20)
    daily = registry.daily_pool(limit=20)

    assert len(top_twenty) == 20
    assert len(monthly) == 6
    assert len(daily) == 14
