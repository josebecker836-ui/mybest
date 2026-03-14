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
