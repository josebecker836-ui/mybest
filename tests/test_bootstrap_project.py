from __future__ import annotations

import sqlite3
from pathlib import Path


def test_bootstrap_creates_expected_directories(tmp_path: Path):
    from scripts.bootstrap_project import bootstrap_project

    project_root = tmp_path / "a_share_daily_recommendation_web"
    bootstrap_project(project_root=project_root)

    assert (project_root / "data" / "market").exists()
    assert (project_root / "data" / "app").exists()
    assert (project_root / "storage" / "charts").exists()
    assert (project_root / "scripts").exists()


def test_bootstrap_copies_update_script_and_market_db(tmp_path: Path):
    from scripts.bootstrap_project import bootstrap_project

    source_root = tmp_path / "legacy"
    source_root.mkdir()
    source_script = source_root / "update_data_60days.py"
    source_db = source_root / "local_stock_data.db"
    source_script.write_text("print('ok')\n", encoding="utf-8")
    source_db.write_bytes(b"fake-db")

    project_root = tmp_path / "a_share_daily_recommendation_web"
    bootstrap_project(
        project_root=project_root,
        update_script_source=source_script,
        market_db_source=source_db,
    )

    copied_script = project_root / "integrations" / "market_data" / "copied_update_data.py"
    copied_db = project_root / "data" / "market" / "local_stock_data.db"
    assert copied_script.exists()
    assert copied_script.read_text(encoding="utf-8") == "print('ok')\n"
    assert copied_db.exists()
    assert copied_db.read_bytes() == b"fake-db"


def test_bootstrap_optionally_copies_market_config(tmp_path: Path):
    from scripts.bootstrap_project import bootstrap_project

    source_root = tmp_path / "legacy"
    source_root.mkdir()
    source_script = source_root / "update_data_60days.py"
    source_db = source_root / "local_stock_data.db"
    source_config = source_root / "config.json"
    source_script.write_text("print('ok')\n", encoding="utf-8")
    source_db.write_bytes(b"fake-db")
    source_config.write_text('{"tushare_token": "abc"}\n', encoding="utf-8")

    project_root = tmp_path / "a_share_daily_recommendation_web"
    bootstrap_project(
        project_root=project_root,
        update_script_source=source_script,
        market_db_source=source_db,
        market_config_source=source_config,
    )

    copied_config = project_root / "data" / "market" / "config.json"
    assert copied_config.exists()
    assert copied_config.read_text(encoding="utf-8") == '{"tushare_token": "abc"}\n'


def test_init_db_creates_business_tables(tmp_path: Path):
    from app.db.init_db import init_db, read_table_names

    db_path = tmp_path / "app_state.db"
    init_db(db_path)
    names = sorted(read_table_names(db_path))
    assert "daily_merged_recommendations" in names
    assert "recommendation_reviews" in names


def test_init_db_creates_strategy_evaluation_tables(tmp_path: Path):
    from app.db.init_db import init_db, read_table_names

    db_path = tmp_path / "app_state.db"
    init_db(db_path)

    names = set(read_table_names(db_path))

    assert {
        "strategy_evaluation_runs",
        "strategy_evaluation_results",
        "strategy_top10_snapshots",
        "strategy_top10_decisions",
    }.issubset(names)


def test_init_db_creates_quality_tables_and_columns(tmp_path: Path):
    from app.db.init_db import init_db, read_table_names

    db_path = init_db(tmp_path / "app_state.db")
    names = set(read_table_names(db_path))
    assert {
        "recommendation_quality_audits",
        "quality_rule_outcomes",
    }.issubset(names)

    conn = sqlite3.connect(str(db_path))
    try:
        merged_columns = {
            row[1]
            for row in conn.execute("pragma table_info(daily_merged_recommendations)")
        }
    finally:
        conn.close()

    assert {
        "quality_status",
        "execution_score",
        "quality_summary",
        "risk_flags_json",
        "is_watch_only",
        "is_blocked",
    }.issubset(merged_columns)
