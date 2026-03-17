from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _json_loads(value: str | None) -> Any:
    if not value:
        return []
    return json.loads(value)


class QualityAuditStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)

    def replace_trade_date_audits(
        self,
        *,
        trade_date: str,
        audits: list[dict[str, Any]],
    ) -> None:
        conn = sqlite3.connect(str(self._db_path))
        try:
            conn.execute(
                "delete from quality_rule_outcomes where trade_date = ?",
                (trade_date,),
            )
            conn.execute(
                "delete from recommendation_quality_audits where trade_date = ?",
                (trade_date,),
            )

            for audit in audits:
                normalized = _normalize_audit_payload(trade_date=trade_date, audit=audit)
                cur = conn.execute(
                    """
                    insert into recommendation_quality_audits
                    (
                        trade_date, stock_code, final_action, quality_status, execution_score,
                        signal_strength_score, quality_bonus_score, risk_penalty_score,
                        confidence_adjustment_score, triggered_strategy_ids_json,
                        triggered_strategy_names_json, quality_summary, quality_reasons_json,
                        risk_flags_json, blocked_from_main_list, created_at
                    )
                    values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        normalized["trade_date"],
                        normalized["stock_code"],
                        normalized["final_action"],
                        normalized["quality_status"],
                        normalized["execution_score"],
                        normalized["signal_strength_score"],
                        normalized["quality_bonus_score"],
                        normalized["risk_penalty_score"],
                        normalized["confidence_adjustment_score"],
                        _json_dumps(normalized["triggered_strategy_ids"]),
                        _json_dumps(normalized["triggered_strategy_names"]),
                        normalized["quality_summary"],
                        _json_dumps(normalized["quality_reasons"]),
                        _json_dumps(normalized["risk_flags"]),
                        int(normalized["blocked_from_main_list"]),
                        normalized["created_at"],
                    ),
                )
                audit_id = int(cur.lastrowid)
                for sort_order, outcome in enumerate(normalized["rule_outcomes"]):
                    conn.execute(
                        """
                        insert into quality_rule_outcomes
                        (
                            audit_id, trade_date, stock_code, rule_code, rule_title,
                            decision_effect, score_delta, severity, message, sort_order
                        )
                        values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            audit_id,
                            normalized["trade_date"],
                            normalized["stock_code"],
                            str(outcome.get("rule_code", "") or ""),
                            str(outcome.get("rule_title", "") or ""),
                            str(outcome.get("decision_effect", "") or ""),
                            float(outcome.get("score_delta", 0.0) or 0.0),
                            str(outcome.get("severity", "") or ""),
                            str(outcome.get("message", "") or ""),
                            int(outcome.get("sort_order", sort_order) or sort_order),
                        ),
                    )
            conn.commit()
        finally:
            conn.close()

    def load_audits_for_trade_date(self, trade_date: str) -> list[dict[str, Any]]:
        return self._load_audits(
            """
            select *
            from recommendation_quality_audits
            where trade_date = ?
            order by blocked_from_main_list asc, execution_score desc, id asc
            """,
            (trade_date,),
        )

    def load_latest_audit(self, stock_code: str) -> dict[str, Any] | None:
        rows = self._load_audits(
            """
            select *
            from recommendation_quality_audits
            where stock_code = ?
            order by trade_date desc, id desc
            limit 1
            """,
            (stock_code,),
        )
        if not rows:
            return None
        return rows[0]

    def load_opening_audit_for_position(
        self,
        *,
        stock_code: str,
        open_trade_date: str,
    ) -> dict[str, Any] | None:
        rows = self._load_audits(
            """
            select *
            from recommendation_quality_audits
            where stock_code = ? and trade_date = ?
            order by id desc
            limit 1
            """,
            (stock_code, open_trade_date),
        )
        if not rows:
            return None
        return rows[0]

    def _load_audits(
        self,
        query: str,
        params: tuple[Any, ...],
    ) -> list[dict[str, Any]]:
        conn = sqlite3.connect(str(self._db_path))
        try:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()
            if not rows:
                return []
            outcomes_by_audit = _load_rule_outcomes_for_audit_ids(
                conn,
                [int(row["id"]) for row in rows],
            )
            return [_build_audit_row(row, outcomes_by_audit) for row in rows]
        finally:
            conn.close()


