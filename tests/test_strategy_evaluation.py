from __future__ import annotations


def test_confidence_score_penalizes_small_samples():
    from engine.strategy_evaluation import compute_confidence_score

    assert compute_confidence_score(trade_count=2, avg_holding_days=6) < 0.5


def test_guardrail_marks_low_sample_strategy_as_observation_only():
    from engine.strategy_evaluation import StrategyMetricInput, finalize_strategy_score

    result = finalize_strategy_score(
        StrategyMetricInput(
            strategy_id="s1",
            strategy_name="样本不足策略",
            return_pct=0.18,
            win_rate=0.7,
            max_drawdown_pct=0.05,
            trade_count=2,
            avg_holding_days=4,
            avg_trade_return_pct=0.04,
        ),
        min_trade_count=5,
    )

    assert result.eligible_for_top10 is False
    assert "low_sample" in result.warning_flags


def test_outlier_heavy_strategy_gets_confidence_penalty():
    from engine.strategy_evaluation import StrategyMetricInput, finalize_strategy_score

    result = finalize_strategy_score(
        StrategyMetricInput(
            strategy_id="s2",
            strategy_name="异常值策略",
            return_pct=0.12,
            win_rate=0.66,
            max_drawdown_pct=0.06,
            trade_count=6,
            avg_holding_days=5,
            avg_trade_return_pct=0.11,
        ),
        min_trade_count=5,
    )

    assert result.warning_flags == ["outlier_heavy"]
    assert result.confidence_score < 0.8


def test_better_quality_strategy_scores_higher():
    from engine.strategy_evaluation import StrategyMetricInput, finalize_strategy_score

    stronger = finalize_strategy_score(
        StrategyMetricInput(
            strategy_id="s3",
            strategy_name="更强策略",
            return_pct=0.22,
            win_rate=0.72,
            max_drawdown_pct=0.04,
            trade_count=10,
            avg_holding_days=6,
            avg_trade_return_pct=0.03,
        ),
        min_trade_count=5,
    )
    weaker = finalize_strategy_score(
        StrategyMetricInput(
            strategy_id="s4",
            strategy_name="更弱策略",
            return_pct=0.08,
            win_rate=0.55,
            max_drawdown_pct=0.12,
            trade_count=10,
            avg_holding_days=6,
            avg_trade_return_pct=0.02,
        ),
        min_trade_count=5,
    )

    assert stronger.composite_score > weaker.composite_score
