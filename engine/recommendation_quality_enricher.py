from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from engine.signal_quality_evaluator import (
    BUY_LIKE_ACTIONS,
    QualityThresholds,
    SignalQualityInput,
    evaluate_signal_quality,
)


SELL_LIKE_ACTIONS = {"卖出", "减仓"}
QUALITY_STATUS_ORDER = {"pass": 0, "watch": 1, "blocked": 2}
WEAK_STRATEGY_CONFIDENCE_THRESHOLD = 0.6


@dataclass(frozen=True)
class EnrichmentResult:
    ordered_rows: list[dict[str, Any]]
    main_rows: list[dict[str, Any]]
    watch_rows: list[dict[str, Any]]
    blocked_rows: list[dict[str, Any]]
    audit_rows: list[dict[str, Any]]


def enrich_recommendations(
    *,
    merged_rows: list[dict[str, Any]],
    signal_rows: list[Any],
    strategy_quality_lookup: dict[str, dict[str, Any]],
    thresholds: QualityThresholds,
) -> EnrichmentResult:
    signals_by_stock = _group_signals_by_stock(signal_rows)
    enriched_rows: list[dict[str, Any]] = []

    for merged_row in merged_rows:
        stock_code = str(merged_row.get("stock_code") or "")
        stock_signals = signals_by_stock.get(stock_code, [])
        quality_input = _build_quality_input(
            merged_row=merged_row,
            stock_signals=stock_signals,
            strategy_quality_lookup=strategy_quality_lookup,
        )
        quality_result = evaluate_signal_quality(
            quality_input,
            thresholds=thresholds,
        )
        enriched_rows.append(
            _build_enriched_row(
                merged_row=merged_row,
                stock_signals=stock_signals,
                quality_result=quality_result,
                strategy_quality_lookup=strategy_quality_lookup,
            )
        )

    ordered_rows = sorted(enriched_rows, key=_sort_key)
    audit_rows: list[dict[str, Any]] = []
    for priority_rank, row in enumerate(ordered_rows, start=1):
        row["priority_rank"] = priority_rank
        audit_rows.append(_build_audit_row(row))

    main_rows = [row for row in ordered_rows if not bool(row.get("is_blocked"))]
    watch_rows = [
        row for row in ordered_rows if str(row.get("quality_status") or "") == "watch"
    ]
    blocked_rows = [
        row for row in ordered_rows if str(row.get("quality_status") or "") == "blocked"
    ]
    return EnrichmentResult(
        ordered_rows=ordered_rows,
        main_rows=main_rows,
        watch_rows=watch_rows,
        blocked_rows=blocked_rows,
        audit_rows=audit_rows,
    )


def _group_signals_by_stock(signal_rows: list[Any]) -> dict[str, list[Any]]:
    grouped: dict[str, list[Any]] = {}
    for signal in signal_rows:
        stock_code = str(_read_value(signal, "stock_code", "") or "")
        grouped.setdefault(stock_code, []).append(signal)
    return grouped


def _build_quality_input(
    *,
    merged_row: dict[str, Any],
    stock_signals: list[Any],
    strategy_quality_lookup: dict[str, dict[str, Any]],
) -> SignalQualityInput:
    triggered_strategy_ids = _resolve_triggered_strategy_ids(merged_row, stock_signals)
    weak_strategy_count = sum(
        1
        for strategy_id in triggered_strategy_ids
        if _is_weak_strategy(strategy_quality_lookup.get(strategy_id))
    )
    return SignalQualityInput(
        stock_code=str(merged_row.get("stock_code") or ""),
        final_action=str(merged_row.get("final_action") or "观察"),
        triggered_strategy_count=int(
            merged_row.get("triggered_strategy_count") or len(triggered_strategy_ids)
        ),
        total_score=_coerce_float(merged_row.get("total_score")),
        trend_above_ma20=_resolve_bool_feature(
            merged_row=merged_row,
            stock_signals=stock_signals,
            feature_name="trend_above_ma20",
        ),
        trend_above_ma60=_resolve_bool_feature(
            merged_row=merged_row,
            stock_signals=stock_signals,
            feature_name="trend_above_ma60",
        ),
        recent_return_3d=_resolve_numeric_feature(
            merged_row=merged_row,
            stock_signals=stock_signals,
            feature_name="recent_return_3d",
        ),
        volume_ratio=_resolve_numeric_feature(
            merged_row=merged_row,
            stock_signals=stock_signals,
            feature_name="volume_ratio",
        ),
        conflicting_action_count=_resolve_conflicting_action_count(
            merged_row=merged_row,
            stock_signals=stock_signals,
        ),
        weak_strategy_count=weak_strategy_count,
    )


