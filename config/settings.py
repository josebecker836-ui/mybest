from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class AppSettings(BaseModel):
    app_name: str = "A-Share Daily Recommendation Web"
    app_env: str = "dev"
    app_base_url: str = "http://localhost:8000"
    feishu_webhook: str = ""
    market_update_time: str = "07:40"
    strategy_scan_time: str = "07:50"
    daily_push_time: str = "08:00"
    strategy_evaluation_day: str = "sun"
    strategy_evaluation_time: str = "18:00"
    market_db_path: str = "data/market/local_stock_data.db"
    app_db_path: str = "data/app/app_state.db"
    chart_storage_dir: str = "storage/charts"
    report_storage_dir: str = "storage/reports"
    quality_min_pass_execution_score: float = 70.0
    quality_min_triggered_strategy_count_for_pass: int = 2
    quality_max_pass_weak_strategy_count: int = 0
    quality_watch_hot_return_3d: float = 0.06
    quality_blocked_hot_return_3d: float = 0.12
    quality_watch_volume_ratio_high: float = 2.5
    quality_blocked_volume_ratio_high: float = 4.0
    quality_watch_volume_ratio_low: float = 0.75
    quality_blocked_volume_ratio_low: float = 0.45
    quality_watch_conflicting_action_count: int = 1
    quality_blocked_conflicting_action_count: int = 2


def load_settings() -> AppSettings:
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    return AppSettings(
        app_name=os.getenv("APP_NAME", "A-Share Daily Recommendation Web"),
        app_env=os.getenv("APP_ENV", "dev"),
        app_base_url=os.getenv("APP_BASE_URL", "http://localhost:8000").rstrip("/"),
        feishu_webhook=os.getenv("FEISHU_WEBHOOK", ""),
        market_update_time=os.getenv("MARKET_UPDATE_TIME", "07:40"),
        strategy_scan_time=os.getenv("STRATEGY_SCAN_TIME", "07:50"),
        daily_push_time=os.getenv("DAILY_PUSH_TIME", "08:00"),
        strategy_evaluation_day=os.getenv("STRATEGY_EVALUATION_DAY", "sun"),
        strategy_evaluation_time=os.getenv("STRATEGY_EVALUATION_TIME", "18:00"),
        market_db_path=str(
            resolve_path(PROJECT_ROOT, os.getenv("MARKET_DB_PATH", "data/market/local_stock_data.db"))
        ),
        app_db_path=str(
            resolve_path(PROJECT_ROOT, os.getenv("APP_DB_PATH", "data/app/app_state.db"))
        ),
        chart_storage_dir=str(
            resolve_path(PROJECT_ROOT, os.getenv("CHART_STORAGE_DIR", "storage/charts"))
        ),
        report_storage_dir=str(
            resolve_path(PROJECT_ROOT, os.getenv("REPORT_STORAGE_DIR", "storage/reports"))
        ),
        quality_min_pass_execution_score=float(
            os.getenv("QUALITY_MIN_PASS_EXECUTION_SCORE", "70.0")
        ),
        quality_min_triggered_strategy_count_for_pass=int(
            os.getenv("QUALITY_MIN_TRIGGERED_STRATEGY_COUNT_FOR_PASS", "2")
        ),
        quality_max_pass_weak_strategy_count=int(
            os.getenv("QUALITY_MAX_PASS_WEAK_STRATEGY_COUNT", "0")
        ),
        quality_watch_hot_return_3d=float(
            os.getenv("QUALITY_WATCH_HOT_RETURN_3D", "0.06")
        ),
        quality_blocked_hot_return_3d=float(
            os.getenv("QUALITY_BLOCKED_HOT_RETURN_3D", "0.12")
        ),
        quality_watch_volume_ratio_high=float(
            os.getenv("QUALITY_WATCH_VOLUME_RATIO_HIGH", "2.5")
        ),
        quality_blocked_volume_ratio_high=float(
            os.getenv("QUALITY_BLOCKED_VOLUME_RATIO_HIGH", "4.0")
        ),
        quality_watch_volume_ratio_low=float(
            os.getenv("QUALITY_WATCH_VOLUME_RATIO_LOW", "0.75")
        ),
        quality_blocked_volume_ratio_low=float(
            os.getenv("QUALITY_BLOCKED_VOLUME_RATIO_LOW", "0.45")
        ),
        quality_watch_conflicting_action_count=int(
            os.getenv("QUALITY_WATCH_CONFLICTING_ACTION_COUNT", "1")
        ),
        quality_blocked_conflicting_action_count=int(
            os.getenv("QUALITY_BLOCKED_CONFLICTING_ACTION_COUNT", "2")
        ),
    )


def resolve_path(project_root: str | Path, relative_path: str) -> Path:
    candidate = Path(relative_path)
    if candidate.is_absolute():
        return candidate
    return Path(project_root) / candidate
