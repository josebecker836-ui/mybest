from __future__ import annotations

from dataclasses import dataclass, replace

from engine.strategy_evaluation import StrategyEvaluationResult


@dataclass
class Top10Proposal:
    current_ids: list[str]
    candidate_ids: list[str]
    keep_list: list[str]
    add_list: list[str]
    drop_list: list[str]
    summary_text: str
    candidate_results: list[StrategyEvaluationResult]


def rank_results(
    results: list[StrategyEvaluationResult],
    *,
    previous_ranks: dict[str, int] | None = None,
) -> list[StrategyEvaluationResult]:
    previous_ranks = previous_ranks or {}
    ranked: list[StrategyEvaluationResult] = []
    sorted_results = sorted(
        results,
        key=lambda item: (
            item.composite_score,
            item.win_rate,
            item.trade_count,
            item.strategy_id,
        ),
        reverse=True,
    )
    for index, item in enumerate(sorted_results, start=1):
        previous_rank = previous_ranks.get(item.strategy_id, index)
        ranked.append(
            replace(
                item,
                rank_no=index,
                rank_delta=previous_rank - index,
            )
        )
    return ranked


def build_top10_proposal(
    ranked_results: list[StrategyEvaluationResult],
    *,
    current_ids: list[str],
    limit: int = 10,
) -> Top10Proposal:
    candidate_results = [item for item in ranked_results if item.eligible_for_top10][:limit]
    candidate_ids = [item.strategy_id for item in candidate_results]
    keep_list = [item for item in candidate_ids if item in current_ids]
    add_list = [item for item in candidate_ids if item not in current_ids]
    drop_list = [item for item in current_ids if item not in candidate_ids]
    return Top10Proposal(
        current_ids=list(current_ids),
        candidate_ids=candidate_ids,
        keep_list=keep_list,
        add_list=add_list,
        drop_list=drop_list,
        summary_text=(
            f"建议保留 {len(keep_list)} 条，换入 {len(add_list)} 条，换出 {len(drop_list)} 条"
        ),
        candidate_results=candidate_results,
    )
