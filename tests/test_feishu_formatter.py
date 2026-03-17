from __future__ import annotations


def _snapshot_fixture(
    *,
    status: str = "ready",
    items: list[dict] | None = None,
    block_reason: str = "",
) -> dict:
    snapshot_items = items if items is not None else [
        {
            "priority_rank": 1,
            "stock_code": "600519.SH",
            "stock_name": "贵州茅台",
            "action_label": "买入",
            "final_action": "买入",
            "triggered_strategy_count": 3,
            "total_score": 92.0,
            "primary_reason": "突破后回踩企稳，量价配合正常，短线与波段信号同时满足。",
            "quality_status": "pass",
            "quality_status_label": "放行",
            "execution_score": 86.0,
            "quality_summary": "放行：价格仍处在短中期趋势之上，趋势结构保持完整。",
            "risk_level": "medium",
            "strategy_names": ["50轮新策略A", "趋势确认B", "回踩承接C"],
            "detail_url": "http://localhost:8000/stocks/600519.SH",
        },
        {
            "priority_rank": 2,
            "stock_code": "300750.SZ",
            "stock_name": "宁德时代",
            "action_label": "加仓",
            "final_action": "加仓",
            "triggered_strategy_count": 2,
            "total_score": 88.5,
            "primary_reason": "回踩均线后重新放量，趋势延续概率较高。",
            "quality_status": "pass",
            "quality_status_label": "放行",
            "execution_score": 82.5,
            "quality_summary": "放行：趋势结构和量价匹配度都较好，可以优先处理。",
            "risk_level": "medium",
            "strategy_names": ["趋势确认B", "机构跟随D"],
            "detail_url": "http://localhost:8000/stocks/300750.SZ",
        },
        {
            "priority_rank": 3,
            "stock_code": "000333.SZ",
            "stock_name": "美的集团",
            "action_label": "持有",
            "final_action": "持有",
            "triggered_strategy_count": 1,
            "total_score": 81.2,
            "primary_reason": "已有仓位仍处于上升通道，暂时不需要主动减仓。",
            "quality_status": "watch",
            "quality_status_label": "观察",
            "execution_score": 71.2,
            "quality_summary": "观察：策略主要依赖单一信号，建议继续跟踪确认。",
            "risk_level": "low",
            "strategy_names": ["趋势确认B"],
            "detail_url": "http://localhost:8000/stocks/000333.SZ",
        },
        {
            "priority_rank": 4,
            "stock_code": "002594.SZ",
            "stock_name": "比亚迪",
            "action_label": "观察",
            "final_action": "观察",
            "triggered_strategy_count": 1,
            "total_score": 72.0,
            "primary_reason": "量能修复还不够，先看是否继续站稳关键位。",
            "quality_status": "watch",
            "quality_status_label": "观察",
            "execution_score": 65.0,
            "quality_summary": "观察：量能偏离常态，建议先等量价进一步匹配。",
            "risk_level": "high",
            "strategy_names": ["量价观察D"],
            "detail_url": "http://localhost:8000/stocks/002594.SZ",
        },
        {
            "priority_rank": 5,
            "stock_code": "601318.SH",
            "stock_name": "中国平安",
            "action_label": "减仓",
            "final_action": "减仓",
            "triggered_strategy_count": 2,
            "total_score": 66.0,
            "primary_reason": "反弹力度减弱，短线需要先收回部分仓位控制风险。",
            "quality_status": "blocked",
            "quality_status_label": "拦截",
            "execution_score": 38.5,
            "quality_summary": "拦截：同一只股票出现明显相反动作，当前不适合直接执行。",
            "risk_level": "high",
            "strategy_names": ["止盈保护E", "趋势转弱F"],
            "detail_url": "http://localhost:8000/stocks/601318.SH",
        },
        {
            "priority_rank": 6,
            "stock_code": "600036.SH",
            "stock_name": "招商银行",
            "action_label": "卖出",
            "final_action": "卖出",
            "triggered_strategy_count": 2,
            "total_score": 60.5,
            "primary_reason": "跌破保护位且资金承接不足，离场信号已经比较明确。",
            "quality_status": "blocked",
            "quality_status_label": "拦截",
            "execution_score": 31.0,
            "quality_summary": "拦截：短中期趋势同时失守，当前结构已经不适合直接执行。",
            "risk_level": "high",
            "strategy_names": ["止损保护G", "趋势转弱F"],
            "detail_url": "http://localhost:8000/stocks/600036.SH",
        },
    ]
    action_counts = {action: 0 for action in ["买入", "加仓", "持有", "减仓", "卖出", "观察"]}
    for item in snapshot_items:
        action_counts[item["action_label"]] += 1
    return {
        "trade_date": "20260316",
        "status": {"code": status, "block_reason": block_reason},
        "summary": {
            "recommendation_count": len(snapshot_items),
            "detail_batch_count": 2 if snapshot_items else 0,
            "action_counts": action_counts,
            "quality_counts": {"pass": 2, "watch": 2, "blocked": 2},
        },
        "items": snapshot_items,
    }


def test_push_plan_renders_overview_and_detail_batches():
    from integrations.feishu.formatter import build_push_plan

    snapshot = _snapshot_fixture()
    plan = build_push_plan(snapshot=snapshot, ops_url="http://localhost:8000/ops")

    assert plan["overview"]["message_kind"] == "overview"
    assert "盘前总览" in plan["overview"]["content"]
    assert "今日可执行" in plan["overview"]["content"]
    assert "执行台：http://localhost:8000/" in plan["overview"]["content"]
    assert len(plan["details"]) == 2
    assert plan["details"][0]["message_kind"] == "detail"
    assert plan["details"][0]["batch_no"] == 1
    assert "每日推荐 第 1 批" in plan["details"][0]["content"]
    assert "[买入] #1 600519.SH 贵州茅台" in plan["details"][0]["content"]
    assert "执行判断：放行 | 执行分 86.0" in plan["details"][0]["content"]
    assert "质量说明：放行：价格仍处在短中期趋势之上，趋势结构保持完整。" in plan["details"][0]["content"]
    assert "详情分析：http://localhost:8000/stocks/600519.SH" in plan["details"][0]["content"]


def test_push_plan_overview_renders_quality_layering() -> None:
    from integrations.feishu.formatter import build_push_plan

    snapshot = _snapshot_fixture()
    plan = build_push_plan(snapshot=snapshot, ops_url="http://localhost:8000/ops")

    assert "质量分层：放行 2 / 观察 2 / 拦截 2" in plan["overview"]["content"]


def test_push_plan_empty_day_only_returns_overview():
    from integrations.feishu.formatter import build_push_plan

    snapshot = _snapshot_fixture(status="empty", items=[])
    plan = build_push_plan(snapshot=snapshot, ops_url="http://localhost:8000/ops")

    assert len(plan["details"]) == 0
    assert "今日无新增可执行标的" in plan["overview"]["content"]
    assert "建议以观察为主" in plan["overview"]["content"]


def test_push_plan_blocked_day_only_returns_blocking_overview():
    from integrations.feishu.formatter import build_push_plan

    snapshot = _snapshot_fixture(status="blocked", items=[], block_reason="A股数据未更新")
    plan = build_push_plan(snapshot=snapshot, ops_url="http://localhost:8000/ops")

    assert len(plan["details"]) == 0
    assert "暂不执行" in plan["overview"]["content"]
    assert "A股数据未更新" in plan["overview"]["content"]
    assert "运行控制台：http://localhost:8000/ops" in plan["overview"]["content"]
