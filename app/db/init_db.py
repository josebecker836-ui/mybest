from __future__ import annotations

import sqlite3
from pathlib import Path

from app.db.base import make_engine
from app.db.models import Base


RECOMMENDATION_REVIEW_COLUMNS: dict[str, str] = {
    "open_trade_date": "TEXT DEFAULT ''",
    "close_trade_date": "TEXT DEFAULT ''",
    "holding_days": "INTEGER DEFAULT 0",
    "return_pct": "REAL DEFAULT 0",
    "open_action": "TEXT DEFAULT ''",
    "close_action": "TEXT DEFAULT ''",
    "strategy_bundle": "TEXT DEFAULT ''",
    "close_reason": "TEXT DEFAULT ''",
    "max_drawdown_pct": "REAL DEFAULT 0",
    "max_runup_pct": "REAL DEFAULT 0",
}

PUSH_BATCH_COLUMNS: dict[str, str] = {
    "message_kind": "TEXT NOT NULL DEFAULT 'detail'",
}

STRATEGY_EVALUATION_RUN_COLUMNS: dict[str, str] = {
    "is_success": "INTEGER DEFAULT 0",
    "failure_reason": "TEXT DEFAULT ''",
    "summary_text": "TEXT DEFAULT ''",
}

STRATEGY_EVALUATION_RESULT_COLUMNS: dict[str, str] = {
    "return_pct": "REAL DEFAULT 0",
    "win_rate": "REAL DEFAULT 0",
    "max_drawdown_pct": "REAL DEFAULT 0",
    "trade_count": "INTEGER DEFAULT 0",
    "avg_holding_days": "REAL DEFAULT 0",
    "avg_trade_return_pct": "REAL DEFAULT 0",
    "confidence_score": "REAL DEFAULT 0",
    "composite_score": "REAL DEFAULT 0",
    "rank_no": "INTEGER DEFAULT 0",
    "rank_delta": "INTEGER DEFAULT 0",
    "warning_flags": "TEXT DEFAULT ''",
    "eligible_for_top10": "INTEGER DEFAULT 1",
}

STRATEGY_TOP10_SNAPSHOT_COLUMNS: dict[str, str] = {
    "summary_text": "TEXT DEFAULT ''",
}

STRATEGY_TOP10_DECISION_COLUMNS: dict[str, str] = {
    "decision_status": "TEXT DEFAULT 'pending'",
    "confirmed_at": "TEXT DEFAULT ''",
    "effective_top10_json": "TEXT DEFAULT ''",
    "decision_note": "TEXT DEFAULT ''",
}

DAILY_MERGED_RECOMMENDATION_QUALITY_COLUMNS: dict[str, str] = {
    "quality_status": "TEXT DEFAULT 'watch'",
    "execution_score": "REAL DEFAULT 0",
    "quality_summary": "TEXT DEFAULT ''",
    "quality_reasons_json": "TEXT DEFAULT ''",
    "risk_flags_json": "TEXT DEFAULT ''",
    "score_components_json": "TEXT DEFAULT ''",
    "is_watch_only": "INTEGER DEFAULT 0",
    "is_blocked": "INTEGER DEFAULT 0",
}


def _upgrade_table_columns(
    db_path: Path, table_name: str, expected_columns: dict[str, str]
) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        existing_tables = {
            row[0]
            for row in conn.execute(
                "select name from sqlite_master where type='table'"
            ).fetchall()
        }
        if table_name not in existing_tables:
            return
        existing_columns = {
            row[1] for row in conn.execute(f"pragma table_info({table_name})").fetchall()
        }
        for column_name, column_sql in expected_columns.items():
            if column_name in existing_columns:
                continue
            conn.execute(f"alter table {table_name} add column {column_name} {column_sql}")
        conn.commit()
    finally:
        conn.close()


def _upgrade_recommendation_reviews_table(db_path: Path) -> None:
    _upgrade_table_columns(db_path, "recommendation_reviews", RECOMMENDATION_REVIEW_COLUMNS)


def _upgrade_push_batches_table(db_path: Path) -> None:
    _upgrade_table_columns(db_path, "push_batches", PUSH_BATCH_COLUMNS)


def _upgrade_strategy_evaluation_tables(db_path: Path) -> None:
    _upgrade_table_columns(
        db_path, "strategy_evaluation_runs", STRATEGY_EVALUATION_RUN_COLUMNS
    )
    _upgrade_table_columns(
        db_path, "strategy_evaluation_results", STRATEGY_EVALUATION_RESULT_COLUMNS
    )
    _upgrade_table_columns(
        db_path, "strategy_top10_snapshots", STRATEGY_TOP10_SNAPSHOT_COLUMNS
    )
    _upgrade_table_columns(
        db_path, "strategy_top10_decisions", STRATEGY_TOP10_DECISION_COLUMNS
    )


def _upgrade_daily_merged_recommendations_table(db_path: Path) -> None:
    _upgrade_table_columns(
        db_path,
        "daily_merged_recommendations",
        DAILY_MERGED_RECOMMENDATION_QUALITY_COLUMNS,
    )


def init_db(db_path: str | Path) -> Path:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = make_engine(str(db_path))
    Base.metadata.create_all(engine)
    _upgrade_daily_merged_recommendations_table(db_path)
    _upgrade_recommendation_reviews_table(db_path)
    _upgrade_push_batches_table(db_path)
    _upgrade_strategy_evaluation_tables(db_path)
    return db_path


def read_table_names(db_path: str | Path) -> list[str]:
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        rows = cur.execute(
            "select name from sqlite_master where type='table' order by name"
        ).fetchall()
        return [row[0] for row in rows]
    finally:
        conn.close()
