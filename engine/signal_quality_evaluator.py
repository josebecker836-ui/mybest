from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from config.settings import AppSettings


BUY_LIKE_ACTIONS = {"买入", "加仓"}
STATUS_ORDER = {"pass": 0, "watch": 1, "blocked": 2}


@dataclass(frozen=True)
class QualityThresholds:
    min_pass_execution_score: float = 70.0
    min_triggered_strategy_count_for_pass: int = 2
    max_pass_weak_strategy_count: int = 0
    watch_hot_return_3d: float = 0.06
    blocked_hot_return_3d: float = 0.12
    watch_volume_ratio_high: float = 2.5
    blocked_volume_ratio_high: float = 4.0
    watch_volume_ratio_low: float = 0.75
    blocked_volume_ratio_low: float = 0.45
    watch_conflicting_action_count: int = 1
    blocked_conflicting_action_count: int = 2


@dataclass(frozen=True)
class SignalQualityInput:
    stock_code: str
    final_action: str
    triggered_strategy_count: int | None
    total_score: float | None
    trend_above_ma20: bool | None
    trend_above_ma60: bool | None
    recent_return_3d: float | None
    volume_ratio: float | None
    conflicting_action_count: int | None
    weak_strategy_count: int | None


@dataclass(frozen=True)
class SignalQualityResult:
    stock_code: str
    final_action: str
    quality_status: str
    execution_score: float
    quality_summary: str
    quality_reasons: list[dict[str, Any]]
    risk_flags: list[str]
    signal_strength_score: float
    quality_bonus_score: float
    risk_penalty_score: float
    confidence_adjustment_score: float


DEFAULT_THRESHOLDS = QualityThresholds()


def quality_thresholds_from_settings(settings: AppSettings) -> QualityThresholds:
    return QualityThresholds(
        min_pass_execution_score=settings.quality_min_pass_execution_score,
        min_triggered_strategy_count_for_pass=settings.quality_min_triggered_strategy_count_for_pass,
        max_pass_weak_strategy_count=settings.quality_max_pass_weak_strategy_count,
        watch_hot_return_3d=settings.quality_watch_hot_return_3d,
        blocked_hot_return_3d=settings.quality_blocked_hot_return_3d,
        watch_volume_ratio_high=settings.quality_watch_volume_ratio_high,
        blocked_volume_ratio_high=settings.quality_blocked_volume_ratio_high,
        watch_volume_ratio_low=settings.quality_watch_volume_ratio_low,
        blocked_volume_ratio_low=settings.quality_blocked_volume_ratio_low,
        watch_conflicting_action_count=settings.quality_watch_conflicting_action_count,
        blocked_conflicting_action_count=settings.quality_blocked_conflicting_action_count,
    )


