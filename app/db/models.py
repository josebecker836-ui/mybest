from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StrategyRegistryRow(Base):
    __tablename__ = "strategy_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    strategy_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    strategy_name: Mapped[str] = mapped_column(String(255))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    priority_weight: Mapped[float] = mapped_column(Float, default=1.0)


class DailyMergedRecommendation(Base):
    __tablename__ = "daily_merged_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trade_date: Mapped[str] = mapped_column(String(16), index=True)
    stock_code: Mapped[str] = mapped_column(String(32), index=True)
    final_action: Mapped[str] = mapped_column(String(32))
    total_score: Mapped[float] = mapped_column(Float, default=0.0)
    merge_reason: Mapped[str] = mapped_column(Text, default="")
    risk_level: Mapped[str] = mapped_column(String(32), default="medium")
    priority_rank: Mapped[int] = mapped_column(Integer, default=0)
    triggered_strategy_count: Mapped[int] = mapped_column(Integer, default=0)


class DailyStrategySignal(Base):
    __tablename__ = "daily_strategy_signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trade_date: Mapped[str] = mapped_column(String(16), index=True)
    stock_code: Mapped[str] = mapped_column(String(32), index=True)
    stock_name: Mapped[str] = mapped_column(String(128), default="")
    strategy_id: Mapped[str] = mapped_column(String(128), index=True)
    raw_action: Mapped[str] = mapped_column(String(32))
    reason_score: Mapped[float] = mapped_column(Float, default=0.0)
    reason_text: Mapped[str] = mapped_column(Text, default="")
    chart_payload_path: Mapped[str] = mapped_column(String(255), default="")
    features_json: Mapped[str] = mapped_column(Text, default="")


class PushBatch(Base):
    __tablename__ = "push_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trade_date: Mapped[str] = mapped_column(String(16), index=True)
    batch_no: Mapped[int] = mapped_column(Integer, default=1)
    message_count: Mapped[int] = mapped_column(Integer, default=0)
    push_channel: Mapped[str] = mapped_column(String(32), default="feishu")
    push_status: Mapped[str] = mapped_column(String(32), default="pending")
    payload_snapshot: Mapped[str] = mapped_column(Text, default="")


class PushItem(Base):
    __tablename__ = "push_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(Integer, index=True)
    trade_date: Mapped[str] = mapped_column(String(16), index=True)
    stock_code: Mapped[str] = mapped_column(String(32), index=True)
    final_action: Mapped[str] = mapped_column(String(32))
    priority_rank: Mapped[int] = mapped_column(Integer, default=0)
    summary_text: Mapped[str] = mapped_column(Text, default="")


class RecommendationPosition(Base):
    __tablename__ = "recommendation_positions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    stock_code: Mapped[str] = mapped_column(String(32), index=True)
    stock_name: Mapped[str] = mapped_column(String(128), default="")
    strategy_bundle: Mapped[str] = mapped_column(Text, default="")
    open_trade_date: Mapped[str] = mapped_column(String(16), index=True)
    open_action: Mapped[str] = mapped_column(String(32))
    open_price: Mapped[float] = mapped_column(Float, default=0.0)
    current_status: Mapped[str] = mapped_column(String(32), default="open")
    close_trade_date: Mapped[str] = mapped_column(String(16), default="")
    close_action: Mapped[str] = mapped_column(String(32), default="")
    close_price: Mapped[float] = mapped_column(Float, default=0.0)
    close_reason: Mapped[str] = mapped_column(Text, default="")
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)


class RecommendationPerformanceSnapshot(Base):
    __tablename__ = "recommendation_performance_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    position_id: Mapped[int] = mapped_column(Integer, index=True)
    snapshot_date: Mapped[str] = mapped_column(String(16), index=True)
    holding_days: Mapped[int] = mapped_column(Integer, default=0)
    close_price: Mapped[float] = mapped_column(Float, default=0.0)
    return_pct: Mapped[float] = mapped_column(Float, default=0.0)
    max_runup_pct: Mapped[float] = mapped_column(Float, default=0.0)
    max_drawdown_pct: Mapped[float] = mapped_column(Float, default=0.0)
    window_tag: Mapped[str] = mapped_column(String(16), default="")


