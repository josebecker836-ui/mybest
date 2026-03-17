from __future__ import annotations

from engine.analytics import (
    build_history_overview_metrics,
    build_review_overview_metrics,
    build_stock_lifecycle_summary,
    match_recommendation_positions,
)


def test_match_recommendation_positions_prefers_effective_position_over_stock_only() -> None:
    merged_rows = [
        {"trade_date": "20260310", "stock_code": "000001.SZ", "final_action": "买入"},
        {"trade_date": "20260318", "stock_code": "000001.SZ", "final_action": "观察"},
    ]
    position_rows = [
        {
            "id": 1,
            "stock_code": "000001.SZ",
            "open_trade_date": "20260310",
            "close_trade_date": "20260314",
            "is_closed": 1,
        },
        {
            "id": 2,
            "stock_code": "000001.SZ",
            "open_trade_date": "20260318",
            "close_trade_date": "",
            "is_closed": 0,
        },
    ]

    matched = match_recommendation_positions(merged_rows, position_rows)

    assert matched[("20260310", "000001.SZ")]["id"] == 1
    assert matched[("20260318", "000001.SZ")]["id"] == 2


def test_match_recommendation_positions_returns_none_when_no_valid_instance_exists() -> None:
    matched = match_recommendation_positions(
        merged_rows=[{"trade_date": "20260318", "stock_code": "000002.SZ", "final_action": "观察"}],
        position_rows=[],
    )

    assert matched[("20260318", "000002.SZ")] is None


def test_build_history_overview_metrics_counts_valid_window_samples_only() -> None:
    metrics = build_history_overview_metrics(
        history_items=[
            {
                "current_status_code": "tracking",
                "has_review": False,
                "snapshot_map": {"1d": {"return_pct": 0.02, "max_drawdown_pct": -0.01}},
            },
            {
                "current_status_code": "closed",
                "has_review": True,
                "snapshot_map": {"1d": {"return_pct": -0.03, "max_drawdown_pct": -0.05}},
            },
            {
                "current_status_code": "pending_snapshot",
                "has_review": False,
                "snapshot_map": {},
            },
        ]
    )

    one_day = metrics["window_metrics"]["1d"]
    assert metrics["status_counts"]["tracking"] == 1
    assert metrics["status_counts"]["closed"] == 1
    assert metrics["status_counts"]["pending_snapshot"] == 1
    assert one_day["sample_count"] == 2
    assert one_day["win_rate"] == 0.5
    assert one_day["average_return_pct"] == -0.005
    assert one_day["average_max_drawdown_pct"] == -0.03


def test_build_stock_lifecycle_summary_uses_review_when_position_is_closed() -> None:
    summary = build_stock_lifecycle_summary(
        latest_position={"current_status": "减仓", "is_closed": 1, "close_trade_date": "20260320"},
        latest_review={
            "return_pct": 0.1236,
            "max_runup_pct": 0.138,
            "max_drawdown_pct": -0.042,
            "holding_days": 7,
            "outcome_label": "positive",
        },
        snapshot_map={"1d": {"return_pct": 0.021}},
    )

    assert summary["current_status_code"] == "closed"
    assert summary["holding_days"] == 7
    assert summary["current_or_final_return_pct"] == 0.1236
    assert summary["review_outcome_label"] == "positive"
    assert summary["snapshot_map"]["1d"]["return_pct"] == 0.021


def test_build_review_overview_metrics_counts_outcomes_and_averages() -> None:
    overview = build_review_overview_metrics(
        review_rows=[
            {"outcome_label": "positive", "return_pct": 0.12, "max_drawdown_pct": -0.03},
            {"outcome_label": "negative", "return_pct": -0.08, "max_drawdown_pct": -0.11},
            {"outcome_label": "positive", "return_pct": 0.05, "max_drawdown_pct": -0.02},
        ]
    )

    assert overview["review_count"] == 3
    assert overview["outcome_counts"]["positive"] == 2
    assert overview["outcome_counts"]["negative"] == 1
    assert overview["average_return_pct"] == 0.03
    assert overview["average_max_drawdown_pct"] == -0.053333
