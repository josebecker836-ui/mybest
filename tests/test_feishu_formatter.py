from __future__ import annotations


def test_formatter_splits_recommendations_into_batches_of_five():
    from integrations.feishu.formatter import render_text_batches

    recommendations = [
        {
            "priority_rank": idx + 1,
            "stock_code": f"000{idx:03d}.SZ",
            "stock_name": f"Stock {idx}",
            "final_action": "买入",
            "triggered_strategy_count": 2,
            "total_score": 88.0,
            "merge_reason": "test",
        }
        for idx in range(12)
    ]

    batches = render_text_batches(recommendations)
    assert len(batches) == 3
    assert "第1批" in batches[0]
    assert "第3批" in batches[2]


def test_formatter_includes_detailed_fields_for_each_stock():
    from integrations.feishu.formatter import render_text_batches

    recommendations = [
        {
            "priority_rank": 1,
            "stock_code": "000001.SZ",
            "stock_name": "平安银行",
            "final_action": "买入",
            "triggered_strategy_count": 3,
            "total_score": 92.5,
            "merge_reason": "突破+动量+成交量",
            "risk_level": "medium",
            "strategy_names": ["20日突破", "两连涨动量", "ATR利润保护"],
            "detail_path": "/stocks/000001.SZ",
        }
    ]

    batch = render_text_batches(recommendations)[0]
    assert "平安银行" in batch
    assert "风险等级" in batch
    assert "触发策略" in batch
    assert "/stocks/000001.SZ" in batch