def _build_enriched_row(
    *,
    merged_row: dict[str, Any],
    stock_signals: list[Any],
    quality_result,
    strategy_quality_lookup: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    triggered_strategy_ids = _resolve_triggered_strategy_ids(merged_row, stock_signals)
    triggered_strategy_names = _resolve_triggered_strategy_names(merged_row, stock_signals)
    weak_strategy_count = sum(
        1
        for strategy_id in triggered_strategy_ids
        if _is_weak_strategy(strategy_quality_lookup.get(strategy_id))
    )
    enriched_row = dict(merged_row)
    enriched_row.update(
        {
            "stock_name": str(
                merged_row.get("stock_name")
                or _read_value(stock_signals[0], "stock_name", "")
                if stock_signals
                else merged_row.get("stock_code", "")
            ),
            "detail_path": str(
                merged_row.get("detail_path")
                or f"/stocks/{merged_row.get('stock_code', '')}"
            ),
            "triggered_strategy_ids": triggered_strategy_ids,
            "triggered_strategy_names": triggered_strategy_names,
            "strategy_names": triggered_strategy_names or triggered_strategy_ids,
            "quality_status": quality_result.quality_status,
            "execution_score": quality_result.execution_score,
            "quality_summary": quality_result.quality_summary,
            "quality_reasons": list(quality_result.quality_reasons),
            "risk_flags": list(quality_result.risk_flags),
            "score_components": {
                "signal_strength_score": quality_result.signal_strength_score,
                "quality_bonus_score": quality_result.quality_bonus_score,
                "risk_penalty_score": quality_result.risk_penalty_score,
                "confidence_adjustment_score": quality_result.confidence_adjustment_score,
            },
            "signal_strength_score": quality_result.signal_strength_score,
            "quality_bonus_score": quality_result.quality_bonus_score,
            "risk_penalty_score": quality_result.risk_penalty_score,
            "confidence_adjustment_score": quality_result.confidence_adjustment_score,
            "is_watch_only": quality_result.quality_status == "watch",
            "is_blocked": quality_result.quality_status == "blocked",
            "blocked_from_main_list": quality_result.quality_status == "blocked",
            "weak_strategy_count": weak_strategy_count,
            "conflicting_action_count": _resolve_conflicting_action_count(
                merged_row=merged_row,
                stock_signals=stock_signals,
            ),
        }
    )
    return enriched_row


def _build_audit_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "trade_date": str(row.get("trade_date") or ""),
        "stock_code": str(row.get("stock_code") or ""),
        "final_action": str(row.get("final_action") or ""),
        "quality_status": str(row.get("quality_status") or "watch"),
        "execution_score": _coerce_float(row.get("execution_score")),
        "signal_strength_score": _coerce_float(row.get("signal_strength_score")),
        "quality_bonus_score": _coerce_float(row.get("quality_bonus_score")),
        "risk_penalty_score": _coerce_float(row.get("risk_penalty_score")),
        "confidence_adjustment_score": _coerce_float(
            row.get("confidence_adjustment_score")
        ),
        "triggered_strategy_ids": list(row.get("triggered_strategy_ids") or []),
        "triggered_strategy_names": list(row.get("triggered_strategy_names") or []),
        "quality_summary": str(row.get("quality_summary") or ""),
        "quality_reasons": list(row.get("quality_reasons") or []),
        "risk_flags": list(row.get("risk_flags") or []),
        "blocked_from_main_list": bool(row.get("is_blocked")),
    }


