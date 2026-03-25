from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo


SHANGHAI = ZoneInfo("Asia/Shanghai")


def test_build_news_summary_payload_outputs_event_first_sections_and_conclusion():
    from engine.news_radar.summary_builder import build_news_summary_payload
    from engine.news_radar.types import NewsSummaryEvent, NewsSummarySnapshot, NewsSummaryStock

    snapshot = NewsSummarySnapshot(
        summary_type="post_close",
        summary_date="20260325",
        generated_at=datetime(2026, 3, 25, 15, 30, tzinfo=SHANGHAI),
        event_count=2,
        red_count=1,
        important_count=1,
        events=(
            NewsSummaryEvent(
                cluster_id=1,
                title="宁德时代产线事故持续发酵",
                highlight_reason="severity_upgrade",
                previous_level="important",
                first_level="important",
                final_level="red",
                latest_push_reason="severity_upgrade",
                first_hit_at=datetime(2026, 3, 25, 10, 0, tzinfo=SHANGHAI),
                latest_hit_at=datetime(2026, 3, 25, 12, 30, tzinfo=SHANGHAI),
                source_count=3,
                item_count=4,
                window_push_count=2,
                latest_url="https://example.com/event/1",
                source_names=("快讯 A", "证券时报", "证监会"),
                core_stocks=(
                    NewsSummaryStock(
                        stock_code="300750.SZ",
                        stock_name="宁德时代",
                        final_action="买入",
                        priority_rank=1,
                        total_score=96.0,
                        triggered_strategy_count=3,
                        mention_count=2,
                        title_match=True,
                    ),
                ),
            ),
            NewsSummaryEvent(
                cluster_id=2,
                title="平安银行收到监管问询",
                highlight_reason="matched_important_rules",
                previous_level=None,
                first_level="important",
                final_level="important",
                latest_push_reason="first_push",
                first_hit_at=datetime(2026, 3, 25, 14, 20, tzinfo=SHANGHAI),
                latest_hit_at=datetime(2026, 3, 25, 14, 20, tzinfo=SHANGHAI),
                source_count=2,
                item_count=2,
                window_push_count=1,
                latest_url="https://example.com/event/2",
                source_names=("快讯 B", "财联社"),
                core_stocks=(
                    NewsSummaryStock(
                        stock_code="000001.SZ",
                        stock_name="平安银行",
                        final_action="观察",
                        priority_rank=3,
                        total_score=82.0,
                        triggered_strategy_count=1,
                        mention_count=1,
                        title_match=True,
                    ),
                ),
            ),
        ),
        stock_spotlight=(
            NewsSummaryStock(
                stock_code="300750.SZ",
                stock_name="宁德时代",
                final_action="买入",
                priority_rank=1,
                total_score=96.0,
                triggered_strategy_count=3,
                mention_count=3,
                title_match=True,
                event_count=2,
                highest_level="red",
            ),
            NewsSummaryStock(
                stock_code="000001.SZ",
                stock_name="平安银行",
                final_action="观察",
                priority_rank=3,
                total_score=82.0,
                triggered_strategy_count=1,
                mention_count=1,
                title_match=True,
                event_count=1,
                highest_level="important",
            ),
        ),
    )

    payload = build_news_summary_payload(snapshot)

    assert payload["title"] == "新闻雷达盘后复盘"
    assert payload["conclusion"].startswith("当天命中 2 个重点事件")
    assert "宁德时代" in payload["conclusion"]
    assert payload["events"][0]["tag"] == "升级至标红"
    assert payload["events"][0]["core_stock_lines"][0] == "宁德时代 买入 #1"
    assert payload["events"][1]["tag"] == "新命中重要"
    assert payload["stock_spotlight"][0]["line"] == "宁德时代 · 2个事件 · 最高标红"


def test_build_news_summary_payload_handles_empty_stock_matches():
    from engine.news_radar.summary_builder import build_news_summary_payload
    from engine.news_radar.types import NewsSummaryEvent, NewsSummarySnapshot

    snapshot = NewsSummarySnapshot(
        summary_type="pre_open",
        summary_date="20260325",
        generated_at=datetime(2026, 3, 25, 8, 30, tzinfo=SHANGHAI),
        event_count=1,
        red_count=0,
        important_count=1,
        events=(
            NewsSummaryEvent(
                cluster_id=1,
                title="海外监管发布调查通告",
                highlight_reason="matched_important_rules",
                previous_level=None,
                first_level="important",
                final_level="important",
                latest_push_reason="first_push",
                first_hit_at=datetime(2026, 3, 25, 8, 5, tzinfo=SHANGHAI),
                latest_hit_at=datetime(2026, 3, 25, 8, 5, tzinfo=SHANGHAI),
                source_count=1,
                item_count=1,
                window_push_count=1,
                latest_url="https://example.com/event/3",
            ),
        ),
    )

    payload = build_news_summary_payload(snapshot)

    assert payload["title"] == "新闻雷达盘前命中"
    assert payload["events"][0]["core_stock_lines"] == ["未识别到当日核心个股"]
    assert payload["stock_spotlight"] == []
