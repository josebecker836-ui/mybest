from __future__ import annotations

import json
from pathlib import Path


def _write_strategy_catalog(path: Path, payload: list[dict[str, object]]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )


def _seed_confirmed_top10(app_db: Path, *, active_ids: list[str]) -> None:
    from app.db.init_db import init_db
    from engine.strategy_evaluation_store import StrategyEvaluationStore

    init_db(app_db)
    store = StrategyEvaluationStore(app_db)
    run_id = store.create_run(
        run_date="20260317",
        window_start="20250918",
        window_end="20260316",
        status="ready",
        is_success=True,
        summary_text="seed",
    )
    snapshot_id = store.save_snapshot(
        run_id,
        active_top10=["s1", "s2", "s3"],
        candidate_top10=active_ids,
        keep_list=[],
        add_list=active_ids,
        drop_list=["s1", "s2", "s3"],
        summary_text="seed",
    )
    store.confirm_snapshot(
        snapshot_id,
        effective_top10=active_ids,
        decision_note="confirmed for test",
    )


def test_strategy_registry_loads_top_ten_strategies():
    from engine.strategy_registry import StrategyRegistry

    registry = StrategyRegistry.load_from_file(
        Path("config") / "strategy_catalog.json"
    )
    enabled = registry.enabled()
    assert len(enabled) == 10
    assert enabled[0].strategy_id
    assert enabled[0].strategy_name


def test_load_candidate_pool_keeps_rule_texts(tmp_path: Path):
    from engine.strategy_registry import StrategyRegistry

    pool_path = tmp_path / "strategy_candidate_pool.json"
    pool_path.write_text(
        json.dumps(
            [
                {
                    "strategy_id": "s2",
                    "strategy_name": "策略二",
                    "buy_rule_text": "回踩后买入",
                    "sell_rule_text": "破位后卖出",
                    "enabled": True,
                    "priority_weight": 1.0,
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    registry = StrategyRegistry.load_from_file(pool_path)

    active = registry.select_active(["s2"])

    assert [item.strategy_id for item in active] == ["s2"]
    assert active[0].buy_rule_text == "回踩后买入"


def test_select_active_falls_back_to_enabled_order_when_ids_missing():
    from engine.strategy_registry import StrategyDefinition, StrategyRegistry

    registry = StrategyRegistry(
        [
            StrategyDefinition("s1", "策略一", "买", "卖", True, 1.0),
            StrategyDefinition("s2", "策略二", "买", "卖", True, 0.9),
        ]
    )

    active = registry.select_active(["missing"])

    assert [item.strategy_id for item in active] == ["s1", "s2"]


def test_resolve_effective_catalog_prefers_latest_confirmed_top10(tmp_path: Path):
    from engine.strategy_registry import resolve_effective_catalog

    project_root = tmp_path / "project"
    config_dir = project_root / "config"
    config_dir.mkdir(parents=True)
    _write_strategy_catalog(
        config_dir / "strategy_catalog.json",
        [
            {
                "strategy_id": "s1",
                "strategy_name": "静态策略一",
                "buy_rule_text": "买一",
                "sell_rule_text": "卖一",
                "enabled": True,
                "priority_weight": 1.0,
            },
            {
                "strategy_id": "s2",
                "strategy_name": "静态策略二",
                "buy_rule_text": "买二",
                "sell_rule_text": "卖二",
                "enabled": True,
                "priority_weight": 0.9,
            },
            {
                "strategy_id": "s3",
                "strategy_name": "静态策略三",
                "buy_rule_text": "买三",
                "sell_rule_text": "卖三",
                "enabled": True,
                "priority_weight": 0.8,
            },
        ],
    )
    _write_strategy_catalog(
        config_dir / "strategy_candidate_pool.json",
        [
            {
                "strategy_id": "s9",
                "strategy_name": "候选策略九",
                "buy_rule_text": "买九",
                "sell_rule_text": "卖九",
                "enabled": True,
                "priority_weight": 1.0,
            },
            {
                "strategy_id": "s7",
                "strategy_name": "候选策略七",
                "buy_rule_text": "买七",
                "sell_rule_text": "卖七",
                "enabled": True,
                "priority_weight": 0.95,
            },
            {
                "strategy_id": "s3",
                "strategy_name": "候选策略三",
                "buy_rule_text": "买三",
                "sell_rule_text": "卖三",
                "enabled": True,
                "priority_weight": 0.8,
            },
        ],
    )

    app_db = tmp_path / "app.db"
    _seed_confirmed_top10(app_db, active_ids=["s9", "s7", "s3"])

    resolved = resolve_effective_catalog(project_root, app_db)

    assert [item["strategy_id"] for item in resolved] == ["s9", "s7", "s3"]
    assert resolved[0]["strategy_name"] == "候选策略九"


def test_resolve_effective_catalog_falls_back_to_static_catalog_without_decision(
    tmp_path: Path,
):
    from app.db.init_db import init_db
    from engine.strategy_registry import resolve_effective_catalog

    project_root = tmp_path / "project"
    config_dir = project_root / "config"
    config_dir.mkdir(parents=True)
    _write_strategy_catalog(
        config_dir / "strategy_catalog.json",
        [
            {
                "strategy_id": "s1",
                "strategy_name": "静态策略一",
                "buy_rule_text": "买一",
                "sell_rule_text": "卖一",
                "enabled": True,
                "priority_weight": 1.0,
            },
            {
                "strategy_id": "s2",
                "strategy_name": "静态策略二",
                "buy_rule_text": "买二",
                "sell_rule_text": "卖二",
                "enabled": True,
                "priority_weight": 0.9,
            },
        ],
    )
    _write_strategy_catalog(
        config_dir / "strategy_candidate_pool.json",
        [
            {
                "strategy_id": "s9",
                "strategy_name": "候选策略九",
                "buy_rule_text": "买九",
                "sell_rule_text": "卖九",
                "enabled": True,
                "priority_weight": 1.0,
            }
        ],
    )

    app_db = tmp_path / "app.db"
    init_db(app_db)

    resolved = resolve_effective_catalog(project_root, app_db)

    assert [item["strategy_id"] for item in resolved] == ["s1", "s2"]
    assert resolved[0]["strategy_name"] == "静态策略一"