def evaluate_signal_quality(
    payload: SignalQualityInput,
    *,
    thresholds: QualityThresholds = DEFAULT_THRESHOLDS,
) -> SignalQualityResult:
    if _is_incomplete(payload):
        return SignalQualityResult(
            stock_code=payload.stock_code,
            final_action=payload.final_action,
            quality_status="watch",
            execution_score=0.0,
            quality_summary="质量评估数据不完整，建议人工复核。",
            quality_reasons=[
                _reason(
                    rule_code="evaluation_incomplete",
                    rule_title="评估数据完整性",
                    decision_effect="downgrade",
                    message="关键趋势或波动字段缺失，本次信号只能降级观察。",
                    score_delta=0.0,
                    severity="medium",
                )
            ],
            risk_flags=["evaluation_incomplete"],
            signal_strength_score=0.0,
            quality_bonus_score=0.0,
            risk_penalty_score=0.0,
            confidence_adjustment_score=0.0,
        )

    assert payload.total_score is not None
    assert payload.triggered_strategy_count is not None
    assert payload.trend_above_ma20 is not None
    assert payload.trend_above_ma60 is not None
    assert payload.recent_return_3d is not None
    assert payload.volume_ratio is not None
    assert payload.conflicting_action_count is not None
    assert payload.weak_strategy_count is not None

    quality_reasons: list[dict[str, Any]] = []
    risk_flags: list[str] = []
    quality_status = "pass"
    signal_strength_score = _clamp(
        payload.total_score * 2.5 + payload.triggered_strategy_count * 5.0,
        0.0,
        60.0,
    )
    quality_bonus_score = 0.0
    risk_penalty_score = 0.0
    confidence_adjustment_score = 0.0

    if not payload.trend_above_ma20 and not payload.trend_above_ma60:
        quality_status = _worse_status(quality_status, "blocked")
        risk_penalty_score += 32.0
        _append_flag(risk_flags, "trend_incomplete")
        quality_reasons.append(
            _reason(
                rule_code="trend_integrity",
                rule_title="趋势完整度",
                decision_effect="block",
                message="短中期趋势同时失守，当前结构已经不适合直接执行。",
                score_delta=-32.0,
                severity="high",
            )
        )
    elif not payload.trend_above_ma20 or not payload.trend_above_ma60:
        quality_status = _worse_status(quality_status, "watch")
        risk_penalty_score += 12.0
        _append_flag(risk_flags, "trend_incomplete")
        quality_reasons.append(
            _reason(
                rule_code="trend_integrity",
                rule_title="趋势完整度",
                decision_effect="downgrade",
                message="趋势仍在但完整度下降，先观察回踩后的确认机会。",
                score_delta=-12.0,
                severity="medium",
            )
        )
    else:
        quality_bonus_score += 14.0
        quality_reasons.append(
            _reason(
                rule_code="trend_integrity",
                rule_title="趋势完整度",
                decision_effect="boost",
                message="价格仍处在短中期趋势之上，趋势结构保持完整。",
                score_delta=14.0,
                severity="low",
            )
        )

    if payload.final_action in BUY_LIKE_ACTIONS:
        if payload.recent_return_3d >= thresholds.blocked_hot_return_3d:
            quality_status = _worse_status(quality_status, "blocked")
            risk_penalty_score += 30.0
            _append_flag(risk_flags, "extended_breakout")
            quality_reasons.append(
                _reason(
                    rule_code="chase_risk",
                    rule_title="追高风险",
                    decision_effect="block",
                    message="近 3 日涨幅过快，盘前再追容易承受较大回撤。",
                    score_delta=-30.0,
                    severity="high",
                )
            )
        elif payload.recent_return_3d >= thresholds.watch_hot_return_3d:
            quality_status = _worse_status(quality_status, "watch")
            risk_penalty_score += 18.0
            _append_flag(risk_flags, "extended_breakout")
            quality_reasons.append(
                _reason(
                    rule_code="chase_risk",
                    rule_title="追高风险",
                    decision_effect="downgrade",
                    message="短期涨速偏快，建议等回踩或二次确认后再考虑买入。",
                    score_delta=-18.0,
                    severity="medium",
                )
            )
        else:
            quality_bonus_score += 4.0

    if (
        payload.volume_ratio >= thresholds.blocked_volume_ratio_high
        or payload.volume_ratio <= thresholds.blocked_volume_ratio_low
    ):
        quality_status = _worse_status(quality_status, "blocked")
        risk_penalty_score += 20.0
        _append_flag(risk_flags, "volume_distortion")
        quality_reasons.append(
            _reason(
                rule_code="volume_distortion",
                rule_title="成交量失真",
                decision_effect="block",
                message="量能显著异常，容易出现事件驱动或低流动性误报。",
                score_delta=-20.0,
                severity="high",
            )
        )
    elif (
        payload.volume_ratio >= thresholds.watch_volume_ratio_high
        or payload.volume_ratio <= thresholds.watch_volume_ratio_low
    ):
        quality_status = _worse_status(quality_status, "watch")
        risk_penalty_score += 8.0
        _append_flag(risk_flags, "volume_distortion")
        quality_reasons.append(
            _reason(
                rule_code="volume_distortion",
                rule_title="成交量失真",
                decision_effect="downgrade",
                message="量能偏离常态，建议先观察量价是否继续匹配。",
                score_delta=-8.0,
                severity="medium",
            )
        )
    else:
        quality_bonus_score += 6.0

    if payload.conflicting_action_count >= thresholds.blocked_conflicting_action_count:
        quality_status = _worse_status(quality_status, "blocked")
        risk_penalty_score += 35.0
        _append_flag(risk_flags, "strategy_conflict")
        quality_reasons.append(
            _reason(
                rule_code="strategy_conflict",
                rule_title="策略冲突",
                decision_effect="block",
                message="同一只股票出现明显相反动作，当前不适合直接执行。",
                score_delta=-35.0,
                severity="high",
            )
        )
    elif payload.conflicting_action_count >= thresholds.watch_conflicting_action_count:
        quality_status = _worse_status(quality_status, "watch")
        risk_penalty_score += 12.0
        _append_flag(risk_flags, "strategy_conflict")
        quality_reasons.append(
            _reason(
                rule_code="strategy_conflict",
                rule_title="策略冲突",
                decision_effect="downgrade",
                message="策略之间存在分歧，建议先观察分歧是否消化。",
                score_delta=-12.0,
                severity="medium",
            )
        )

    if (
        payload.triggered_strategy_count < thresholds.min_triggered_strategy_count_for_pass
        or payload.weak_strategy_count > thresholds.max_pass_weak_strategy_count
    ):
        quality_status = _worse_status(quality_status, "watch")
        confidence_adjustment_score -= 10.0
        _append_flag(risk_flags, "low_sample_confidence")
        quality_reasons.append(
            _reason(
                rule_code="sample_confidence",
                rule_title="样本置信度",
                decision_effect="downgrade",
                message="本次信号主要依赖单一或偏弱策略，先列入观察更稳妥。",
                score_delta=-10.0,
                severity="medium",
            )
        )
    else:
        confidence_adjustment_score += 8.0

    execution_score = _clamp(
        signal_strength_score
        + quality_bonus_score
        + confidence_adjustment_score
        - risk_penalty_score,
        0.0,
        100.0,
    )

    if (
        quality_status == "pass"
        and execution_score < thresholds.min_pass_execution_score
    ):
        quality_status = "watch"
        quality_reasons.append(
            _reason(
                rule_code="execution_floor",
                rule_title="执行分下限",
                decision_effect="downgrade",
                message="综合执行分还不够稳，先观察而不是直接放行。",
                score_delta=0.0,
                severity="low",
            )
        )

    return SignalQualityResult(
        stock_code=payload.stock_code,
        final_action=payload.final_action,
        quality_status=quality_status,
        execution_score=execution_score,
        quality_summary=_build_quality_summary(quality_status, quality_reasons),
        quality_reasons=quality_reasons,
        risk_flags=risk_flags,
        signal_strength_score=signal_strength_score,
        quality_bonus_score=quality_bonus_score,
        risk_penalty_score=risk_penalty_score,
        confidence_adjustment_score=confidence_adjustment_score,
    )


