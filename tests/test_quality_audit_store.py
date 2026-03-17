from __future__ import annotations

from pathlib import Path


def test_replace_trade_date_audits_persists_rows_and_rule_outcomes(tmp_path: Path):
    from app.db.init_db import init_db
    from engine.quality_audit_store import QualityAuditStore

    db_path = init_db(tmp_path / "app_state.db")
    store = QualityAuditStore(db_path)

    store.replace_trade_date_audits(
        trade_date="20260317",
        audits=[
            {
                "stock_code": "000001.SZ",
                "final_action": "买入",
                "quality_status": "watch",
                "execution_score": 61.5,
                "quality_summary": "观察：涨速偏快。",
                "quality_reasons": [
                    {
                        "rule_code": "extended_breakout",
                        "rule_title": "追高风险",
                        "decision_effect": "downgrade",
                        "score_delta": -18.0,
                        "severity": "medium",
                        "message": "涨速偏快",
                    }
                ],
                "risk_flags": ["extended_breakout"],
                "triggered_strategy_ids": ["s1", "s2"],
                "triggered_strategy_names": ["策略一", "策略二"],
                "signal_strength_score": 48.0,
                "quality_bonus_score": 8.0,
                "risk_penalty_score": 18.0,
                "confidence_adjustment_score": 4.0,
                "blocked_from_main_list": False,
            }
        ],
    )

    rows = store.load_audits_for_trade_date("20260317")

    assert len(rows) == 1
    assert rows[0]["stock_code"] == "000001.SZ"
    assert rows[0]["quality_status"] == "watch"
    assert rows[0]["risk_flags"] == ["extended_breakout"]
    assert rows[0]["triggered_strategy_ids"] == ["s1", "s2"]
    assert rows[0]["rule_outcomes"][0]["rule_code"] == "extended_breakout"
    assert rows[0]["rule_outcomes"][0]["message"] == "涨速偏快"


def test_replace_trade_date_audits_overwrites_same_day_rows(tmp_path: Path):
    from app.db.init_db import init_db
    from engine.quality_audit_store import QualityAuditStore

    db_path = init_db(tmp_path / "app_state.db")
    store = QualityAuditStore(db_path)

    store.replace_trade_date_audits(
        trade_date="20260317",
        audits=[
            {
                "stock_code": "000001.SZ",
                "final_action": "买入",
                "quality_status": "watch",
                "quality_reasons": [{"rule_code": "r1", "message": "old"}],
            }
        ],
    )
    store.replace_trade_date_audits(
        trade_date="20260317",
        audits=[
            {
                "stock_code": "000002.SZ",
                "final_action": "卖出",
                "quality_status": "pass",
                "quality_reasons": [{"rule_code": "r2", "message": "new"}],
            }
        ],
    )

    rows = store.load_audits_for_trade_date("20260317")

    assert [row["stock_code"] for row in rows] == ["000002.SZ"]
    assert rows[0]["rule_outcomes"] == [
        {
            "rule_code": "r2",
            "rule_title": "",
            "decision_effect": "",
            "score_delta": 0.0,
            "severity": "",
            "message": "new",
            "sort_order": 0,
        }
    ]


def test_load_latest_and_opening_audit_return_decoded_payloads(tmp_path: Path):
    from app.db.init_db import init_db
    from engine.quality_audit_store import QualityAuditStore

    db_path = init_db(tmp_path / "app_state.db")
    store = QualityAuditStore(db_path)

    store.replace_trade_date_audits(
        trade_date="20260317",
        audits=[
            {
                "stock_code": "000001.SZ",
                "final_action": "买入",
                "quality_status": "pass",
                "execution_score": 82.0,
                "quality_reasons": [{"rule_code": "trend_integrity", "message": "趋势完好"}],
                "risk_flags": [],
            }
        ],
    )
    store.replace_trade_date_audits(
        trade_date="20260318",
        audits=[
            {
                "stock_code": "000001.SZ",
                "final_action": "持有",
                "quality_status": "watch",
                "execution_score": 58.0,
                "quality_reasons": [{"rule_code": "volume_distortion", "message": "量能偏离"}],
                "risk_flags": ["volume_distortion"],
            }
        ],
    )

    latest = store.load_latest_audit("000001.SZ")
    opening = store.load_opening_audit_for_position(
        stock_code="000001.SZ",
        open_trade_date="20260317",
    )

    assert latest is not None
    assert latest["trade_date"] == "20260318"
    assert latest["risk_flags"] == ["volume_distortion"]
    assert latest["rule_outcomes"][0]["rule_code"] == "volume_distortion"

    assert opening is not None
    assert opening["trade_date"] == "20260317"
    assert opening["quality_status"] == "pass"
    assert opening["rule_outcomes"][0]["message"] == "趋势完好"
