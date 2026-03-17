from __future__ import annotations

from app.web.presenters import (
    build_dashboard_execution_view,
    build_history_page_view,
    build_reviews_page_view,
    build_stock_detail_view,
    build_strategy_evaluation_detail_view,
    build_strategy_evaluation_overview_view,
    build_strategy_top10_decision_view,
    build_strategy_top10_history_view,
)


def _runtime_summary(*, severity: str = "success", push_status: str = "pushed") -> dict[str, object]:
    return {
        "latest_trade_date": "20260313",
        "latest_run_date": "20260316",
        "today_recommendation_count": 3,
        "today_push_batch_count": 2,
        "recent_error": "",
        "diagnosis": {
            "severity_class": severity,
            "severity_label": "可用" if severity == "success" else "阻断",
            "diagnosis_label": "今日结果可用" if severity == "success" else "数据陈旧，今日推荐已阻断",
            "recommended_action": "先看今日优先股票" if severity == "success" else "先查看运行控制台",
            "blocking_stage_label": "无" if severity == "success" else "行情更新",
            "freshness_confidence_label": "high",
            "expected_trade_date": "20260316",
            "market_latest_trade_date": "20260316" if severity == "success" else "20260313",
        },
        "cards": [
            {
                "job_name": "daily_recommendation_push",
                "label": "已推送到飞书" if push_status == "pushed" else "已生成待推送结果",
                "status": push_status,
                "status_class": "success" if push_status == "pushed" else "warning",
            }
        ],
    }


def test_dashboard_view_marks_ready_when_diagnosis_is_usable() -> None:
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "买入",
                "total_score": 88.5,
                "merge_reason": "20日突破并放量确认",
                "risk_level": "medium",
                "priority_rank": 1,
                "triggered_strategy_count": 2,
            }
        ],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert view["hero_summary"]["page_title"] == "今日盘前执行台"
    assert view["hero_summary"]["status_label"] == "正常可执行"
    assert view["hero_summary"]["recommendation_count"] == 1
    assert view["hero_summary"]["buy_like_count"] == 1
    assert view["hero_summary"]["sell_like_count"] == 0
    assert view["hero_summary"]["headline"].startswith("正常可执行")


def test_dashboard_view_marks_push_pending_when_results_exist_but_push_is_partial() -> None:
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "买入",
                "total_score": 88.5,
                "merge_reason": "20日突破并放量确认",
                "risk_level": "medium",
                "priority_rank": 1,
                "triggered_strategy_count": 2,
            }
        ],
        signal_rows=[],
        runtime_summary=_runtime_summary(push_status="partial"),
        strategy_catalog=[],
    )
    assert view["hero_summary"]["status_label"] == "结果已生成，推送未完成"


def test_dashboard_view_marks_blocked_when_runtime_is_error() -> None:
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[{"stock_code": "000001.SZ", "priority_rank": 1}],
        signal_rows=[],
        runtime_summary=_runtime_summary(severity="error"),
        strategy_catalog=[],
    )
    assert view["hero_summary"]["status_label"] == "数据异常，今日阻断"
    assert view["top_actions"] == []
    assert view["action_groups"] == []


def test_dashboard_view_limits_top_actions_to_first_six_by_priority() -> None:
    rows = [
        {
            "stock_code": f"00000{i}.SZ",
            "stock_name": f"测试{i}",
            "final_action": "买入",
            "total_score": 90 - i,
            "merge_reason": "多策略共振",
            "risk_level": "medium",
            "priority_rank": i,
            "triggered_strategy_count": 2,
        }
        for i in range(1, 8)
    ]
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=rows,
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert len(view["top_actions"]) == 6
    assert [item["priority_rank"] for item in view["top_actions"]] == [1, 2, 3, 4, 5, 6]


