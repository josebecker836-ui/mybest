from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel
from dotenv import load_dotenv


DEFAULT_MONTHLY_BUY_KINDS = ("month_trigger",)


class AppSettings(BaseModel):
    app_name: str = "A-Share Daily Recommendation Web"
    app_env: str = "dev"
    feishu_webhook: str = ""
    daily_push_time: str = "08:00"
    market_db_path: str = "data/market/local_stock_data.db"
    app_db_path: str = "data/app/app_state.db"
    chart_storage_dir: str = "storage/charts"
    report_storage_dir: str = "storage/reports"
    strategy_top_n: int = 20
    monthly_buy_kinds: tuple[str, ...] = DEFAULT_MONTHLY_BUY_KINDS


def _load_monthly_buy_kinds() -> tuple[str, ...]:
    raw_value = os.getenv("MONTHLY_BUY_KINDS", "")
    if not raw_value.strip():
        return DEFAULT_MONTHLY_BUY_KINDS
    values = tuple(item.strip() for item in raw_value.split(",") if item.strip())
    return values or DEFAULT_MONTHLY_BUY_KINDS


def load_settings() -> AppSettings:
    load_dotenv()
    return AppSettings(
        app_name=os.getenv("APP_NAME", "A-Share Daily Recommendation Web"),
        app_env=os.getenv("APP_ENV", "dev"),
        feishu_webhook=os.getenv("FEISHU_WEBHOOK", ""),
        daily_push_time=os.getenv("DAILY_PUSH_TIME", "08:00"),
        market_db_path=os.getenv("MARKET_DB_PATH", "data/market/local_stock_data.db"),
        app_db_path=os.getenv("APP_DB_PATH", "data/app/app_state.db"),
        chart_storage_dir=os.getenv("CHART_STORAGE_DIR", "storage/charts"),
        report_storage_dir=os.getenv("REPORT_STORAGE_DIR", "storage/reports"),
        strategy_top_n=int(os.getenv("STRATEGY_TOP_N", "20")),
        monthly_buy_kinds=_load_monthly_buy_kinds(),
    )


def resolve_path(project_root: str | Path, relative_path: str) -> Path:
    return Path(project_root) / relative_path
