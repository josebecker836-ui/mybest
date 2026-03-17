from __future__ import annotations

from pathlib import Path


def test_persist_run_results_snapshot_and_confirmed_decision(tmp_path: Path):
    from app.db.init_db import init_db
    from engine.strategy_evaluation_store import StrategyEvaluationStore

    db_path = init_db(tmp_path / "app_state.db")
    store = StrategyEvaluationStore(db_path)

    run_id = store.create_run(
        run_date="20260317",
        window_start="20250918",
        window_end="20260316",
    )
    store.save_results(
        run_id,
        [
            {
                "strategy_id": "s1",
                "strategy_name": "策略一",
                "rank_no": 1,
            }
        ],
    )
    snapshot_id = store.save_snapshot(
        run_id,
        active_top10=["s2"],
        candidate_top10=["s1"],
        keep_list=[],
        add_list=["s1"],
        drop_list=["s2"],
        summary_text="建议换入 s1",
    )

    store.confirm_snapshot(
        snapshot_id,
        effective_top10=["s1"],
        decision_note="人工确认",
    )

    assert store.load_latest_confirmed_top10() == ["s1"]


def test_load_latest_snapshot_returns_decoded_lists(tmp_path: Path):
    from app.db.init_db import init_db
    from engine.strategy_evaluation_store import StrategyEvaluationStore

    db_path = init_db(tmp_path / "app_state.db")
    store = StrategyEvaluationStore(db_path)

    run_id = store.create_run(
        run_date="20260317",
        window_start="20250918",
        window_end="20260316",
    )
    store.save_snapshot(
        run_id,
        active_top10=["s1", "s2"],
        candidate_top10=["s1", "s3"],
        keep_list=["s1"],
        add_list=["s3"],
        drop_list=["s2"],
        summary_text="建议换入 s3",
    )

    snapshot = store.load_latest_snapshot()

    assert snapshot is not None
    assert snapshot["active_top10"] == ["s1", "s2"]
    assert snapshot["candidate_top10"] == ["s1", "s3"]
    assert snapshot["summary_text"] == "建议换入 s3"
