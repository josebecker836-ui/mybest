from __future__ import annotations

from sqlalchemy import Boolean, Float, Integer, String, Text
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
