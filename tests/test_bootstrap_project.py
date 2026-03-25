from __future__ import annotations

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


def test_init_db_creates_business_tables(tmp_path: Path):
    from app.db.init_db import init_db, read_table_names

    db_path = tmp_path / "app_state.db"
    init_db(db_path)
    names = sorted(read_table_names(db_path))
    assert "daily_merged_recommendations" in names
    assert "recommendation_reviews" in names


def test_init_db_creates_news_radar_tables(tmp_path: Path):
    from app.db.init_db import init_db, read_table_names

    db_path = tmp_path / "app_state.db"
    init_db(db_path)
    names = set(read_table_names(db_path))

    assert "news_items" in names
    assert "news_clusters" in names
    assert "news_push_events" in names
