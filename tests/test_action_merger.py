from __future__ import annotations


def test_merge_prefers_risk_reduction_and_higher_trigger_count():
    from engine.action_merger import RawSignal, merge_signals

    signals = [
        RawSignal(stock_code="600000", strategy_id="s1", raw_action="买入", reason_score=80),
        RawSignal(stock_code="600000", strategy_id="s2", raw_action="卖出", reason_score=65),
        RawSignal(stock_code="600000", strategy_id="s3", raw_action="减仓", reason_score=55),
    ]

    merged = merge_signals(signals)

    assert merged.stock_code == "600000"
    assert merged.final_action == "卖出"
    assert merged.triggered_strategy_count == 3


def test_merge_prefers_more_same_direction_signals_then_total_score():
    from engine.action_merger import RawSignal, merge_signals

    signals = [
        RawSignal(stock_code="600001", strategy_id="s1", raw_action="买入", reason_score=60),
        RawSignal(stock_code="600001", strategy_id="s2", raw_action="买入", reason_score=50),
        RawSignal(stock_code="600001", strategy_id="s3", raw_action="观察", reason_score=95),
    ]

    merged = merge_signals(signals)

    assert merged.final_action == "买入"
    assert merged.direction_count == 2
    assert merged.total_score == 205
