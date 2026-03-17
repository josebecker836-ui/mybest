from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


FOLLOWUP_WINDOWS = (
    ("1w", "1周"),
    ("4w", "4周"),
    ("8w", "8周"),
)


def build_decision_followups(
    *,
    effective_top10: list[str],
    performance_by_window: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
) -> list[dict[str, Any]]:
    performance_by_window = performance_by_window or {}
    effective_ids = [item for item in effective_top10 if item]
    effective_id_set = set(effective_ids)
    followups: list[dict[str, Any]] = []

    for window_key, window_label in FOLLOWUP_WINDOWS:
        raw_rows = performance_by_window.get(window_key) or []
        rows = [
            dict(item)
            for item in raw_rows
            if str(item.get("strategy_id") or "") in effective_id_set
        ]
        sample_ids = {str(item.get("strategy_id") or "") for item in rows}
        sample_count = len(sample_ids)
        missing_count = max(len(effective_ids) - sample_count, 0)

        if sample_count <= 0:
            followups.append(
                {
                    "window_key": window_key,
                    "window_label": window_label,
                    "sample_count": 0,
                    "missing_count": len(effective_ids),
                    "average_return_pct": 0.0,
                    "average_win_rate": 0.0,
                    "average_max_drawdown_pct": 0.0,
                    "average_composite_score": 0.0,
                    "summary_text": "暂无后验数据",
                }
            )
            continue

        average_return_pct = round(
            sum(float(item.get("return_pct") or 0.0) for item in rows) / sample_count,
            6,
        )
        average_win_rate = round(
            sum(float(item.get("win_rate") or 0.0) for item in rows) / sample_count,
            6,
        )
        average_max_drawdown_pct = round(
            sum(float(item.get("max_drawdown_pct") or 0.0) for item in rows) / sample_count,
            6,
        )
        average_composite_score = round(
            sum(float(item.get("composite_score") or 0.0) for item in rows) / sample_count,
            6,
        )
        followups.append(
            {
                "window_key": window_key,
                "window_label": window_label,
                "sample_count": sample_count,
                "missing_count": missing_count,
                "average_return_pct": average_return_pct,
                "average_win_rate": average_win_rate,
                "average_max_drawdown_pct": average_max_drawdown_pct,
                "average_composite_score": average_composite_score,
                "summary_text": (
                    f"覆盖 {sample_count}/{len(effective_ids)} 条策略，"
                    f"平均收益 {average_return_pct * 100:.2f}%，"
                    f"胜率 {average_win_rate * 100:.2f}%，"
                    f"平均回撤 {average_max_drawdown_pct * 100:.2f}%"
                ),
            }
        )

    return followups
