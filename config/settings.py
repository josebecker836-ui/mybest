from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel
from dotenv import load_dotenv


DEFAULT_MONTHLY_BUY_KINDS = ("month_trigger",)
DEFAULT_TUSHARE_NEWS_CHANNELS = ("cls", "yicai", "wallstreetcn", "eastmoney", "10jqka", "sina")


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
    news_radar_enabled: bool = True
    news_radar_poll_interval_minutes: int = 3
    news_radar_push_cooldown_minutes: int = 30
    news_radar_source_catalog_path: str = "config/news_source_catalog.json"
    news_radar_http_timeout_seconds: int = 8
    news_radar_cluster_similarity_threshold: float = 0.72
    news_summary_pre_open_time: str = "08:30"
    news_summary_post_close_time: str = "15:30"
    news_summary_feishu_webhook: str = ""
    tushare_token: str = ""
    tushare_news_enabled: bool = True
    tushare_news_channels: tuple[str, ...] = DEFAULT_TUSHARE_NEWS_CHANNELS


def _load_csv_tuple(env_name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw_value = os.getenv(env_name, "")
    if not raw_value.strip():
        return default
    values = tuple(item.strip() for item in raw_value.split(",") if item.strip())
    return values or default


def _load_monthly_buy_kinds() -> tuple[str, ...]:
    return _load_csv_tuple("MONTHLY_BUY_KINDS", DEFAULT_MONTHLY_BUY_KINDS)


def _load_bool(env_name: str, default: bool) -> bool:
    raw_value = os.getenv(env_name)
    if raw_value is None:
        return default
    return raw_value.strip().lower() in {"1", "true", "yes", "on"}


def load_settings() -> AppSettings:
    load_dotenv()
    news_summary_feishu_webhook = (
        os.getenv("NEWS_SUMMARY_FEISHU_WEBHOOK", "").strip()
        or os.getenv("FEISHU_WEBHOOK", "").strip()
    )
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
        news_radar_enabled=_load_bool("NEWS_RADAR_ENABLED", True),
        news_radar_poll_interval_minutes=int(os.getenv("NEWS_RADAR_POLL_INTERVAL_MINUTES", "3")),
        news_radar_push_cooldown_minutes=int(os.getenv("NEWS_RADAR_PUSH_COOLDOWN_MINUTES", "30")),
        news_radar_source_catalog_path=os.getenv("NEWS_RADAR_SOURCE_CATALOG_PATH", "config/news_source_catalog.json"),
        news_radar_http_timeout_seconds=int(os.getenv("NEWS_RADAR_HTTP_TIMEOUT_SECONDS", "8")),
        news_radar_cluster_similarity_threshold=float(os.getenv("NEWS_RADAR_CLUSTER_SIMILARITY_THRESHOLD", "0.72")),
        news_summary_pre_open_time=os.getenv("NEWS_SUMMARY_PRE_OPEN_TIME", "08:30"),
        news_summary_post_close_time=os.getenv("NEWS_SUMMARY_POST_CLOSE_TIME", "15:30"),
        news_summary_feishu_webhook=news_summary_feishu_webhook,
        tushare_token=os.getenv("TUSHARE_TOKEN", ""),
        tushare_news_enabled=_load_bool("TUSHARE_NEWS_ENABLED", True),
        tushare_news_channels=_load_csv_tuple("TUSHARE_NEWS_CHANNELS", DEFAULT_TUSHARE_NEWS_CHANNELS),
    )


def resolve_path(project_root: str | Path, relative_path: str) -> Path:
    return Path(project_root) / relative_path