def _normalize_audit_payload(
    *,
    trade_date: str,
    audit: dict[str, Any],
) -> dict[str, Any]:
    quality_reasons = audit.get("quality_reasons") or []
    rule_outcomes = audit.get("rule_outcomes") or quality_reasons
    return {
        "trade_date": trade_date,
        "stock_code": str(audit.get("stock_code", "") or ""),
        "final_action": str(audit.get("final_action", "") or ""),
        "quality_status": str(audit.get("quality_status", "watch") or "watch"),
        "execution_score": float(audit.get("execution_score", 0.0) or 0.0),
        "signal_strength_score": float(audit.get("signal_strength_score", 0.0) or 0.0),
        "quality_bonus_score": float(audit.get("quality_bonus_score", 0.0) or 0.0),
        "risk_penalty_score": float(audit.get("risk_penalty_score", 0.0) or 0.0),
        "confidence_adjustment_score": float(
            audit.get("confidence_adjustment_score", 0.0) or 0.0
        ),
        "triggered_strategy_ids": list(audit.get("triggered_strategy_ids") or []),
        "triggered_strategy_names": list(audit.get("triggered_strategy_names") or []),
        "quality_summary": str(audit.get("quality_summary", "") or ""),
        "quality_reasons": list(quality_reasons),
        "rule_outcomes": list(rule_outcomes),
        "risk_flags": list(audit.get("risk_flags") or []),
        "blocked_from_main_list": bool(audit.get("blocked_from_main_list", False)),
        "created_at": str(
            audit.get("created_at")
            or datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        ),
    }


def _load_rule_outcomes_for_audit_ids(
    conn: sqlite3.Connection,
    audit_ids: list[int],
) -> dict[int, list[dict[str, Any]]]:
    if not audit_ids:
        return {}
    placeholders = ",".join("?" for _ in audit_ids)
    rows = conn.execute(
        f"""
        select audit_id, rule_code, rule_title, decision_effect, score_delta, severity,
               message, sort_order
        from quality_rule_outcomes
        where audit_id in ({placeholders})
        order by audit_id asc, sort_order asc, id asc
        """,
        tuple(audit_ids),
    ).fetchall()
    grouped: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        audit_id = int(row["audit_id"])
        grouped.setdefault(audit_id, []).append(
            {
                "rule_code": str(row["rule_code"] or ""),
                "rule_title": str(row["rule_title"] or ""),
                "decision_effect": str(row["decision_effect"] or ""),
                "score_delta": float(row["score_delta"] or 0.0),
                "severity": str(row["severity"] or ""),
                "message": str(row["message"] or ""),
                "sort_order": int(row["sort_order"] or 0),
            }
        )
    return grouped


def _build_audit_row(
    row: sqlite3.Row,
    outcomes_by_audit: dict[int, list[dict[str, Any]]],
) -> dict[str, Any]:
    audit_id = int(row["id"])
    return {
        "id": audit_id,
        "trade_date": str(row["trade_date"] or ""),
        "stock_code": str(row["stock_code"] or ""),
        "final_action": str(row["final_action"] or ""),
        "quality_status": str(row["quality_status"] or "watch"),
        "execution_score": float(row["execution_score"] or 0.0),
        "signal_strength_score": float(row["signal_strength_score"] or 0.0),
        "quality_bonus_score": float(row["quality_bonus_score"] or 0.0),
        "risk_penalty_score": float(row["risk_penalty_score"] or 0.0),
        "confidence_adjustment_score": float(
            row["confidence_adjustment_score"] or 0.0
        ),
        "triggered_strategy_ids": list(_json_loads(row["triggered_strategy_ids_json"])),
        "triggered_strategy_names": list(
            _json_loads(row["triggered_strategy_names_json"])
        ),
        "quality_summary": str(row["quality_summary"] or ""),
        "quality_reasons": list(_json_loads(row["quality_reasons_json"])),
        "risk_flags": list(_json_loads(row["risk_flags_json"])),
        "blocked_from_main_list": bool(row["blocked_from_main_list"]),
        "created_at": str(row["created_at"] or ""),
        "rule_outcomes": outcomes_by_audit.get(audit_id, []),
    }
