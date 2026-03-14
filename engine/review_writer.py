from __future__ import annotations

import sqlite3
from pathlib import Path


def write_review(
    app_db_path: str | Path,
    position_id: int,
    review_status: str,
    outcome_label: str,
    summary_text: str,
) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        conn.execute(
            """
            insert into recommendation_reviews
            (position_id, review_status, outcome_label, summary_text)
            values (?, ?, ?, ?)
            """,
            (position_id, review_status, outcome_label, summary_text),
        )
        conn.commit()
    finally:
        conn.close()
