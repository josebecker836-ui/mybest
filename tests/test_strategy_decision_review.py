from __future__ import annotations

from engine.strategy_decision_review import build_decision_followups


def test_build_decision_followups_returns_1w_4w_8w_windows() -> None:
    followups = build_decision_followups(
        effective_top10=["s1", "s2"],
        performance_by_window={
            "1w": [
                {
                    "strategy_id": "s1",
                    "return_pct": 0.05,
                    "win_rate": 0.60,
                    "max_drawdown_pct": 0.02,
                    "composite_score": 0.83,
                },
                {
                    "strategy_id": "s2",
                    "return_pct": 0.03,
                    "win_rate": 0.50,
                    "max_drawdown_pct": 0.01,
                    "composite_score": 0.79,
                },
            ],
            "4w": [
                {
                    "strategy_id": "s1",
                    "return_pct": 0.12,
                    "win_rate": 0.70,
                    "max_drawdown_pct": 0.05,
                    "composite_score": 0.88,
                }
            ],
            "8w": [],
        },
    )

    assert [item["window_label"] for item in followups] == ["1周", "4周", "8周"]
    assert followups[0]["sample_count"] == 2
    assert followups[0]["average_return_pct"] == 0.04
    assert followups[0]["average_win_rate"] == 0.55
    assert followups[1]["missing_count"] == 1
    assert followups[2]["summary_text"] == "暂无后验数据"
