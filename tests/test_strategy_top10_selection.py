from __future__ import annotations


def test_build_candidate_top10_returns_keep_add_and_drop_lists():
    from engine.strategy_evaluation import StrategyEvaluationResult
    from engine.strategy_top10_selection import build_top10_proposal

    current_ids = ["s1", "s2", "s3"]
    ranked = [
        StrategyEvaluationResult(
            strategy_id="s2",
            strategy_name="策略二",
            return_pct=0.0,
            win_rate=0.0,
            max_drawdown_pct=0.0,
            trade_count=0,
            avg_holding_days=0.0,
            avg_trade_return_pct=0.0,
            confidence_score=0.0,
            composite_score=0.93,
            rank_no=1,
            eligible_for_top10=True,
        ),
        StrategyEvaluationResult(
            strategy_id="s4",
            strategy_name="策略四",
            return_pct=0.0,
            win_rate=0.0,
            max_drawdown_pct=0.0,
            trade_count=0,
            avg_holding_days=0.0,
            avg_trade_return_pct=0.0,
            confidence_score=0.0,
            composite_score=0.91,
            rank_no=2,
            eligible_for_top10=True,
        ),
        StrategyEvaluationResult(
            strategy_id="s1",
            strategy_name="策略一",
            return_pct=0.0,
            win_rate=0.0,
            max_drawdown_pct=0.0,
            trade_count=0,
            avg_holding_days=0.0,
            avg_trade_return_pct=0.0,
            confidence_score=0.0,
            composite_score=0.88,
            rank_no=3,
            eligible_for_top10=True,
        ),
    ]

    proposal = build_top10_proposal(ranked, current_ids=current_ids, limit=3)

    assert proposal.keep_list == ["s2", "s1"]
    assert proposal.add_list == ["s4"]
    assert proposal.drop_list == ["s3"]


def test_rank_results_assigns_rank_delta_and_human_summary():
    from engine.strategy_evaluation import StrategyEvaluationResult
    from engine.strategy_top10_selection import build_top10_proposal, rank_results

    ranked = rank_results(
        [
            StrategyEvaluationResult(
                strategy_id="s1",
                strategy_name="策略一",
                return_pct=0.0,
                win_rate=0.0,
                max_drawdown_pct=0.0,
                trade_count=0,
                avg_holding_days=0.0,
                avg_trade_return_pct=0.0,
                confidence_score=0.0,
                composite_score=0.81,
                eligible_for_top10=True,
            ),
            StrategyEvaluationResult(
                strategy_id="s2",
                strategy_name="策略二",
                return_pct=0.0,
                win_rate=0.0,
                max_drawdown_pct=0.0,
                trade_count=0,
                avg_holding_days=0.0,
                avg_trade_return_pct=0.0,
                confidence_score=0.0,
                composite_score=0.92,
                eligible_for_top10=True,
            ),
            StrategyEvaluationResult(
                strategy_id="s3",
                strategy_name="策略三",
                return_pct=0.0,
                win_rate=0.0,
                max_drawdown_pct=0.0,
                trade_count=0,
                avg_holding_days=0.0,
                avg_trade_return_pct=0.0,
                confidence_score=0.0,
                composite_score=0.78,
                eligible_for_top10=True,
            ),
        ],
        previous_ranks={"s1": 1, "s2": 3, "s3": 2},
    )

    proposal = build_top10_proposal(ranked, current_ids=["s1", "s3"], limit=2)

    assert [item.rank_no for item in ranked] == [1, 2, 3]
    assert [item.rank_delta for item in ranked] == [2, -1, -1]
    assert proposal.summary_text == "建议保留 1 条，换入 1 条，换出 1 条"
