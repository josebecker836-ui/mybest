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


class RecommendationReview(Base):
    __tablename__ = "recommendation_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    position_id: Mapped[int] = mapped_column(Integer, index=True)
    review_status: Mapped[str] = mapped_column(String(32), default="open")
    outcome_label: Mapped[str] = mapped_column(String(64), default="")
    summary_text: Mapped[str] = mapped_column(Text, default="")