def test_dashboard_view_groups_actions_without_reordering() -> None:
    rows = [
        {
            "stock_code": "000001.SZ",
            "stock_name": "平安银行",
            "final_action": "卖出",
            "total_score": 76.0,
            "merge_reason": "跌破均线",
            "risk_level": "high",
            "priority_rank": 1,
            "triggered_strategy_count": 1,
        },
        {
            "stock_code": "000002.SZ",
            "stock_name": "万科A",
            "final_action": "买入",
            "total_score": 81.0,
            "merge_reason": "放量突破",
            "risk_level": "medium",
            "priority_rank": 2,
            "triggered_strategy_count": 2,
        },
    ]
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=rows,
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    groups = {item["action_label"]: item for item in view["action_groups"]}
    assert [item["priority_rank"] for item in groups["卖出"]["items"]] == [1]
    assert [item["priority_rank"] for item in groups["买入"]["items"]] == [2]


def test_dashboard_reason_prefers_multi_strategy_wording() -> None:
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "买入",
                "total_score": 88.5,
                "merge_reason": "20日突破并放量确认",
                "risk_level": "medium",
                "priority_rank": 1,
                "triggered_strategy_count": 3,
            }
        ],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert "同时命中 3 条策略" in view["top_actions"][0]["summary_reason"]


def test_dashboard_reason_prioritizes_sell_signal_copy() -> None:
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "卖出",
                "total_score": 71.2,
                "merge_reason": "跌破20日均线",
                "risk_level": "high",
                "priority_rank": 1,
                "triggered_strategy_count": 1,
            }
        ],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert "动作明确，应优先处理" in view["top_actions"][0]["summary_reason"]


def test_dashboard_reason_calls_out_high_risk() -> None:
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "观察",
                "total_score": 63.0,
                "merge_reason": "波动放大",
                "risk_level": "high",
                "priority_rank": 1,
                "triggered_strategy_count": 1,
            }
        ],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert "风险偏高" in view["top_actions"][0]["summary_reason"]


def test_dashboard_view_marks_empty_when_runtime_exists_but_no_recommendations() -> None:
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert view["hero_summary"]["status_label"] == "暂无数据"
    assert view["top_actions"] == []
    assert view["action_groups"] == []


def test_dashboard_view_uses_snapshot_reason_and_absolute_detail_url() -> None:
    view = build_dashboard_execution_view(
        trade_date="20260316",
        recommendation_rows=[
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
            }
        ],
        signal_rows=[
            {
                "trade_date": "20260316",
                "stock_code": "600519.SH",
                "strategy_id": "s1",
            },
            {
                "trade_date": "20260316",
                "stock_code": "600519.SH",
                "strategy_id": "s2",
            },
        ],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[
            {"strategy_id": "s1", "strategy_name": "50轮新策略A"},
            {"strategy_id": "s2", "strategy_name": "趋势确认B"},
        ],
        app_base_url="http://localhost:8000",
    )

    first = view["top_actions"][0]
    assert "同时命中 2 条策略" in first["summary_reason"]
    assert first["primary_reason"] == "突破后回踩企稳"
    assert first["strategy_tags"] == ["50轮新策略A", "趋势确认B"]
    assert first["detail_url"] == "http://localhost:8000/stocks/600519.SH"


