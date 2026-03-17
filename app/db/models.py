from __future__ import annotations

from sqlalchemy import Boolean, Float, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StrategyRegistryRow(Base):
    __tablename__ = "strategy_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    strategy_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    strategy_name: Mapped[str] = mapped_column(String(255))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    priority_weight: Mapped[float] = mapped_column(Float, default=1.0)


class StrategyEvaluationRun(Base):
    __tablename__ = "strategy_evaluation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_date: Mapped[str] = mapped_column(String(16), index=True)
    window_start: Mapped[str] = mapped_column(String(16))
    window_end: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(
        String(32), default="pending", server_default=text("'pending'")
    )
    is_success: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0")
    )
    failure_reason: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    summary_text: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))


class StrategyEvaluationResult(Base):
    __tablename__ = "strategy_evaluation_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    evaluation_run_id: Mapped[int] = mapped_column(Integer, index=True)
    strategy_id: Mapped[str] = mapped_column(String(128), index=True)
    strategy_name: Mapped[str] = mapped_column(String(255))
    return_pct: Mapped[float] = mapped_column(Float, default=0.0, server_default=text("0"))
    win_rate: Mapped[float] = mapped_column(Float, default=0.0, server_default=text("0"))
    max_drawdown_pct: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0")
    )
    trade_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    avg_holding_days: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0")
    )
    avg_trade_return_pct: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0")
    )
    confidence_score: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0")
    )
    composite_score: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0")
    )
    rank_no: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    rank_delta: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    warning_flags: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    eligible_for_top10: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("1")
    )


class StrategyTop10Snapshot(Base):
    __tablename__ = "strategy_top10_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    evaluation_run_id: Mapped[int] = mapped_column(Integer, index=True)
    active_top10_json: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    candidate_top10_json: Mapped[str] = mapped_column(
        Text, default="", server_default=text("''")
    )
    keep_list_json: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    add_list_json: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    drop_list_json: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    summary_text: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))


class StrategyTop10Decision(Base):
    __tablename__ = "strategy_top10_decisions"
    __table_args__ = (
        UniqueConstraint("snapshot_id", name="uq_strategy_top10_decisions_snapshot_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(Integer, index=True)
    decision_status: Mapped[str] = mapped_column(
        String(32), default="pending", server_default=text("'pending'")
    )
    confirmed_at: Mapped[str] = mapped_column(String(32), default="", server_default=text("''"))
    effective_top10_json: Mapped[str] = mapped_column(
        Text, default="", server_default=text("''")
    )
    decision_note: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))


class RecommendationQualityAudit(Base):
    __tablename__ = "recommendation_quality_audits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trade_date: Mapped[str] = mapped_column(String(16), index=True)
    stock_code: Mapped[str] = mapped_column(String(32), index=True)
    final_action: Mapped[str] = mapped_column(String(32))
    quality_status: Mapped[str] = mapped_column(
        String(16), default="watch", server_default=text("'watch'")
    )
    execution_score: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0")
    )
    signal_strength_score: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0")
    )
    quality_bonus_score: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0")
    )
    risk_penalty_score: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0")
    )
    confidence_adjustment_score: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0")
    )
    triggered_strategy_ids_json: Mapped[str] = mapped_column(
        Text, default="", server_default=text("''")
    )
    triggered_strategy_names_json: Mapped[str] = mapped_column(
        Text, default="", server_default=text("''")
    )
    quality_summary: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    quality_reasons_json: Mapped[str] = mapped_column(
        Text, default="", server_default=text("''")
    )
    risk_flags_json: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    blocked_from_main_list: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0")
    )
    created_at: Mapped[str] = mapped_column(String(32), default="", server_default=text("''"))


class QualityRuleOutcome(Base):
    __tablename__ = "quality_rule_outcomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    audit_id: Mapped[int] = mapped_column(Integer, index=True)
    trade_date: Mapped[str] = mapped_column(String(16), index=True)
    stock_code: Mapped[str] = mapped_column(String(32), index=True)
    rule_code: Mapped[str] = mapped_column(String(64), index=True)
    rule_title: Mapped[str] = mapped_column(String(128), default="")
    decision_effect: Mapped[str] = mapped_column(String(32), default="")
    score_delta: Mapped[float] = mapped_column(Float, default=0.0, server_default=text("0"))
    severity: Mapped[str] = mapped_column(String(32), default="", server_default=text("''"))
    message: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))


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
    quality_status: Mapped[str] = mapped_column(
        String(16), default="watch", server_default=text("'watch'")
    )
    execution_score: Mapped[float] = mapped_column(
        Float, default=0.0, server_default=text("0")
    )
    quality_summary: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    quality_reasons_json: Mapped[str] = mapped_column(
        Text, default="", server_default=text("''")
    )
    risk_flags_json: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    score_components_json: Mapped[str] = mapped_column(
        Text, default="", server_default=text("''")
    )
    is_watch_only: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0")
    )
    is_blocked: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0")
    )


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
    message_kind: Mapped[str] = mapped_column(
        String(32),
        default="detail",
        server_default=text("'detail'"),
    )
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


class DailyJobState(Base):
    __tablename__ = "daily_job_states"
    __table_args__ = (
        UniqueConstraint("run_date", "job_name", name="uq_daily_job_states_run_date_job_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_date: Mapped[str] = mapped_column(String(16), index=True)
    job_name: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending")
    trade_date: Mapped[str] = mapped_column(String(16), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    payload_json: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[str] = mapped_column(String(32), default="")
    open_trade_date: Mapped[str] = mapped_column(String(16), default="", server_default=text("''"))
    close_trade_date: Mapped[str] = mapped_column(String(16), default="", server_default=text("''"))
    holding_days: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    return_pct: Mapped[float] = mapped_column(Float, default=0.0, server_default=text("0"))
    open_action: Mapped[str] = mapped_column(String(32), default="", server_default=text("''"))
    close_action: Mapped[str] = mapped_column(String(32), default="", server_default=text("''"))
    strategy_bundle: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    close_reason: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    max_drawdown_pct: Mapped[float] = mapped_column(Float, default=0.0, server_default=text("0"))
    max_runup_pct: Mapped[float] = mapped_column(Float, default=0.0, server_default=text("0"))