class RecommendationReview(Base):
    __tablename__ = "recommendation_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    position_id: Mapped[int] = mapped_column(Integer, index=True)
    review_status: Mapped[str] = mapped_column(String(32), default="open")
    outcome_label: Mapped[str] = mapped_column(String(64), default="")
    summary_text: Mapped[str] = mapped_column(Text, default="")


class NewsSourceRow(Base):
    __tablename__ = "news_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    source_name: Mapped[str] = mapped_column(String(255))
    source_type: Mapped[str] = mapped_column(String(32), index=True)
    source_tier: Mapped[str] = mapped_column(
        String(32), default="media", server_default=text("'media'")
    )
    region: Mapped[str] = mapped_column(
        String(32), default="global", server_default=text("'global'")
    )
    access_mode: Mapped[str] = mapped_column(
        String(32), default="public", server_default=text("'public'")
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    source_url: Mapped[str] = mapped_column(Text)
    config_json: Mapped[str] = mapped_column(Text, default="{}")


class NewsItem(Base):
    __tablename__ = "news_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(Integer, index=True)
    external_id: Mapped[str] = mapped_column(String(255), default="", index=True)
    url: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    canonical_hash: Mapped[str] = mapped_column(String(64), index=True)
    similarity_key: Mapped[str] = mapped_column(String(255), default="", index=True)
    importance_level: Mapped[str] = mapped_column(String(16), default="normal")
    push_status: Mapped[str] = mapped_column(String(16), default="pending")
    raw_payload_json: Mapped[str] = mapped_column(Text, default="{}")


class NewsCluster(Base):
    __tablename__ = "news_clusters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cluster_key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    representative_title: Mapped[str] = mapped_column(Text)
    importance_level: Mapped[str] = mapped_column(String(16), default="normal")
    highlight_reason: Mapped[str] = mapped_column(Text, default="")
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    source_count: Mapped[int] = mapped_column(Integer, default=0)
    item_count: Mapped[int] = mapped_column(Integer, default=0)
    last_pushed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NewsItemClusterLink(Base):
    __tablename__ = "news_item_cluster_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(Integer, index=True)
    cluster_id: Mapped[int] = mapped_column(Integer, index=True)
    match_type: Mapped[str] = mapped_column(String(32), default="exact")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class NewsPushEvent(Base):
    __tablename__ = "news_push_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cluster_id: Mapped[int] = mapped_column(Integer, index=True)
    pushed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    importance_level: Mapped[str] = mapped_column(String(16), default="normal")
    push_reason: Mapped[str] = mapped_column(String(64), default="")
    push_status: Mapped[str] = mapped_column(String(32), default="pending")
    payload_snapshot: Mapped[str] = mapped_column(Text, default="")


class NewsFetchRun(Base):
    __tablename__ = "news_fetch_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    run_status: Mapped[str] = mapped_column(String(32), default="running")
    fetched_source_count: Mapped[int] = mapped_column(Integer, default=0)
    new_item_count: Mapped[int] = mapped_column(Integer, default=0)
    new_cluster_count: Mapped[int] = mapped_column(Integer, default=0)
    push_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)


class NewsFetchRunSource(Base):
    __tablename__ = "news_fetch_run_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(Integer, index=True)
    source_id: Mapped[int] = mapped_column(Integer, index=True)
    fetch_status: Mapped[str] = mapped_column(String(32), default="pending")
    fetched_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class NewsSummarySend(Base):
    __tablename__ = "news_summary_sends"
    __table_args__ = (
        UniqueConstraint("summary_type", "summary_date", name="uq_news_summary_send_once"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    summary_type: Mapped[str] = mapped_column(String(32), index=True)
    summary_date: Mapped[str] = mapped_column(String(16), index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    event_count: Mapped[int] = mapped_column(Integer, default=0)
    red_count: Mapped[int] = mapped_column(Integer, default=0)
    important_count: Mapped[int] = mapped_column(Integer, default=0)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payload_snapshot: Mapped[str] = mapped_column(Text, default="")
    error_message: Mapped[str] = mapped_column(Text, default="")
