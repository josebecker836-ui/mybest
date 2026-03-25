from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest


def test_summary_send_log_records_sent_status(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository

    repo = NewsRadarRepository(tmp_path / "app.db")

    repo.record_summary_send(
        summary_type="pre_open",
        summary_date="2026-03-25",
        status="sent",
        event_count=2,
        red_count=1,
        important_count=1,
        payload_snapshot='{"title":"盘前命中摘要"}',
    )

    row = repo.get_summary_send("pre_open", "2026-03-25")

    assert row is not None
    assert row["status"] == "sent"
    assert row["event_count"] == 2
    assert row["red_count"] == 1
    assert row["important_count"] == 1


def test_summary_send_log_records_skipped_status(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository

    repo = NewsRadarRepository(tmp_path / "app.db")

    repo.record_summary_send(
        summary_type="pre_open",
        summary_date="2026-03-25",
        status="skipped",
        event_count=0,
    )

    row = repo.get_summary_send("pre_open", "2026-03-25")

    assert row is not None
    assert row["status"] == "skipped"
    assert row["event_count"] == 0


def test_summary_send_log_allows_retry_after_failed_run(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository

    repo = NewsRadarRepository(tmp_path / "app.db")

    repo.record_summary_send(
        summary_type="post_close",
        summary_date="2026-03-25",
        status="failed",
        error_message="timeout",
    )

    assert repo.summary_send_can_retry("post_close", "2026-03-25") is True


def test_summary_send_log_blocks_retry_after_successful_run(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository

    repo = NewsRadarRepository(tmp_path / "app.db")

    repo.record_summary_send(
        summary_type="post_close",
        summary_date="2026-03-25",
        status="sent",
    )

    assert repo.summary_send_can_retry("post_close", "2026-03-25") is False


def test_summary_send_log_retry_updates_failed_row(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository

    repo = NewsRadarRepository(tmp_path / "app.db")

    repo.record_summary_send(
        summary_type="post_close",
        summary_date="2026-03-25",
        status="failed",
        error_message="timeout",
    )
    repo.record_summary_send(
        summary_type="post_close",
        summary_date="2026-03-25",
        status="sent",
        event_count=2,
        red_count=1,
        important_count=1,
    )

    row = repo.get_summary_send("post_close", "2026-03-25")

    assert row is not None
    assert row["status"] == "sent"
    assert row["event_count"] == 2
    assert row["error_message"] == ""


def test_summary_send_log_retry_updates_skipped_row(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository

    repo = NewsRadarRepository(tmp_path / "app.db")

    repo.record_summary_send(
        summary_type="pre_open",
        summary_date="2026-03-25",
        status="skipped",
        event_count=0,
    )
    repo.record_summary_send(
        summary_type="pre_open",
        summary_date="2026-03-25",
        status="sent",
        event_count=1,
        important_count=1,
    )

    row = repo.get_summary_send("pre_open", "2026-03-25")

    assert row is not None
    assert row["status"] == "sent"
    assert row["event_count"] == 1
    assert row["important_count"] == 1


def test_summary_send_log_enforces_one_row_per_summary_type_and_date(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository

    repo = NewsRadarRepository(tmp_path / "app.db")

    repo.record_summary_send(
        summary_type="post_close",
        summary_date="2026-03-25",
        status="sent",
    )

    with pytest.raises(sqlite3.IntegrityError):
        repo.record_summary_send(
            summary_type="post_close",
            summary_date="2026-03-25",
            status="sent",
        )