def test_dashboard_view_splits_quality_gated_sections() -> None:
    view = build_dashboard_execution_view(
        trade_date="20260316",
        recommendation_rows=[
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "买入",
                "total_score": 92.0,
                "merge_reason": "趋势共振",
                "risk_level": "medium",
                "priority_rank": 1,
                "triggered_strategy_count": 2,
                "quality_status": "pass",
                "execution_score": 86.0,
                "quality_summary": "放行：趋势完整，量价配合正常。",
                "quality_reasons": [{"rule_title": "趋势完整度", "message": "均线结构健康"}],
                "risk_flags": [],
                "is_blocked": 0,
            },
            {
                "stock_code": "000002.SZ",
                "stock_name": "万科A",
                "final_action": "观察",
                "total_score": 76.0,
                "merge_reason": "短期涨速偏快",
                "risk_level": "medium",
                "priority_rank": 2,
                "triggered_strategy_count": 1,
                "quality_status": "watch",
                "execution_score": 68.0,
                "quality_summary": "观察：短期涨速偏快，建议等回踩或二次确认。",
                "quality_reasons": [{"rule_title": "追高风险", "message": "建议等回踩"}],
                "risk_flags": ["extended_breakout"],
                "is_blocked": 0,
            },
            {
                "stock_code": "000003.SZ",
                "stock_name": "招商银行",
                "final_action": "买入",
                "total_score": 61.0,
                "merge_reason": "量价异常",
                "risk_level": "high",
                "priority_rank": 3,
                "triggered_strategy_count": 1,
                "quality_status": "blocked",
                "execution_score": 41.0,
                "quality_summary": "拦截：成交量失真且波动过大，暂不进入正式推荐。",
                "quality_reasons": [{"rule_title": "成交量失真", "message": "量能异常"}],
                "risk_flags": ["volume_distortion"],
                "is_blocked": 1,
            },
        ],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )

    assert [item["stock_code"] for item in view["formal_recommendations"]] == ["000001.SZ"]
    assert view["formal_recommendations"][0]["quality_status_label"] == "放行"
    assert [item["stock_code"] for item in view["watch_pool"]] == ["000002.SZ"]
    assert view["watch_pool"][0]["quality_summary"] == "观察：短期涨速偏快，建议等回踩或二次确认。"
    assert view["blocked_summary"]["count"] == 1
    assert view["blocked_summary"]["items"][0]["stock_code"] == "000003.SZ"


def _strategy_catalog() -> list[dict[str, object]]:
    return [
        {
            "strategy_id": "s1",
            "strategy_name": "策略一",
            "buy_rule_text": "突破后回踩买入",
            "sell_rule_text": "跌破支撑卖出",
            "enabled": True,
            "priority_weight": 1.0,
        },
        {
            "strategy_id": "s2",
            "strategy_name": "策略二",
            "buy_rule_text": "放量突破买入",
            "sell_rule_text": "趋势转弱卖出",
            "enabled": True,
            "priority_weight": 0.9,
        },
        {
            "strategy_id": "s3",
            "strategy_name": "策略三",
            "buy_rule_text": "均线拐头买入",
            "sell_rule_text": "失守均线卖出",
            "enabled": True,
            "priority_weight": 0.8,
        },
        {
            "strategy_id": "s4",
            "strategy_name": "策略四",
            "buy_rule_text": "回调企稳买入",
            "sell_rule_text": "跌破前低卖出",
            "enabled": True,
            "priority_weight": 0.7,
        },
    ]


def _strategy_results() -> list[dict[str, object]]:
    return [
        {
            "strategy_id": "s4",
            "strategy_name": "策略四",
            "return_pct": 0.14,
            "win_rate": 0.68,
            "max_drawdown_pct": 0.05,
            "trade_count": 12,
            "avg_holding_days": 6.0,
            "avg_trade_return_pct": 0.03,
            "confidence_score": 0.84,
            "composite_score": 0.91,
            "rank_no": 1,
            "rank_delta": 2,
            "warning_flags": [],
            "eligible_for_top10": True,
        },
        {
            "strategy_id": "s1",
            "strategy_name": "策略一",
            "return_pct": 0.12,
            "win_rate": 0.64,
            "max_drawdown_pct": 0.04,
            "trade_count": 10,
            "avg_holding_days": 5.0,
            "avg_trade_return_pct": 0.02,
            "confidence_score": 0.81,
            "composite_score": 0.88,
            "rank_no": 2,
            "rank_delta": -1,
            "warning_flags": [],
            "eligible_for_top10": True,
        },
        {
            "strategy_id": "s3",
            "strategy_name": "策略三",
            "return_pct": 0.07,
            "win_rate": 0.53,
            "max_drawdown_pct": 0.09,
            "trade_count": 3,
            "avg_holding_days": 4.0,
            "avg_trade_return_pct": 0.01,
            "confidence_score": 0.42,
            "composite_score": 0.61,
            "rank_no": 8,
            "rank_delta": -3,
            "warning_flags": ["low_sample"],
            "eligible_for_top10": False,
        },
    ]