def _sort_key(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        QUALITY_STATUS_ORDER.get(str(row.get("quality_status") or "watch"), 1),
        -_coerce_float(row.get("execution_score")),
        -int(row.get("triggered_strategy_count") or 0),
        -_coerce_float(row.get("total_score")),
        int(row.get("priority_rank") or 0),
        str(row.get("stock_code") or ""),
    )


def _resolve_triggered_strategy_ids(
    merged_row: dict[str, Any],
    stock_signals: list[Any],
) -> list[str]:
    from_row = list(merged_row.get("triggered_strategy_ids") or [])
    if from_row:
        return [str(item) for item in from_row if item]
    seen: list[str] = []
    for signal in stock_signals:
        strategy_id = str(_read_value(signal, "strategy_id", "") or "")
        if strategy_id and strategy_id not in seen:
            seen.append(strategy_id)
    return seen


def _resolve_triggered_strategy_names(
    merged_row: dict[str, Any],
    stock_signals: list[Any],
) -> list[str]:
    from_row = list(merged_row.get("triggered_strategy_names") or [])
    if from_row:
        return [str(item) for item in from_row if item]
    named = list(merged_row.get("strategy_names") or [])
    if named:
        return [str(item) for item in named if item]
    seen: list[str] = []
    for signal in stock_signals:
        strategy_name = str(_read_value(signal, "strategy_name", "") or "")
        if strategy_name and strategy_name not in seen:
            seen.append(strategy_name)
    return seen


def _resolve_bool_feature(
    *,
    merged_row: dict[str, Any],
    stock_signals: list[Any],
    feature_name: str,
) -> bool | None:
    explicit = merged_row.get(feature_name)
    if explicit is not None:
        return bool(explicit)
    values: list[bool] = []
    for signal in stock_signals:
        value = _extract_feature(signal, feature_name)
        if value is None:
            continue
        values.append(bool(value))
    if not values:
        return None
    if any(value is False for value in values):
        return False
    return True


def _resolve_numeric_feature(
    *,
    merged_row: dict[str, Any],
    stock_signals: list[Any],
    feature_name: str,
) -> float | None:
    explicit = merged_row.get(feature_name)
    if explicit is not None:
        return _coerce_float(explicit)
    values: list[float] = []
    for signal in stock_signals:
        value = _extract_feature(signal, feature_name)
        if value is None:
            continue
        values.append(_coerce_float(value))
    if not values:
        return None
    return max(values)


def _resolve_conflicting_action_count(
    *,
    merged_row: dict[str, Any],
    stock_signals: list[Any],
) -> int | None:
    explicit = merged_row.get("conflicting_action_count")
    if explicit is not None:
        return int(explicit)
    final_group = _action_group(str(merged_row.get("final_action") or "观察"))
    if final_group == "neutral":
        return 0
    return sum(
        1
        for signal in stock_signals
        if _action_group(str(_read_value(signal, "raw_action", "观察") or "观察"))
        not in {final_group, "neutral"}
    )


def _extract_feature(signal: Any, feature_name: str) -> Any:
    features = _read_value(signal, "features")
    if isinstance(features, dict):
        return features.get(feature_name)
    features_json = _read_value(signal, "features_json")
    if isinstance(features_json, dict):
        return features_json.get(feature_name)
    if isinstance(features_json, str) and features_json.strip():
        try:
            payload = json.loads(features_json)
        except json.JSONDecodeError:
            return None
        if isinstance(payload, dict):
            return payload.get(feature_name)
    return None


def _action_group(action: str) -> str:
    if action in BUY_LIKE_ACTIONS:
        return "buy"
    if action in SELL_LIKE_ACTIONS:
        return "sell"
    return "neutral"


def _is_weak_strategy(payload: dict[str, Any] | None) -> bool:
    if not payload:
        return True
    if payload.get("eligible_for_top10") is False:
        return True
    return _coerce_float(payload.get("confidence_score")) < WEAK_STRATEGY_CONFIDENCE_THRESHOLD


def _read_value(signal: Any, field_name: str, default: Any = None) -> Any:
    if isinstance(signal, dict):
        return signal.get(field_name, default)
    return getattr(signal, field_name, default)


def _coerce_float(value: Any) -> float:
    if value is None or value == "":
        return 0.0
    return float(value)
