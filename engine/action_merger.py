from __future__ import annotations

from dataclasses import dataclass


ACTION_PRIORITY = {
    "观察": 1,
    "持有": 2,
    "买入": 3,
    "加仓": 4,
    "减仓": 5,
    "卖出": 6,
}


@dataclass(frozen=True)
class RawSignal:
    stock_code: str
    strategy_id: str
    raw_action: str
    reason_score: float


@dataclass(frozen=True)
class MergedSignal:
    stock_code: str
    final_action: str
    triggered_strategy_count: int
    direction_count: int
    total_score: float


def merge_signals(signals: list[RawSignal]) -> MergedSignal:
    if not signals:
        raise ValueError("signals must not be empty")

    grouped: dict[str, list[RawSignal]] = {}
    for signal in signals:
        grouped.setdefault(signal.raw_action, []).append(signal)

    def _sort_key(item: tuple[str, list[RawSignal]]):
        action, action_signals = item
        return (
            ACTION_PRIORITY[action],
            len(action_signals),
            sum(signal.reason_score for signal in action_signals),
        )

    final_action, final_signals = max(grouped.items(), key=_sort_key)
    return MergedSignal(
        stock_code=signals[0].stock_code,
        final_action=final_action,
        triggered_strategy_count=len(signals),
        direction_count=len(final_signals),
        total_score=sum(signal.reason_score for signal in signals),
    )