def test_build_strategy_evaluation_overview_view_returns_human_summary() -> None:
    view = build_strategy_evaluation_overview_view(
        snapshot={
            "id": 7,
            "active_top10": ["s1", "s2"],
            "candidate_top10": ["s4", "s1"],
            "keep_list": ["s1"],
            "add_list": ["s4"],
            "drop_list": ["s2"],
            "summary_text": "建议保留 1 条，换入 1 条，换出 1 条",
        },
        results=_strategy_results(),
        strategy_catalog=_strategy_catalog(),
    )

    assert view["headline"] == "本周建议调整 1 条策略"
    assert view["candidate_top10"][0]["strategy_name"] == "策略四"
    assert view["candidate_top10"][0]["rank_summary"] == "第 1 名"
    assert view["risk_alerts"] == ["策略三：样本不足，仅建议继续观察"]


def test_build_stock_detail_view_includes_quality_panel_and_rule_outcomes() -> None:
    view = build_stock_detail_view(
        stock_code="000001.SZ",
        merged_row={
            "trade_date": "20260313",
            "stock_code": "000001.SZ",
            "stock_name": "平安银行",
            "final_action": "买入",
            "total_score": 88.5,
            "merge_reason": "20日突破并放量确认",
            "risk_level": "medium",
            "priority_rank": 1,
            "triggered_strategy_count": 2,
            "quality_status": "pass",
            "execution_score": 86.0,
            "quality_summary": "放行：趋势完整，量价配合正常。",
        },
        signal_rows=[
            {
                "trade_date": "20260313",
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "strategy_id": "s1",
                "raw_action": "买入",
                "reason_score": 88.5,
                "reason_text": "20日突破并且成交量温和放大",
            }
        ],
        chart_payload={},
        history_rows=[],
        position_rows=[],
        snapshot_rows=[],
        review_rows=[],
        strategy_catalog=_strategy_catalog(),
        quality_audit={
            "quality_status": "pass",
            "execution_score": 86.0,
            "quality_summary": "放行：趋势完整，量价配合正常。",
            "risk_flags": [],
            "rule_outcomes": [
                {
                    "rule_title": "趋势完整度",
                    "decision_effect": "boost",
                    "score_delta": 14.0,
                    "message": "价格仍处在短中期趋势之上，趋势结构保持完整。",
                }
            ],
        },
    )

    assert view["quality_panel"]["quality_status_label"] == "放行"
    assert view["quality_panel"]["execution_score"] == 86.0
    assert view["quality_panel"]["quality_summary"] == "放行：趋势完整，量价配合正常。"
    assert view["quality_panel"]["rule_outcomes"][0]["rule_title"] == "趋势完整度"


def test_build_history_page_view_surfaces_quality_snapshot() -> None:
    view = build_history_page_view(
        merged_rows=[
            {
                "trade_date": "20260313",
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "买入",
                "total_score": 88.5,
                "priority_rank": 1,
                "triggered_strategy_count": 2,
                "quality_status": "pass",
                "execution_score": 86.0,
                "quality_summary": "放行：趋势完整，量价配合正常。",
            },
            {
                "trade_date": "20260313",
                "stock_code": "000002.SZ",
                "stock_name": "万科A",
                "final_action": "观察",
                "total_score": 76.0,
                "priority_rank": 2,
                "triggered_strategy_count": 1,
                "quality_status": "watch",
                "execution_score": 68.0,
                "quality_summary": "观察：短期涨速偏快，建议等回踩或二次确认。",
            },
        ],
        signal_rows=[
            {
                "trade_date": "20260313",
                "stock_code": "000001.SZ",
                "strategy_id": "s1",
                "reason_score": 88.5,
            }
        ],
        position_rows=[],
        snapshot_rows=[],
        review_rows=[],
        strategy_catalog=_strategy_catalog(),
    )

    assert view["history_rows"][0]["quality_status_label"] == "放行"
    assert view["history_rows"][0]["execution_score"] == 86.0
    assert view["history_rows"][0]["quality_summary"] == "放行：趋势完整，量价配合正常。"
    assert view["history_rows"][1]["quality_status_label"] == "观察"


