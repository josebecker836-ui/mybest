from __future__ import annotations


def _merged_rows() -> list[dict[str, object]]:
    return [
        {
            "trade_date": "20260317",
            "stock_code": "000001.SZ",
            "stock_name": "平安银行",
            "final_action": "买入",
            "priority_rank": 3,
            "triggered_strategy_count": 3,
            "total_score": 18.0,
            "merge_reason": "多策略共振",
            "risk_level": "medium",
        },
        {
            "trade_date": "20260317",
            "stock_code": "000002.SZ",
            "stock_name": "万科A",
            "final_action": "买入",
            "priority_rank": 1,
            "triggered_strategy_count": 2,
            "total_score": 15.0,
            "merge_reason": "突破后涨速偏快",
            "risk_level": "medium",
        },
        {
            "trade_date": "20260317",
            "stock_code": "000003.SZ",
            "stock_name": "国农科技",
            "final_action": "买入",
            "priority_rank": 2,
            "triggered_strategy_count": 2,
            "total_score": 14.0,
            "merge_reason": "策略分歧明显",
            "risk_level": "high",
            "conflicting_action_count": 2,
        },
    ]


def _signal_rows() -> list[dict[str, object]]:
    return [
        {
            "trade_date": "20260317",
            "stock_code": "000001.SZ",
            "strategy_id": "s1",
            "strategy_name": "趋势突破",
            "raw_action": "买入",
            "features": {
                "trend_above_ma20": True,
                "trend_above_ma60": True,
                "recent_return_3d": 0.018,
                "volume_ratio": 1.35,
            },
        },
        {
            "trade_date": "20260317",
            "stock_code": "000001.SZ",
            "strategy_id": "s2",
            "strategy_name": "多头回踩",
            "raw_action": "买入",
            "features": {
                "trend_above_ma20": True,
                "trend_above_ma60": True,
                "recent_return_3d": 0.018,
                "volume_ratio": 1.35,
            },
        },
        {
            "trade_date": "20260317",
            "stock_code": "000001.SZ",
            "strategy_id": "s3",
            "strategy_name": "量价共振",
            "raw_action": "买入",
            "features": {
                "trend_above_ma20": True,
                "trend_above_ma60": True,
                "recent_return_3d": 0.018,
                "volume_ratio": 1.35,
            },
        },
        {
            "trade_date": "20260317",
            "stock_code": "000002.SZ",
            "strategy_id": "s4",
            "strategy_name": "短线突破",
            "raw_action": "买入",
            "features": {
                "trend_above_ma20": True,
                "trend_above_ma60": True,
                "recent_return_3d": 0.082,
                "volume_ratio": 1.80,
            },
        },
        {
            "trade_date": "20260317",
            "stock_code": "000002.SZ",
            "strategy_id": "s5",
            "strategy_name": "回踩确认",
            "raw_action": "买入",
            "features": {
                "trend_above_ma20": True,
                "trend_above_ma60": True,
                "recent_return_3d": 0.082,
                "volume_ratio": 1.80,
            },
        },
        {
            "trade_date": "20260317",
            "stock_code": "000003.SZ",
            "strategy_id": "s6",
            "strategy_name": "冲高回落",
            "raw_action": "买入",
            "features": {
                "trend_above_ma20": True,
                "trend_above_ma60": True,
                "recent_return_3d": 0.012,
                "volume_ratio": 1.20,
            },
        },
        {
            "trade_date": "20260317",
            "stock_code": "000003.SZ",
            "strategy_id": "s7",
            "strategy_name": "反向减仓",
            "raw_action": "卖出",
            "features": {
                "trend_above_ma20": True,
                "trend_above_ma60": True,
                "recent_return_3d": 0.012,
                "volume_ratio": 1.20,
            },
        },
    ]


def _strategy_quality_lookup() -> dict[str, dict[str, object]]:
    return {
        "s1": {"confidence_score": 0.82},
        "s2": {"confidence_score": 0.79},
        "s3": {"confidence_score": 0.77},
        "s4": {"confidence_score": 0.74},
        "s5": {"confidence_score": 0.71},
        "s6": {"confidence_score": 0.68},
        "s7": {"confidence_score": 0.65},
    }


def test_enrich_recommendations_orders_pass_before_watch_before_blocked():
    from engine.recommendation_quality_enricher import enrich_recommendations
    from engine.signal_quality_evaluator import DEFAULT_THRESHOLDS

    result = enrich_recommendations(
        merged_rows=_merged_rows(),
        signal_rows=_signal_rows(),
        strategy_quality_lookup=_strategy_quality_lookup(),
        thresholds=DEFAULT_THRESHOLDS,
    )

    assert [row["stock_code"] for row in result.ordered_rows] == [
        "000001.SZ",
        "000002.SZ",
        "000003.SZ",
    ]
    assert [row["quality_status"] for row in result.ordered_rows] == [
        "pass",
        "watch",
        "blocked",
    ]
    assert [row["priority_rank"] for row in result.ordered_rows] == [1, 2, 3]


def test_enrich_recommendations_keeps_blocked_rows_out_of_main_list():
    from engine.recommendation_quality_enricher import enrich_recommendations
    from engine.signal_quality_evaluator import DEFAULT_THRESHOLDS

    result = enrich_recommendations(
        merged_rows=_merged_rows(),
        signal_rows=_signal_rows(),
        strategy_quality_lookup=_strategy_quality_lookup(),
        thresholds=DEFAULT_THRESHOLDS,
    )

    assert [row["stock_code"] for row in result.main_rows] == [
        "000001.SZ",
        "000002.SZ",
    ]
    assert [row["stock_code"] for row in result.watch_rows] == ["000002.SZ"]
    assert [row["stock_code"] for row in result.blocked_rows] == ["000003.SZ"]
    assert result.audit_rows[1]["risk_flags"] == ["extended_breakout"]
    assert result.audit_rows[1]["triggered_strategy_names"] == ["短线突破", "回踩确认"]
    assert result.audit_rows[2]["blocked_from_main_list"] is True
