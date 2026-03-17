from __future__ import annotations

import importlib
import sys
from pathlib import Path

from tests_support import get


def test_load_settings_targets_project_root_dotenv(monkeypatch):
    import config.settings as settings_module

    project_root = Path(settings_module.__file__).resolve().parents[1]
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    monkeypatch.setattr(
        settings_module,
        "load_dotenv",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )

    settings_module.load_settings()

    assert calls == [((project_root / ".env",), {"override": False})]


def test_load_settings_resolves_relative_paths_from_project_root(monkeypatch, tmp_path: Path):
    import config.settings as settings_module

    project_root = Path(settings_module.__file__).resolve().parents[1]
    outside_root = tmp_path / "outside"
    outside_root.mkdir()
    monkeypatch.chdir(outside_root)
    monkeypatch.setenv("APP_DB_PATH", "data/app/app_state.db")
    monkeypatch.setenv("MARKET_DB_PATH", "data/market/local_stock_data.db")
    monkeypatch.setenv("CHART_STORAGE_DIR", "storage/charts")
    monkeypatch.setenv("REPORT_STORAGE_DIR", "storage/reports")

    settings = settings_module.load_settings()

    assert Path(settings.app_db_path) == project_root / "data" / "app" / "app_state.db"
    assert Path(settings.market_db_path) == project_root / "data" / "market" / "local_stock_data.db"
    assert Path(settings.chart_storage_dir) == project_root / "storage" / "charts"
    assert Path(settings.report_storage_dir) == project_root / "storage" / "reports"


def test_create_app_renders_dashboard_outside_project_root(tmp_path: Path, monkeypatch):
    outside_root = tmp_path / "outside"
    outside_root.mkdir()
    runtime_root = tmp_path / "runtime"
    db_path = runtime_root / "data" / "app" / "app_state.db"

    monkeypatch.chdir(outside_root)
    monkeypatch.setenv("APP_DB_PATH", str(db_path))

    for module_name in ["app.web.routes", "app.main"]:
        sys.modules.pop(module_name, None)

    main_module = importlib.import_module("app.main")

    response = get(main_module.create_app(), "/")

    assert response.status_code == 200
    assert "今日推荐" in response.text
    assert db_path.exists()


def test_load_settings_supports_split_daily_job_times(monkeypatch):
    import config.settings as settings_module

    monkeypatch.setenv("MARKET_UPDATE_TIME", "07:40")
    monkeypatch.setenv("STRATEGY_SCAN_TIME", "07:50")
    monkeypatch.setenv("DAILY_PUSH_TIME", "08:00")

    settings = settings_module.load_settings()

    assert settings.market_update_time == "07:40"
    assert settings.strategy_scan_time == "07:50"
    assert settings.daily_push_time == "08:00"