def test_build_reviews_page_view_includes_opening_quality_context() -> None:
    view = build_reviews_page_view(
        [
            {
                "position_id": 1,
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "open_trade_date": "20260313",
                "close_trade_date": "20260320",
                "holding_days": 7,
                "open_action": "买入",
                "close_action": "减仓",
                "return_pct": 12.36,
                "max_drawdown_pct": -4.2,
                "max_runup_pct": 13.8,
                "strategy_bundle": "20日突破 + 两连涨动量",
                "close_reason": "达到止盈阈值后回撤离场",
                "outcome_label": "positive",
                "summary_text": "买入后沿MA20上方推进，止盈后回撤受控。",
            }
        ],
        opening_quality_map={
            ("000001.SZ", "20260313"): {
                "quality_status": "pass",
                "execution_score": 86.0,
                "quality_summary": "放行：趋势完整，量价配合正常。",
                "rule_outcomes": [
                    {
                        "rule_title": "趋势完整度",
                        "decision_effect": "boost",
                        "message": "价格仍处在短中期趋势之上，趋势结构保持完整。",
                    }
                ],
            }
        },
    )

    quality = view["review_rows"][0]["opening_quality"]
    assert quality["quality_status_label"] == "放行"
    assert quality["execution_score"] == 86.0
    assert quality["quality_summary"] == "放行：趋势完整，量价配合正常。"
    assert quality["rule_outcomes"][0]["rule_title"] == "趋势完整度"


def test_build_strategy_evaluation_detail_view_includes_rules_and_rank_context() -> None:
    view = build_strategy_evaluation_detail_view(
        strategy_catalog=_strategy_catalog(),
        strategy_result=_strategy_results()[0],
        strategy_id="s4",
        recent_hits=[
            {
                "trade_date": "20260311",
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "return_pct": 0.03,
            }
        ],
        peer_results=_strategy_results()[1:],
    )

    assert view["strategy_name"] == "策略四"
    assert view["buy_rule_text"] == "回调企稳买入"
    assert view["rank_summary"] == "当前第 1 名，较上周上升 2 名"
    assert view["peer_comparisons"][0]["strategy_name"] == "策略一"


def test_build_strategy_top10_decision_view_summarizes_keep_add_drop_lists() -> None:
    view = build_strategy_top10_decision_view(
        snapshot={
            "id": 7,
            "active_top10": ["s1", "s2"],
            "candidate_top10": ["s4", "s1"],
            "keep_list": ["s1"],
            "add_list": ["s4"],
            "drop_list": ["s2"],
            "summary_text": "建议保留 1 条，换入 1 条，换出 1 条",
        },
        results=_strategy_results(),
        strategy_catalog=_strategy_catalog(),
    )

    assert view["headline"] == "建议本周确认 1 条策略调整"
    assert view["keep_rows"][0]["strategy_name"] == "策略一"
    assert view["add_rows"][0]["strategy_name"] == "策略四"
    assert "综合分 0.91" in view["add_rows"][0]["reason_summary"]
    assert view["drop_rows"][0]["strategy_name"] == "策略二"


def test_build_strategy_top10_history_view_surfaces_confirmation_and_followups() -> None:
    view = build_strategy_top10_history_view(
        decisions=[
            {
                "snapshot_id": 7,
                "decision_status": "confirmed",
                "confirmed_at": "2026-03-09T18:00:00Z",
                "decision_note": "同意替换",
                "keep_list": ["s1"],
                "add_list": ["s4"],
                "drop_list": ["s2"],
                "followups": [
                    {
                        "window_label": "1周",
                        "summary_text": "覆盖 1/1 条策略，平均收益 4.00%，胜率 60.00%",
                    }
                ],
            }
        ],
        strategy_catalog=_strategy_catalog(),
    )

    row = view["decision_rows"][0]
    assert row["decision_status_label"] == "已确认"
    assert row["change_summary"] == "保留 1 条，换入 1 条，换出 1 条"
    assert row["add_names"] == ["策略四"]
    assert row["followups"][0]["window_label"] == "1周"
