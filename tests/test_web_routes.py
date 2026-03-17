from __future__ import annotations

import json
import sqlite3
import warnings
from pathlib import Path

from tests_support import get


def _seed_market_db(
    db_path: Path,
    *,
    latest_trade_date: str = "20260316",
    expected_trade_date: str = "20260316",
) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("create table stock_daily (ts_code text, trade_date text, close real)")
        conn.execute("create table trade_cal (cal_date text primary key, is_open integer)")
        conn.execute(
            "insert into stock_daily (ts_code, trade_date, close) values ('000001.SZ', ?, 10.0)",
            (latest_trade_date,),
        )
        trade_dates = sorted({latest_trade_date, expected_trade_date})
        conn.executemany(
            "insert into trade_cal (cal_date, is_open) values (?, 1)",
            [(trade_date,) for trade_date in trade_dates],
        )
        conn.commit()
    finally:
        conn.close()


def _seed_app_db(
    db_path: Path,
    *,
    push_status: str = "pushed",
    seed_recommendations: bool = True,
) -> None:
    chart_payload_path = db_path.parent / "chart_payloads" / "000001.SZ-20260313.json"
    chart_payload_path.parent.mkdir(parents=True, exist_ok=True)
    chart_payload_path.write_text(
        json.dumps(
            {
                "dates": ["2026-03-11", "2026-03-12", "2026-03-13"],
                "candles": [
                    [10.15, 10.32, 10.08, 10.38],
                    [10.34, 10.58, 10.26, 10.66],
                    [10.62, 10.90, 10.52, 10.98],
                ],
                "ma20": [10.05, 10.14, 10.30],
                "ma60": [9.88, 9.92, 9.90],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    conn = sqlite3.connect(str(db_path))
    try:
        if seed_recommendations:
            conn.execute(
                """
                insert into daily_merged_recommendations
                (
                  trade_date, stock_code, final_action, total_score, merge_reason, risk_level,
                  priority_rank, triggered_strategy_count, quality_status, execution_score,
                  quality_summary, quality_reasons_json, risk_flags_json, is_watch_only, is_blocked
                )
                values
                (
                  '20260313', '000001.SZ', '买入', 88.5, '测试原因', 'medium',
                  1, 2, 'pass', 86.0,
                  '放行：趋势完整，量价配合正常。',
                  '[{"rule_code":"trend_integrity","rule_title":"趋势完整度","message":"均线结构健康"}]',
                  '[]', 0, 0
                )
                """
            )
            conn.execute(
                """
                insert into daily_merged_recommendations
                (
                  trade_date, stock_code, final_action, total_score, merge_reason, risk_level,
                  priority_rank, triggered_strategy_count, quality_status, execution_score,
                  quality_summary, quality_reasons_json, risk_flags_json, is_watch_only, is_blocked
                )
                values
                (
                  '20260306', '000001.SZ', '观察', 73.2, '较早一期测试原因', 'low',
                  3, 1, 'watch', 63.0,
                  '观察：上一期信号强度一般，仅保留跟踪。',
                  '[{"rule_code":"trend_cooling","rule_title":"趋势降温","message":"需要继续观察"}]',
                  '[]', 1, 0
                )
                """
            )
            conn.execute(
                """
                insert into daily_merged_recommendations
                (
                  trade_date, stock_code, final_action, total_score, merge_reason, risk_level,
                  priority_rank, triggered_strategy_count, quality_status, execution_score,
                  quality_summary, quality_reasons_json, risk_flags_json, is_watch_only, is_blocked
                )
                values
                (
                  '20260313', '000002.SZ', '观察', 81.4, '放量突破后继续跟踪', 'medium',
                  2, 1, 'watch', 68.0,
                  '观察：短期涨速偏快，建议等回踩或二次确认。',
                  '[{"rule_code":"extended_breakout","rule_title":"追高风险","message":"建议等回踩"}]',
                  '["extended_breakout"]', 1, 0
                )
                """
            )
            conn.execute(
                """
                insert into daily_merged_recommendations
                (
                  trade_date, stock_code, final_action, total_score, merge_reason, risk_level,
                  priority_rank, triggered_strategy_count, quality_status, execution_score,
                  quality_summary, quality_reasons_json, risk_flags_json, is_watch_only, is_blocked
                )
                values
                (
                  '20260313', '000003.SZ', '买入', 61.0, '量价异常', 'high',
                  3, 1, 'blocked', 41.0,
                  '拦截：成交量失真且波动过大，暂不进入正式推荐。',
                  '[{"rule_code":"volume_distortion","rule_title":"成交量失真","message":"量能异常"}]',
                  '["volume_distortion"]', 0, 1
                )
                """
            )
            conn.execute(
                """
                insert into daily_strategy_signals
                (trade_date, stock_code, stock_name, strategy_id, raw_action, reason_score, reason_text, chart_payload_path, features_json)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "20260313",
                    "000001.SZ",
                    "平安银行",
                    "buy_break_20__sell_close_atr",
                    "买入",
                    88.5,
                    "20日突破并且成交量温和放大",
                    str(chart_payload_path),
                    json.dumps({"signal_strength": "high"}, ensure_ascii=False),
                ),
            )
            conn.execute(
                """
                insert into daily_strategy_signals
                (trade_date, stock_code, stock_name, strategy_id, raw_action, reason_score, reason_text, chart_payload_path, features_json)
                values ('20260306', '000001.SZ', '平安银行', 'buy_two_day__sell_double_ma_5_60', '观察', 73.2, '上一期仅做观察', '', '{}')
                """
            )
            conn.execute(
                """
                insert into daily_strategy_signals
                (trade_date, stock_code, stock_name, strategy_id, raw_action, reason_score, reason_text, chart_payload_path, features_json)
                values ('20260313', '000002.SZ', '万科A', 'buy_two_day__sell_double_ma_5_60', '买入', 81.4, '两连涨后量价配合，继续跟踪。', '', '{}')
                """
            )
            conn.execute(
                """
                insert into daily_strategy_signals
                (trade_date, stock_code, stock_name, strategy_id, raw_action, reason_score, reason_text, chart_payload_path, features_json)
                values ('20260313', '000003.SZ', '招商银行', 'buy_break_20__sell_close_atr', '买入', 61.0, '量价异常，等待质量闸门确认。', '', '{}')
                """
            )
        conn.execute(
            """
            insert into recommendation_positions
            (id, stock_code, stock_name, strategy_bundle, open_trade_date, open_action, open_price, current_status, close_trade_date, close_action, close_price, close_reason, is_closed)
            values (1, '000001.SZ', '平安银行', '20日突破 + 两连涨动量', '20260313', '买入', 10.52, 'closed', '20260320', '减仓', 11.82, '达到止盈阈值后回撤离场', 1)
            """
        )
        conn.execute(
            """
            insert into recommendation_positions
            (id, stock_code, stock_name, strategy_bundle, open_trade_date, open_action, open_price, current_status, close_trade_date, close_action, close_price, close_reason, is_closed)
            values (2, '000002.SZ', '万科A', '两连涨动量', '20260313', '买入', 15.25, '买入', '', '', 0, '', 0)
            """
        )
        conn.execute(
            """
            insert into recommendation_performance_snapshots
            (position_id, snapshot_date, holding_days, close_price, return_pct, max_runup_pct, max_drawdown_pct, window_tag)
            values
            (1, '20260314', 1, 10.74, 2.10, 2.60, -0.80, '1d'),
            (1, '20260317', 3, 11.15, 5.99, 7.10, -1.20, '3d'),
            (1, '20260319', 5, 11.46, 8.94, 11.20, -2.35, '5d')
            """
        )
        conn.execute(
            """
            insert into recommendation_performance_snapshots
            (position_id, snapshot_date, holding_days, close_price, return_pct, max_runup_pct, max_drawdown_pct, window_tag)
            values
            (2, '20260314', 1, 15.51, 1.70, 2.40, -0.60, '1d'),
            (2, '20260317', 3, 15.96, 4.66, 5.50, -1.10, '3d')
            """
        )
        conn.execute(
            """
            insert into recommendation_reviews
            (
              position_id, review_status, outcome_label, summary_text, open_trade_date, close_trade_date,
              holding_days, return_pct, open_action, close_action, strategy_bundle, close_reason,
              max_drawdown_pct, max_runup_pct
            )
            values
            (
              1, 'closed', 'positive', '买入后沿MA20上方推进，止盈后回撤受控。', '20260313', '20260320',
              7, 12.36, '买入', '减仓', '20日突破 + 两连涨动量', '达到止盈阈值后回撤离场',
              -4.20, 13.80
            )
            """
        )
        if seed_recommendations and push_status in {"pushed", "partial"}:
            conn.execute(
                """
                insert into push_batches
                (trade_date, batch_no, message_count, push_channel, push_status, payload_snapshot)
                values
                ('20260313', 1, 1, 'feishu', 'sent', '[]')
                """
            )
        conn.execute(
            """
            insert into daily_job_states
            (run_date, job_name, status, trade_date, message, payload_json, updated_at)
            values
            ('20260316', 'market_data_update', 'updated', '20260313', 'market ok', '{}', '2026-03-16 07:40:00'),
            ('20260316', 'daily_strategy_scan', 'prepared', '20260313', 'prepared 1 recommendations', '{}', '2026-03-16 07:50:00'),
            ('20260316', 'daily_recommendation_push', ?, '20260313', ?, '{}', '2026-03-16 08:00:00'),
            ('20260315', 'market_data_update', 'failed', '20260312', 'token expired', '{}', '2026-03-15 07:40:00')
            """,
            (
                push_status,
                "pushed 1 batches" if push_status == "pushed" else "push pending",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    _seed_quality_audits(db_path)


def _seed_quality_audits(db_path: Path) -> None:
    from engine.quality_audit_store import QualityAuditStore

    QualityAuditStore(db_path).replace_trade_date_audits(
        trade_date="20260313",
        audits=[
            {
                "stock_code": "000001.SZ",
                "final_action": "买入",
                "quality_status": "pass",
                "execution_score": 86.0,
                "signal_strength_score": 72.0,
                "quality_bonus_score": 14.0,
                "risk_penalty_score": 0.0,
                "confidence_adjustment_score": 0.0,
                "triggered_strategy_ids": [
                    "buy_break_20__sell_close_atr",
                    "buy_two_day__sell_double_ma_5_60",
                ],
                "triggered_strategy_names": [
                    "20日向上突破买入 + ATR利润保护止盈",
                    "两连涨动量买入 + 5/60双均线死叉卖出",
                ],
                "quality_summary": "放行：趋势完整，量价配合正常。",
                "quality_reasons": [
                    {
                        "rule_code": "trend_integrity",
                        "rule_title": "趋势完整度",
                        "decision_effect": "boost",
                        "score_delta": 14.0,
                        "severity": "info",
                        "message": "价格仍处在短中期趋势之上，趋势结构保持完整。",
                    }
                ],
                "risk_flags": [],
                "blocked_from_main_list": False,
            },
            {
                "stock_code": "000002.SZ",
                "final_action": "观察",
                "quality_status": "watch",
                "execution_score": 68.0,
                "signal_strength_score": 69.0,
                "quality_bonus_score": 0.0,
                "risk_penalty_score": 1.0,
                "confidence_adjustment_score": 0.0,
                "triggered_strategy_ids": ["buy_two_day__sell_double_ma_5_60"],
                "triggered_strategy_names": ["两连涨动量买入 + 5/60双均线死叉卖出"],
                "quality_summary": "观察：短期涨速偏快，建议等回踩或二次确认。",
                "quality_reasons": [
                    {
                        "rule_code": "extended_breakout",
                        "rule_title": "追高风险",
                        "decision_effect": "watch",
                        "score_delta": -8.0,
                        "severity": "warning",
                        "message": "短期涨速偏快，建议等回踩或二次确认。",
                    }
                ],
                "risk_flags": ["extended_breakout"],
                "blocked_from_main_list": False,
            },
            {
                "stock_code": "000003.SZ",
                "final_action": "买入",
                "quality_status": "blocked",
                "execution_score": 41.0,
                "signal_strength_score": 56.0,
                "quality_bonus_score": 0.0,
                "risk_penalty_score": 15.0,
                "confidence_adjustment_score": 0.0,
                "triggered_strategy_ids": ["buy_break_20__sell_close_atr"],
                "triggered_strategy_names": ["20日向上突破买入 + ATR利润保护止盈"],
                "quality_summary": "拦截：成交量失真且波动过大，暂不进入正式推荐。",
                "quality_reasons": [
                    {
                        "rule_code": "volume_distortion",
                        "rule_title": "成交量失真",
                        "decision_effect": "block",
                        "score_delta": -15.0,
                        "severity": "danger",
                        "message": "量能异常，暂不进入正式推荐。",
                    }
                ],
                "risk_flags": ["volume_distortion"],
                "blocked_from_main_list": True,
            },
        ],
    )


def _sample_strategy_catalog() -> list[dict[str, object]]:
    return [
        {
            "strategy_id": "buy_break_20__sell_close_atr",
            "strategy_name": "20日向上突破买入 + ATR利润保护止盈",
            "buy_rule_text": "收盘创20日新高，次日买入。",
            "sell_rule_text": "从阶段高点回撤超过设定ATR阈值时次日止盈卖出。",
            "priority_weight": 0.97,
        },
        {
            "strategy_id": "buy_two_day__sell_double_ma_5_60",
            "strategy_name": "两连涨动量买入 + 5/60双均线死叉卖出",
            "buy_rule_text": "昨天上涨、今天继续上涨且涨幅更强，次日买入。",
            "sell_rule_text": "5日均线下穿60日均线形成死叉，次日卖出。",
            "priority_weight": 1.0,
        },
    ]


def _patch_web_dependencies(
    monkeypatch,
    db_path: Path,
    *,
    stale_market: bool = True,
) -> None:
    from types import SimpleNamespace
    import app.web.routes as routes
    market_db_path = db_path.parent / "market.db"
    _seed_market_db(
        market_db_path,
        latest_trade_date="20260313" if stale_market else "20260316",
        expected_trade_date="20260316",
    )

    monkeypatch.setattr(
        routes,
        "load_settings",
        lambda: SimpleNamespace(
            app_db_path=str(db_path),
            market_db_path=str(market_db_path),
            market_update_time="07:40",
            strategy_scan_time="07:50",
            daily_push_time="08:00",
        ),
    )
    monkeypatch.setattr(
        routes,
        "load_strategy_catalog",
        lambda: _sample_strategy_catalog(),
        raising=False,
    )

def _prepare_dashboard_app(
    tmp_path: Path,
    monkeypatch,
    *,
    push_status: str = "pushed",
    stale_market: bool = False,
    seed_recommendations: bool = True,
) -> Path:
    from app.db.init_db import init_db

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(
        db_path,
        push_status=push_status,
        seed_recommendations=seed_recommendations,
    )
    _patch_web_dependencies(
        monkeypatch,
        db_path,
        stale_market=stale_market,
    )
    return db_path


def _seed_strategy_management_state(db_path: Path) -> dict[str, int]:
    from engine.strategy_evaluation_store import StrategyEvaluationStore

    store = StrategyEvaluationStore(db_path)
    run_id = store.create_run(
        run_date="20260316",
        window_start="20250918",
        window_end="20260316",
        status="ready",
        is_success=True,
        summary_text="建议换入 1 条策略，换出 1 条策略",
    )
    store.save_results(
        run_id,
        [
            {
                "strategy_id": "buy_break_20__sell_close_atr",
                "strategy_name": "20日向上突破买入 + ATR利润保护止盈",
                "return_pct": 0.186,
                "win_rate": 0.64,
                "max_drawdown_pct": 0.052,
                "trade_count": 9,
                "avg_holding_days": 7.5,
                "avg_trade_return_pct": 0.031,
                "confidence_score": 0.82,
                "composite_score": 0.91,
                "rank_no": 1,
                "rank_delta": 2,
                "warning_flags": [],
                "eligible_for_top10": True,
            },
            {
                "strategy_id": "buy_two_day__sell_double_ma_5_60",
                "strategy_name": "两连涨动量买入 + 5/60双均线死叉卖出",
                "return_pct": 0.071,
                "win_rate": 0.48,
                "max_drawdown_pct": 0.118,
                "trade_count": 4,
                "avg_holding_days": 5.0,
                "avg_trade_return_pct": 0.015,
                "confidence_score": 0.36,
                "composite_score": 0.55,
                "rank_no": 2,
                "rank_delta": -1,
                "warning_flags": ["low_sample"],
                "eligible_for_top10": False,
            },
        ],
    )
    snapshot_id = store.save_snapshot(
        run_id,
        active_top10=["buy_two_day__sell_double_ma_5_60"],
        candidate_top10=["buy_break_20__sell_close_atr"],
        keep_list=[],
        add_list=["buy_break_20__sell_close_atr"],
        drop_list=["buy_two_day__sell_double_ma_5_60"],
        summary_text="建议用 20 日突破替换两连涨动量。",
    )
    store.confirm_snapshot(
        snapshot_id,
        effective_top10=["buy_break_20__sell_close_atr"],
        decision_note="人工确认切换到突破策略",
        confirmed_at="2026-03-16T18:00:00Z",
    )
    return {"run_id": run_id, "snapshot_id": snapshot_id}


def test_dashboard_page_renders_execution_hero_and_top_actions(tmp_path: Path, monkeypatch):
    from app.main import create_app

    _prepare_dashboard_app(tmp_path, monkeypatch)
    response = get(create_app(), "/")

    assert response.status_code == 200
    assert "今日盘前执行台" in response.text
    assert "跳到今日先处理" in response.text
    assert "今日先处理" in response.text
    assert "平安银行" in response.text
    assert "同时命中 2 条策略" in response.text
    assert "今日运行摘要" in response.text


def test_dashboard_page_shows_quality_gated_sections(tmp_path: Path, monkeypatch):
    from app.main import create_app

    _prepare_dashboard_app(tmp_path, monkeypatch)
    response = get(create_app(), "/")

    assert response.status_code == 200
    assert "今日正式推荐" in response.text
    assert "今日观察池" in response.text
    assert "被拦截摘要" in response.text
    assert "放行：趋势完整，量价配合正常。" in response.text
    assert "观察：短期涨速偏快，建议等回踩或二次确认。" in response.text
    assert "成交量失真" in response.text
    assert "招商银行" in response.text


def test_dashboard_page_keeps_recommendations_when_push_is_pending(tmp_path: Path, monkeypatch):
    from app.main import create_app

    _prepare_dashboard_app(tmp_path, monkeypatch, push_status="partial")
    response = get(create_app(), "/")

    assert response.status_code == 200
    assert "结果已生成，推送未完成" in response.text
    assert "今日先处理" in response.text
    assert "平安银行" in response.text


def test_dashboard_page_hides_recommendation_cards_when_blocked(tmp_path: Path, monkeypatch):
    from app.main import create_app

    _prepare_dashboard_app(tmp_path, monkeypatch, stale_market=True)
    response = get(create_app(), "/")

    assert response.status_code == 200
    assert "数据异常，今日阻断" in response.text
    assert "今日先处理" not in response.text
    assert "平安银行" not in response.text


def test_dashboard_page_shows_empty_state_when_no_recommendations_exist(tmp_path: Path, monkeypatch):
    from app.main import create_app

    _prepare_dashboard_app(tmp_path, monkeypatch, seed_recommendations=False)
    response = get(create_app(), "/")

    assert response.status_code == 200
    assert "暂无数据" in response.text
    assert "查看运行控制台" in response.text
    assert "今日先处理" not in response.text


def test_stock_detail_page_shows_strategy_comparison_and_chart_explanations(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(create_app(), "/stocks/000001.SZ")
    assert response.status_code == 200
    assert "决策总览" in response.text
    assert "策略对比榜" in response.text
    assert "20日向上突破买入 + ATR利润保护止盈" in response.text
    assert "两连涨动量买入 + 5/60双均线死叉卖出" in response.text
    assert "今日未出信号" in response.text
    assert "收盘创20日新高，次日买入。" in response.text
    assert "5日均线下穿60日均线形成死叉，次日卖出。" in response.text
    assert "图表解读" in response.text
    assert "最新收盘 10.90，高于 MA20 10.30 与 MA60 9.90" in response.text
    assert "关联回顾" in response.text
    assert "较早一期测试原因" in response.text


def test_stock_detail_page_shows_quality_decision_and_rule_hits(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(create_app(), "/stocks/000001.SZ")

    assert response.status_code == 200
    assert "执行判断" in response.text
    assert "放行：趋势完整，量价配合正常。" in response.text
    assert "质量规则命中" in response.text
    assert "趋势完整度" in response.text
    assert "执行优先分" in response.text


def test_history_page_shows_snapshots_status_and_strategy_summary(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    history_response = get(create_app(), "/history")
    assert history_response.status_code == 200
    assert "历史推荐" in history_response.text
    assert "1d" in history_response.text
    assert "3d" in history_response.text
    assert "已平仓" in history_response.text
    assert "20日向上突破买入 + ATR利润保护止盈" in history_response.text


def test_history_page_shows_quality_status_execution_score_and_summary(
    tmp_path: Path, monkeypatch
):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(create_app(), "/history")

    assert response.status_code == 200
    assert "质量分层" in response.text
    assert "放行" in response.text
    assert "观察" in response.text
    assert "执行优先分" in response.text
    assert "放行：趋势完整，量价配合正常。" in response.text
    assert "观察：短期涨速偏快，建议等回踩或二次确认。" in response.text


def test_history_page_shows_overview_cards_and_window_metrics(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(create_app(), "/history")

    assert response.status_code == 200
    assert "跟踪中数量" in response.text
    assert "已平仓数量" in response.text
    assert "待补算数量" in response.text
    assert "观察窗表现" in response.text
    assert "待复盘数量" in response.text


def test_reviews_page_shows_structured_closeout_metrics(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    review_response = get(create_app(), "/reviews")
    assert review_response.status_code == 200
    assert "平仓复盘" in review_response.text
    assert "持有天数" in review_response.text
    assert "12.36%" in review_response.text
    assert "-4.20%" in review_response.text
    assert "20日突破 + 两连涨动量" in review_response.text
    assert "达到止盈阈值后回撤离场" in review_response.text


def test_reviews_page_shows_opening_quality_context(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(create_app(), "/reviews")

    assert response.status_code == 200
    assert "开仓当日质量判断" in response.text
    assert "放行：趋势完整，量价配合正常。" in response.text
    assert "趋势完整度" in response.text
    assert "执行优先分" in response.text


def test_stock_detail_page_shows_lifecycle_summary(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(create_app(), "/stocks/000001.SZ")

    assert response.status_code == 200
    assert "推荐后表现" in response.text
    assert "当前状态" in response.text
    assert "最大回撤" in response.text
    assert "历史同票记录" in response.text


def test_reviews_page_shows_review_overview_cards(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(create_app(), "/reviews")

    assert response.status_code == 200
    assert "复盘概览" in response.text
    assert "成功笔数" in response.text
    assert "平均收益" in response.text


def test_ops_page_renders_runtime_console(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(create_app(), "/ops")

    assert response.status_code == 200
    assert "运行控制台" in response.text
    assert "今日任务状态" in response.text
    assert "数据与产出快照" in response.text
    assert "手动操作" in response.text
    assert "已推送到飞书" in response.text
    assert "market_data_update" in response.text
    assert "运行诊断" in response.text
    assert "先修复更新问题并重跑行情更新" in response.text
    assert "阻塞阶段" in response.text


def test_strategy_evaluations_page_renders_candidate_top10_overview(
    tmp_path: Path, monkeypatch
):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _seed_strategy_management_state(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(create_app(), "/strategy-evaluations")

    assert response.status_code == 200
    assert "策略评估总览" in response.text
    assert "本周候选 Top10" in response.text
    assert "建议保留 0 条，换入 1 条，换出 1 条" in response.text
    assert "20日向上突破买入 + ATR利润保护止盈" in response.text


def test_strategy_evaluation_detail_page_shows_rules_and_metrics(
    tmp_path: Path, monkeypatch
):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    ids = _seed_strategy_management_state(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(
        create_app(),
        f"/strategy-evaluations/{ids['run_id']}?strategy_id=buy_break_20__sell_close_atr",
    )

    assert response.status_code == 200
    assert "策略详情" in response.text
    assert "20日向上突破买入 + ATR利润保护止盈" in response.text
    assert "收盘创20日新高，次日买入。" in response.text
    assert "当前第 1 名，较上周上升 2 名" in response.text
    assert "交易次数" in response.text


def test_strategy_top10_decision_page_shows_keep_add_drop_sections(
    tmp_path: Path, monkeypatch
):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_strategy_management_state(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(create_app(), "/strategy-top10/decisions/1")

    assert response.status_code == 200
    assert "Top10 调整确认" in response.text
    assert "建议换入" in response.text
    assert "建议换出" in response.text
    assert "人工确认后生效" in response.text


def test_strategy_top10_history_page_shows_followup_windows(
    tmp_path: Path, monkeypatch
):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_strategy_management_state(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    response = get(create_app(), "/strategy-top10/history")

    assert response.status_code == 200
    assert "策略调整历史" in response.text
    assert "1周" in response.text
    assert "4周" in response.text
    assert "8周" in response.text
    assert "人工确认切换到突破策略" in response.text


def test_dashboard_route_avoids_lifecycle_and_template_deprecations(tmp_path: Path, monkeypatch):
    from app.db.init_db import init_db
    from app.main import create_app

    db_path = tmp_path / "app.db"
    init_db(db_path)
    _seed_app_db(db_path)
    _patch_web_dependencies(monkeypatch, db_path)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", DeprecationWarning)
        response = get(create_app(), "/")

    messages = "\n".join(str(item.message) for item in caught if issubclass(item.category, DeprecationWarning))

    assert response.status_code == 200
    assert "on_event is deprecated" not in messages
    assert "TemplateResponse" not in messages
    assert "app shortcut" not in messages
