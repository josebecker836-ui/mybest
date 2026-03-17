from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class StrategyMetricInput:
    strategy_id: str
    strategy_name: str
    return_pct: float
    win_rate: float
    max_drawdown_pct: float
    trade_count: int
    avg_holding_days: float
    avg_trade_return_pct: float


@dataclass
class StrategyEvaluationResult:
    strategy_id: str
    strategy_name: str
    return_pct: float
    win_rate: float
    max_drawdown_pct: float
    trade_count: int
    avg_holding_days: float
    avg_trade_return_pct: float
    confidence_score: float
    composite_score: float
    eligible_for_top10: bool
    warning_flags: list[str] = field(default_factory=list)
    rank_no: int = 0
    rank_delta: int = 0


def compute_confidence_score(*, trade_count: int, avg_holding_days: float) -> float:
    sample_component = min(max(trade_count, 0) / 8.0, 1.0) * 0.8
    holding_component = min(max(avg_holding_days, 0.0) / 5.0, 1.0) * 0.2
    return round(_clamp(sample_component + holding_component), 6)


def normalize_return(return_pct: float) -> float:
    return _clamp((return_pct + 0.15) / 0.35)


def normalize_drawdown(max_drawdown_pct: float) -> float:
    return round(1.0 - _clamp(abs(max_drawdown_pct) / 0.25), 6)


def finalize_strategy_score(
    metric: StrategyMetricInput,
    *,
    min_trade_count: int,
) -> StrategyEvaluationResult:
    warning_flags: list[str] = []
    confidence_score = compute_confidence_score(
        trade_count=metric.trade_count,
        avg_holding_days=metric.avg_holding_days,
    )
    if _is_outlier_heavy(metric):
        warning_flags.append("outlier_heavy")
        confidence_score = round(confidence_score * 0.75, 6)

    eligible_for_top10 = metric.trade_count >= min_trade_count
    if not eligible_for_top10:
        warning_flags.append("low_sample")

    composite_score = round(
        normalize_return(metric.return_pct) * 0.35
        + _clamp(metric.win_rate) * 0.25
        + normalize_drawdown(metric.max_drawdown_pct) * 0.20
        + confidence_score * 0.20,
        6,
    )
    return StrategyEvaluationResult(
        strategy_id=metric.strategy_id,
        strategy_name=metric.strategy_name,
        return_pct=metric.return_pct,
        win_rate=metric.win_rate,
        max_drawdown_pct=metric.max_drawdown_pct,
        trade_count=metric.trade_count,
        avg_holding_days=metric.avg_holding_days,
        avg_trade_return_pct=metric.avg_trade_return_pct,
        confidence_score=confidence_score,
        composite_score=composite_score,
        eligible_for_top10=eligible_for_top10,
        warning_flags=warning_flags,
    )


def _is_outlier_heavy(metric: StrategyMetricInput) -> bool:
    if metric.trade_count < 5:
        return False
    baseline_return = abs(metric.return_pct)
    if baseline_return <= 0:
        return False
    trade_concentration_ratio = abs(metric.avg_trade_return_pct) / baseline_return
    return trade_concentration_ratio >= 0.7


def _clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    return max(lower, min(upper, value))
