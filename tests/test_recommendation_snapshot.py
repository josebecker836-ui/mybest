from __future__ import annotations


def test_snapshot_builds_ranked_items_and_action_counts() -> None:
    from engine.recommendation_snapshot import build_recommendation_snapshot

    snapshot = build_recommendation_snapshot(
        trade_date="20260316",
        rows=[
            {
                "stock_code": "600519.SH",
                "stock_name": "贵州茅台",
                "final_action": "买入",
                "total_score": 92.0,
                "merge_reason": "突破后回踩企稳",
                "risk_level": "medium",
                "priority_rank": 1,
                "triggered_strategy_count": 3,
                "triggered_strategy_ids": ["s1", "s2", "s3"],
            },
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "观察",
                "total_score": 63.5,
                "merge_reason": "量能仍需确认",
                "risk_level": "high",
                "priority_rank": 2,
                "triggered_strategy_count": 1,
                "triggered_strategy_ids": ["s4"],
            },
        ],
        strategy_catalog=[
            {"strategy_id": "s1", "strategy_name": "50轮新策略A"},
            {"strategy_id": "s2", "strategy_name": "趋势确认B"},
            {"strategy_id": "s3", "strategy_name": "回踩承接C"},
            {"strategy_id": "s4", "strategy_name": "量价观察D"},
        ],
        app_base_url="http://localhost:8000",
        status="ready",
    )

    assert snapshot["summary"]["recommendation_count"] == 2
    assert snapshot["summary"]["detail_batch_count"] == 1
    assert snapshot["summary"]["action_counts"]["买入"] == 1
    assert snapshot["items"][0]["priority_rank"] == 1
    assert snapshot["items"][0]["action_label"] == "买入"
    assert snapshot["items"][0]["strategy_names"] == ["50轮新策略A", "趋势确认B", "回踩承接C"]
    assert snapshot["items"][0]["detail_url"] == "http://localhost:8000/stocks/600519.SH"


def test_snapshot_empty_day_has_no_items_but_keeps_overview() -> None:
    from engine.recommendation_snapshot import build_recommendation_snapshot

    snapshot = build_recommendation_snapshot(
        trade_date="20260316",
        rows=[],
        strategy_catalog=[],
        app_base_url="http://localhost:8000",
        status="empty",
    )

    assert snapshot["summary"]["recommendation_count"] == 0
    assert snapshot["summary"]["detail_batch_count"] == 0
    assert snapshot["summary"]["quality_counts"] == {"pass": 0, "watch": 0, "blocked": 0}
    assert snapshot["items"] == []
    assert snapshot["status"]["code"] == "empty"


def test_snapshot_blocked_day_surfaces_block_reason() -> None:
    from engine.recommendation_snapshot import build_recommendation_snapshot

    snapshot = build_recommendation_snapshot(
        trade_date="20260316",
        rows=[],
        strategy_catalog=[],
        app_base_url="http://localhost:8000",
        status="blocked",
        block_reason="A股日线数据未更新到最近交易日",
    )

    assert snapshot["status"]["code"] == "blocked"
    assert snapshot["status"]["block_reason"] == "A股日线数据未更新到最近交易日"


def test_snapshot_surfaces_quality_status_and_execution_summary() -> None:
    from engine.recommendation_snapshot import build_recommendation_snapshot

    snapshot = build_recommendation_snapshot(
        trade_date="20260316",
        rows=[
            {
                "stock_code": "600519.SH",
                "stock_name": "贵州茅台",
                "final_action": "买入",
                "total_score": 92.0,
                "merge_reason": "突破后回踩企稳",
                "risk_level": "medium",
                "priority_rank": 1,
                "triggered_strategy_count": 2,
                "triggered_strategy_ids": ["s1", "s2"],
                "quality_status": "watch",
                "execution_score": 68.5,
                "quality_summary": "观察：短期涨速偏快，建议等回踩或二次确认后再考虑买入。",
                "quality_reasons": [
                    {
                        "rule_code": "chase_risk",
                        "rule_title": "追高风险",
                        "decision_effect": "downgrade",
                        "message": "短期涨速偏快，建议等回踩或二次确认后再考虑买入。",
                        "score_delta": -18.0,
                        "severity": "medium",
                    }
                ],
                "risk_flags": ["extended_breakout"],
                "is_blocked": False,
            }
        ],
        strategy_catalog=[
            {"strategy_id": "s1", "strategy_name": "50轮新策略A"},
            {"strategy_id": "s2", "strategy_name": "趋势确认B"},
        ],
        app_base_url="http://localhost:8000",
        status="ready",
    )

    assert snapshot["summary"]["quality_counts"] == {"pass": 0, "watch": 1, "blocked": 0}
    assert snapshot["items"][0]["quality_status"] == "watch"
    assert snapshot["items"][0]["quality_status_label"] == "观察"
    assert snapshot["items"][0]["execution_score"] == 68.5
    assert snapshot["items"][0]["quality_summary"].startswith("观察：")
    assert snapshot["items"][0]["summary_reason"] == "观察：短期涨速偏快，建议等回踩或二次确认后再考虑买入。"
    assert snapshot["items"][0]["risk_flags"] == ["extended_breakout"]