def _build_quality_summary(
    quality_status: str,
    quality_reasons: list[dict[str, Any]],
) -> str:
    if quality_status == "pass":
        prefix = "放行"
    elif quality_status == "watch":
        prefix = "观察"
    else:
        prefix = "拦截"
    key_messages = [
        str(reason["message"])
        for reason in quality_reasons
        if reason["decision_effect"] != "boost"
    ]
    if not key_messages:
        key_messages = [str(quality_reasons[0]["message"])] if quality_reasons else ["无额外说明。"]
    return f"{prefix}：{'；'.join(key_messages[:2])}"


def _reason(
    *,
    rule_code: str,
    rule_title: str,
    decision_effect: str,
    message: str,
    score_delta: float,
    severity: str,
) -> dict[str, Any]:
    return {
        "rule_code": rule_code,
        "rule_title": rule_title,
        "decision_effect": decision_effect,
        "message": message,
        "score_delta": score_delta,
        "severity": severity,
    }


def _append_flag(risk_flags: list[str], flag: str) -> None:
    if flag not in risk_flags:
        risk_flags.append(flag)


def _worse_status(current: str, candidate: str) -> str:
    if STATUS_ORDER[candidate] > STATUS_ORDER[current]:
        return candidate
    return current


def _is_incomplete(payload: SignalQualityInput) -> bool:
    return any(
        value is None
        for value in (
            payload.triggered_strategy_count,
            payload.total_score,
            payload.trend_above_ma20,
            payload.trend_above_ma60,
            payload.recent_return_3d,
            payload.volume_ratio,
            payload.conflicting_action_count,
            payload.weak_strategy_count,
        )
    )


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))
