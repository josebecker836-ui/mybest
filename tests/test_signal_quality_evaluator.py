from __future__ import annotations

from config.settings import AppSettings
from engine.signal_quality_evaluator import (
    DEFAULT_THRESHOLDS,
    SignalQualityInput,
    evaluate_signal_quality,
    quality_thresholds_from_settings,
)


def test_quality_evaluator_returns_pass_for_clean_multi_strategy_signal():
    result = evaluate_signal_quality(
        SignalQualityInput(
            stock_code="000001.SZ",
            final_action="买入",
            triggered_strategy_count=3,
            total_score=18.0,
            trend_above_ma20=True,
            trend_above_ma60=True,
            recent_return_3d=0.018,
            volume_ratio=1.35,
            conflicting_action_count=0,
            weak_strategy_count=0,
        ),
        thresholds=DEFAULT_THRESHOLDS,
    )

    assert result.quality_status == "pass"
    assert result.execution_score > 70
    assert result.risk_flags == []


def test_quality_evaluator_downgrades_extended_buy_signal_to_watch():
    result = evaluate_signal_quality(
        SignalQualityInput(
            stock_code="000001.SZ",
            final_action="买入",
            triggered_strategy_count=2,
            total_score=15.0,
            trend_above_ma20=True,
            trend_above_ma60=True,
            recent_return_3d=0.095,
            volume_ratio=1.8,
            conflicting_action_count=0,
            weak_strategy_count=0,
        ),
        thresholds=DEFAULT_THRESHOLDS,
    )

    assert result.quality_status == "watch"
    assert "extended_breakout" in result.risk_flags


def test_quality_evaluator_blocks_conflicting_signal():
    result = evaluate_signal_quality(
        SignalQualityInput(
            stock_code="000001.SZ",
            final_action="买入",
            triggered_strategy_count=2,
            total_score=14.0,
            trend_above_ma20=True,
            trend_above_ma60=True,
            recent_return_3d=0.01,
            volume_ratio=1.2,
            conflicting_action_count=2,
            weak_strategy_count=0,
        ),
        thresholds=DEFAULT_THRESHOLDS,
    )

    assert result.quality_status == "blocked"
    assert any(
        reason["rule_code"] == "strategy_conflict"
        for reason in result.quality_reasons
    )


def test_quality_evaluator_falls_back_to_watch_when_input_is_incomplete():
    result = evaluate_signal_quality(
        SignalQualityInput(
            stock_code="000001.SZ",
            final_action="买入",
            triggered_strategy_count=1,
            total_score=10.0,
            trend_above_ma20=None,
            trend_above_ma60=True,
            recent_return_3d=None,
            volume_ratio=1.2,
            conflicting_action_count=0,
            weak_strategy_count=0,
        ),
        thresholds=DEFAULT_THRESHOLDS,
    )

    assert result.quality_status == "watch"
    assert result.risk_flags == ["evaluation_incomplete"]


def test_quality_thresholds_from_settings_matches_default_thresholds():
    thresholds = quality_thresholds_from_settings(AppSettings())

    assert thresholds == DEFAULT_THRESHOLDS
