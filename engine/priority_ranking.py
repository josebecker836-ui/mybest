from __future__ import annotations

from engine.action_merger import ACTION_PRIORITY, MergedSignal


def rank_merged_signals(signals: list[MergedSignal]) -> list[MergedSignal]:
    return sorted(
        signals,
        key=lambda signal: (
            signal.direction_count,
            signal.total_score,
            ACTION_PRIORITY[signal.final_action],
        ),
        reverse=True,
    )
