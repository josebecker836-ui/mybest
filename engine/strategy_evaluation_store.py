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


class StrategyEvaluationStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)

    def create_run(
        self,
        *,
        run_date: str,
        window_start: str,
        window_end: str,
        status: str = "pending",
        is_success: bool = False,
        failure_reason: str = "",
        summary_text: str = "",
    ) -> int:
        conn = sqlite3.connect(str(self._db_path))
        try:
            cur = conn.execute(
                """
                insert into strategy_evaluation_runs
                (run_date, window_start, window_end, status, is_success, failure_reason, summary_text)
                values (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_date,
                    window_start,
                    window_end,
                    status,
                    int(is_success),
                    failure_reason,
                    summary_text,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()

    def save_results(self, run_id: int, results: list[dict[str, Any]]) -> None:
        conn = sqlite3.connect(str(self._db_path))
        try:
            conn.execute(
                "delete from strategy_evaluation_results where evaluation_run_id = ?",
                (run_id,),
            )
            for item in results:
                warning_flags = item.get("warning_flags", [])
                if isinstance(warning_flags, str):
                    warning_flags_json = warning_flags
                else:
                    warning_flags_json = _json_dumps(warning_flags)
                conn.execute(
                    """
                    insert into strategy_evaluation_results
                    (
                        evaluation_run_id, strategy_id, strategy_name, return_pct, win_rate,
                        max_drawdown_pct, trade_count, avg_holding_days, avg_trade_return_pct,
                        confidence_score, composite_score, rank_no, rank_delta, warning_flags,
                        eligible_for_top10
                    )
                    values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        item.get("strategy_id", ""),
                        item.get("strategy_name", ""),
                        float(item.get("return_pct", 0.0) or 0.0),
                        float(item.get("win_rate", 0.0) or 0.0),
                        float(item.get("max_drawdown_pct", 0.0) or 0.0),
                        int(item.get("trade_count", 0) or 0),
                        float(item.get("avg_holding_days", 0.0) or 0.0),
                        float(item.get("avg_trade_return_pct", 0.0) or 0.0),
                        float(item.get("confidence_score", 0.0) or 0.0),
                        float(item.get("composite_score", 0.0) or 0.0),
                        int(item.get("rank_no", 0) or 0),
                        int(item.get("rank_delta", 0) or 0),
                        warning_flags_json,
                        int(bool(item.get("eligible_for_top10", True))),
                    ),
                )
            conn.commit()
        finally:
            conn.close()

    def save_snapshot(
        self,
        run_id: int,
        *,
        active_top10: list[str],
        candidate_top10: list[str],
        keep_list: list[str],
        add_list: list[str],
        drop_list: list[str],
        summary_text: str,
    ) -> int:
        conn = sqlite3.connect(str(self._db_path))
        try:
            cur = conn.execute(
                """
                insert into strategy_top10_snapshots
                (
                    evaluation_run_id, active_top10_json, candidate_top10_json,
                    keep_list_json, add_list_json, drop_list_json, summary_text
                )
                values (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    _json_dumps(active_top10),
                    _json_dumps(candidate_top10),
                    _json_dumps(keep_list),
                    _json_dumps(add_list),
                    _json_dumps(drop_list),
                    summary_text,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()

    def confirm_snapshot(
        self,
        snapshot_id: int,
        *,
        effective_top10: list[str],
        decision_note: str = "",
        decision_status: str = "confirmed",
        confirmed_at: str | None = None,
    ) -> int:
        confirmed_at = confirmed_at or datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        conn = sqlite3.connect(str(self._db_path))
        try:
            existing = conn.execute(
                "select id from strategy_top10_decisions where snapshot_id = ?",
                (snapshot_id,),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    update strategy_top10_decisions
                    set decision_status = ?, confirmed_at = ?, effective_top10_json = ?, decision_note = ?
                    where snapshot_id = ?
                    """,
                    (
                        decision_status,
                        confirmed_at,
                        _json_dumps(effective_top10),
                        decision_note,
                        snapshot_id,
                    ),
                )
                conn.commit()
                return int(existing[0])
            cur = conn.execute(
                """
                insert into strategy_top10_decisions
                (snapshot_id, decision_status, confirmed_at, effective_top10_json, decision_note)
                values (?, ?, ?, ?, ?)
                """,
                (
                    snapshot_id,
                    decision_status,
                    confirmed_at,
                    _json_dumps(effective_top10),
                    decision_note,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()

    def load_latest_confirmed_top10(self) -> list[str]:
        conn = sqlite3.connect(str(self._db_path))
        try:
            row = conn.execute(
                """
                select effective_top10_json
                from strategy_top10_decisions
                where decision_status = 'confirmed'
                order by confirmed_at desc, id desc
                limit 1
                """
            ).fetchone()
            if row is None:
                return []
            return list(_json_loads(row[0]))
        finally:
            conn.close()

    def load_latest_snapshot(self) -> dict[str, Any] | None:
        conn = sqlite3.connect(str(self._db_path))
        try:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                """
                select id, evaluation_run_id, active_top10_json, candidate_top10_json,
                       keep_list_json, add_list_json, drop_list_json, summary_text
                from strategy_top10_snapshots
                order by id desc
                limit 1
                """
            ).fetchone()
            if row is None:
                return None
            return {
                "id": int(row["id"]),
                "evaluation_run_id": int(row["evaluation_run_id"]),
                "active_top10": list(_json_loads(row["active_top10_json"])),
                "candidate_top10": list(_json_loads(row["candidate_top10_json"])),
                "keep_list": list(_json_loads(row["keep_list_json"])),
                "add_list": list(_json_loads(row["add_list_json"])),
                "drop_list": list(_json_loads(row["drop_list_json"])),
                "summary_text": row["summary_text"] or "",
            }
        finally:
            conn.close()

    def load_run(self, run_id: int) -> dict[str, Any] | None:
        conn = sqlite3.connect(str(self._db_path))
        try:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                """
                select
                  id, run_date, window_start, window_end, status,
                  is_success, failure_reason, summary_text
                from strategy_evaluation_runs
                where id = ?
                """,
                (run_id,),
            ).fetchone()
            if row is None:
                return None
            return {
                "id": int(row["id"]),
                "run_date": str(row["run_date"] or ""),
                "window_start": str(row["window_start"] or ""),
                "window_end": str(row["window_end"] or ""),
                "status": str(row["status"] or ""),
                "is_success": bool(row["is_success"]),
                "failure_reason": str(row["failure_reason"] or ""),
                "summary_text": str(row["summary_text"] or ""),
            }
        finally:
            conn.close()

    def list_runs(self, limit: int = 12) -> list[dict[str, Any]]:
        conn = sqlite3.connect(str(self._db_path))
        try:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                select
                  id, run_date, window_start, window_end, status,
                  is_success, failure_reason, summary_text
                from strategy_evaluation_runs
                order by run_date desc, id desc
                limit ?
                """,
                (limit,),
            ).fetchall()
            return [
                {
                    "id": int(row["id"]),
                    "run_date": str(row["run_date"] or ""),
                    "window_start": str(row["window_start"] or ""),
                    "window_end": str(row["window_end"] or ""),
                    "status": str(row["status"] or ""),
                    "is_success": bool(row["is_success"]),
                    "failure_reason": str(row["failure_reason"] or ""),
                    "summary_text": str(row["summary_text"] or ""),
                }
                for row in rows
            ]
        finally:
            conn.close()

    def load_results(self, run_id: int) -> list[dict[str, Any]]:
        conn = sqlite3.connect(str(self._db_path))
        try:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                select
                  strategy_id, strategy_name, return_pct, win_rate,
                  max_drawdown_pct, trade_count, avg_holding_days,
                  avg_trade_return_pct, confidence_score, composite_score,
                  rank_no, rank_delta, warning_flags, eligible_for_top10
                from strategy_evaluation_results
                where evaluation_run_id = ?
                order by rank_no asc, id asc
                """,
                (run_id,),
            ).fetchall()
            return [
                {
                    "strategy_id": str(row["strategy_id"] or ""),
                    "strategy_name": str(row["strategy_name"] or ""),
                    "return_pct": float(row["return_pct"] or 0.0),
                    "win_rate": float(row["win_rate"] or 0.0),
                    "max_drawdown_pct": float(row["max_drawdown_pct"] or 0.0),
                    "trade_count": int(row["trade_count"] or 0),
                    "avg_holding_days": float(row["avg_holding_days"] or 0.0),
                    "avg_trade_return_pct": float(row["avg_trade_return_pct"] or 0.0),
                    "confidence_score": float(row["confidence_score"] or 0.0),
                    "composite_score": float(row["composite_score"] or 0.0),
                    "rank_no": int(row["rank_no"] or 0),
                    "rank_delta": int(row["rank_delta"] or 0),
                    "warning_flags": _json_loads(row["warning_flags"]),
                    "eligible_for_top10": bool(row["eligible_for_top10"]),
                }
                for row in rows
            ]
        finally:
            conn.close()

    def load_snapshot(self, snapshot_id: int) -> dict[str, Any] | None:
        conn = sqlite3.connect(str(self._db_path))
        try:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                """
                select id, evaluation_run_id, active_top10_json, candidate_top10_json,
                       keep_list_json, add_list_json, drop_list_json, summary_text
                from strategy_top10_snapshots
                where id = ?
                """,
                (snapshot_id,),
            ).fetchone()
            if row is None:
                return None
            return {
                "id": int(row["id"]),
                "evaluation_run_id": int(row["evaluation_run_id"]),
                "active_top10": list(_json_loads(row["active_top10_json"])),
                "candidate_top10": list(_json_loads(row["candidate_top10_json"])),
                "keep_list": list(_json_loads(row["keep_list_json"])),
                "add_list": list(_json_loads(row["add_list_json"])),
                "drop_list": list(_json_loads(row["drop_list_json"])),
                "summary_text": row["summary_text"] or "",
            }
        finally:
            conn.close()

    def load_snapshot_by_run(self, run_id: int) -> dict[str, Any] | None:
        conn = sqlite3.connect(str(self._db_path))
        try:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                """
                select id, evaluation_run_id, active_top10_json, candidate_top10_json,
                       keep_list_json, add_list_json, drop_list_json, summary_text
                from strategy_top10_snapshots
                where evaluation_run_id = ?
                order by id desc
                limit 1
                """,
                (run_id,),
            ).fetchone()
            if row is None:
                return None
            return {
                "id": int(row["id"]),
                "evaluation_run_id": int(row["evaluation_run_id"]),
                "active_top10": list(_json_loads(row["active_top10_json"])),
                "candidate_top10": list(_json_loads(row["candidate_top10_json"])),
                "keep_list": list(_json_loads(row["keep_list_json"])),
                "add_list": list(_json_loads(row["add_list_json"])),
                "drop_list": list(_json_loads(row["drop_list_json"])),
                "summary_text": row["summary_text"] or "",
            }
        finally:
            conn.close()

    def load_decision(self, snapshot_id: int) -> dict[str, Any] | None:
        conn = sqlite3.connect(str(self._db_path))
        try:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                """
                select id, snapshot_id, decision_status, confirmed_at, effective_top10_json, decision_note
                from strategy_top10_decisions
                where snapshot_id = ?
                order by id desc
                limit 1
                """,
                (snapshot_id,),
            ).fetchone()
            if row is None:
                return None
            return {
                "id": int(row["id"]),
                "snapshot_id": int(row["snapshot_id"]),
                "decision_status": str(row["decision_status"] or ""),
                "confirmed_at": str(row["confirmed_at"] or ""),
                "effective_top10": list(_json_loads(row["effective_top10_json"])),
                "decision_note": str(row["decision_note"] or ""),
            }
        finally:
            conn.close()

    def list_decisions(self, limit: int = 20) -> list[dict[str, Any]]:
        conn = sqlite3.connect(str(self._db_path))
        try:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                select
                  d.id as decision_id,
                  d.snapshot_id,
                  d.decision_status,
                  d.confirmed_at,
                  d.effective_top10_json,
                  d.decision_note,
                  s.evaluation_run_id,
                  s.active_top10_json,
                  s.candidate_top10_json,
                  s.keep_list_json,
                  s.add_list_json,
                  s.drop_list_json,
                  s.summary_text
                from strategy_top10_decisions d
                join strategy_top10_snapshots s
                  on s.id = d.snapshot_id
                order by d.confirmed_at desc, d.id desc
                limit ?
                """,
                (limit,),
            ).fetchall()
            return [
                {
                    "decision_id": int(row["decision_id"]),
                    "snapshot_id": int(row["snapshot_id"]),
                    "decision_status": str(row["decision_status"] or ""),
                    "confirmed_at": str(row["confirmed_at"] or ""),
                    "effective_top10": list(_json_loads(row["effective_top10_json"])),
                    "decision_note": str(row["decision_note"] or ""),
                    "evaluation_run_id": int(row["evaluation_run_id"]),
                    "active_top10": list(_json_loads(row["active_top10_json"])),
                    "candidate_top10": list(_json_loads(row["candidate_top10_json"])),
                    "keep_list": list(_json_loads(row["keep_list_json"])),
                    "add_list": list(_json_loads(row["add_list_json"])),
                    "drop_list": list(_json_loads(row["drop_list_json"])),
                    "summary_text": str(row["summary_text"] or ""),
                }
                for row in rows
            ]
        finally:
            conn.close()
