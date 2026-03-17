from __future__ import annotations

from collections.abc import Mapping
from typing import Any


WINDOWS = ("1d", "3d", "5d", "10d", "20d")


def match_recommendation_positions(
    merged_rows: list[dict[str, object]],
    position_rows: list[dict[str, object]],
) -> dict[tuple[str, str], dict[str, object] | None]:
    positions_by_stock: dict[str, list[dict[str, object]]] = {}
    for raw_row in position_rows:
        row = dict(raw_row)
        stock_code = str(row.get("stock_code") or "")
        if not stock_code:
            continue
        positions_by_stock.setdefault(stock_code, []).append(row)

    matched: dict[tuple[str, str], dict[str, object] | None] = {}
    for raw_merged in merged_rows:
        merged = dict(raw_merged)
        trade_date = str(merged.get("trade_date") or "")
        stock_code = str(merged.get("stock_code") or "")
        position_rows_for_stock = positions_by_stock.get(stock_code, [])

        matched_position = _find_position_by_id(
            position_rows_for_stock,
            position_id=_to_int(merged.get("position_id")),
        )
        if matched_position is None:
            matched_position = _find_position_by_open_trade_date(
                position_rows_for_stock,
                open_trade_date=str(merged.get("open_trade_date") or ""),
            )
        if matched_position is None:
            matched_position = _pick_effective_position(
                position_rows_for_stock,
                trade_date=trade_date,
            )
        if matched_position is None and len(position_rows_for_stock) == 1:
            matched_position = position_rows_for_stock[0]

        matched[(trade_date, stock_code)] = matched_position

    return matched


def build_history_overview_metrics(history_items: list[dict[str, object]]) -> dict[str, object]:
    status_counts = {
        "tracking": 0,
        "closed": 0,
        "pending_snapshot": 0,
        "pending_review": 0,
    }
    window_metrics = {
        tag: {
            "sample_count": 0,
            "win_rate": 0.0,
            "average_return_pct": 0.0,
            "average_max_drawdown_pct": 0.0,
        }
        for tag in WINDOWS
    }
    window_totals = {
        tag: {"wins": 0, "return_sum": 0.0, "drawdown_sum": 0.0}
        for tag in WINDOWS
    }

    for raw_item in history_items:
        item = dict(raw_item)
        status_code = _derive_history_status_code(item)
        if status_code in status_counts:
            status_counts[status_code] += 1

        snapshot_map = _mapping_dict(item.get("snapshot_map"))
        for tag in WINDOWS:
            snapshot = _mapping_dict(snapshot_map.get(tag))
            if "return_pct" not in snapshot or "max_drawdown_pct" not in snapshot:
                continue
            return_pct = float(snapshot.get("return_pct") or 0.0)
            max_drawdown_pct = float(snapshot.get("max_drawdown_pct") or 0.0)
            window_metrics[tag]["sample_count"] += 1
            window_totals[tag]["return_sum"] += return_pct
            window_totals[tag]["drawdown_sum"] += max_drawdown_pct
            if return_pct > 0:
                window_totals[tag]["wins"] += 1

    for tag in WINDOWS:
        sample_count = int(window_metrics[tag]["sample_count"])
        if sample_count <= 0:
            continue
        window_metrics[tag]["win_rate"] = round(window_totals[tag]["wins"] / sample_count, 6)
        window_metrics[tag]["average_return_pct"] = round(
            window_totals[tag]["return_sum"] / sample_count,
            6,
        )
        window_metrics[tag]["average_max_drawdown_pct"] = round(
            window_totals[tag]["drawdown_sum"] / sample_count,
            6,
        )

    return {
        "status_counts": status_counts,
        "window_metrics": window_metrics,
    }


def build_stock_lifecycle_summary(
    *,
    latest_position: dict[str, object] | None,
    latest_review: dict[str, object] | None,
    snapshot_map: dict[str, dict[str, object]],
) -> dict[str, object]:
    normalized_snapshot_map = {
        tag: dict(value)
        for tag, value in snapshot_map.items()
        if isinstance(value, Mapping)
    }
    if latest_review is not None:
        review = dict(latest_review)
        return {
            "current_status_code": "closed",
            "holding_days": int(review.get("holding_days") or 0),
            "current_or_final_return_pct": float(review.get("return_pct") or 0.0),
            "max_runup_pct": float(review.get("max_runup_pct") or 0.0),
            "max_drawdown_pct": float(review.get("max_drawdown_pct") or 0.0),
            "snapshot_map": normalized_snapshot_map,
            "review_outcome_label": str(review.get("outcome_label") or ""),
            "has_review": True,
        }

    position = dict(latest_position or {})
    latest_snapshot = _pick_latest_snapshot(normalized_snapshot_map)
    return {
        "current_status_code": _derive_position_status_code(position, latest_snapshot),
        "holding_days": int((latest_snapshot or {}).get("holding_days") or 0),
        "current_or_final_return_pct": float((latest_snapshot or {}).get("return_pct") or 0.0),
        "max_runup_pct": float((latest_snapshot or {}).get("max_runup_pct") or 0.0),
        "max_drawdown_pct": float((latest_snapshot or {}).get("max_drawdown_pct") or 0.0),
        "snapshot_map": normalized_snapshot_map,
        "review_outcome_label": "",
        "has_review": False,
    }


def build_history_page_analytics(
    *,
    merged_rows: list[Any],
    position_rows: list[Any],
    snapshot_rows: list[Any],
    review_rows: list[Any],
) -> dict[str, object]:
    normalized_merged_rows = [dict(row) for row in merged_rows]
    normalized_position_rows = [dict(row) for row in position_rows]
    matched_positions = match_recommendation_positions(
        normalized_merged_rows,
        normalized_position_rows,
    )
    snapshots_by_position = _group_snapshots_by_position(snapshot_rows)
    reviews_by_position = _group_reviews_by_position(review_rows)

    history_items: list[dict[str, object]] = []
    for merged in normalized_merged_rows:
        trade_date = str(merged.get("trade_date") or "")
        stock_code = str(merged.get("stock_code") or "")
        matched_position = matched_positions.get((trade_date, stock_code))
        position_id = _to_int((matched_position or {}).get("id"))
        snapshot_map = snapshots_by_position.get(position_id or -1, {})
        latest_review = reviews_by_position.get(position_id or -1)
        current_status_code = _resolve_history_item_status(
            position=matched_position,
            snapshot_map=snapshot_map,
            latest_review=latest_review,
        )
        history_items.append(
            {
                **merged,
                "position_id": position_id,
                "matched_position": matched_position,
                "snapshot_map": snapshot_map,
                "latest_review": latest_review,
                "current_status_code": current_status_code,
                "has_review": latest_review is not None,
                "stock_name": str(
                    merged.get("stock_name")
                    or (matched_position or {}).get("stock_name")
                    or ""
                ),
            }
        )

    overview = build_history_overview_metrics(history_items)
    return {
        "history_items": history_items,
        "overview": overview,
    }


def build_stock_detail_analytics(
    *,
    position_rows: list[Any],
    snapshot_rows: list[Any],
    review_rows: list[Any],
) -> dict[str, object]:
    normalized_positions = [dict(row) for row in position_rows]
    snapshots_by_position = _group_snapshots_by_position(snapshot_rows)
    reviews_by_position = _group_reviews_by_position(review_rows)

    latest_position = normalized_positions[0] if normalized_positions else None
    latest_position_id = _to_int((latest_position or {}).get("id"))
    latest_snapshot_map = snapshots_by_position.get(latest_position_id or -1, {})
    latest_review = reviews_by_position.get(latest_position_id or -1)

    recommendation_history = []
    for position in normalized_positions:
        position_id = _to_int(position.get("id"))
        snapshot_map = snapshots_by_position.get(position_id or -1, {})
        review = reviews_by_position.get(position_id or -1)
        lifecycle_summary = build_stock_lifecycle_summary(
            latest_position=position,
            latest_review=review,
            snapshot_map=snapshot_map,
        )
        recommendation_history.append(
            {
                "position": position,
                "snapshot_map": snapshot_map,
                "review": review,
                "lifecycle_summary": lifecycle_summary,
            }
        )

    return {
        "lifecycle_summary": build_stock_lifecycle_summary(
            latest_position=latest_position,
            latest_review=latest_review,
            snapshot_map=latest_snapshot_map,
        ),
        "recommendation_history": recommendation_history,
    }


def build_review_overview_metrics(review_rows: list[dict[str, object]]) -> dict[str, object]:
    review_count = len(review_rows)
    outcome_counts = {
        "positive": 0,
        "negative": 0,
        "neutral": 0,
    }
    return_sum = 0.0
    drawdown_sum = 0.0

    for raw_row in review_rows:
        row = dict(raw_row)
        outcome_label = str(row.get("outcome_label") or "").lower()
        if outcome_label in outcome_counts:
            outcome_counts[outcome_label] += 1
        return_sum += float(row.get("return_pct") or 0.0)
        drawdown_sum += float(row.get("max_drawdown_pct") or 0.0)

    average_return_pct = 0.0
    average_max_drawdown_pct = 0.0
    if review_count > 0:
        average_return_pct = round(return_sum / review_count, 6)
        average_max_drawdown_pct = round(drawdown_sum / review_count, 6)

    return {
        "review_count": review_count,
        "outcome_counts": outcome_counts,
        "average_return_pct": average_return_pct,
        "average_max_drawdown_pct": average_max_drawdown_pct,
    }


def _find_position_by_id(
    position_rows: list[dict[str, object]],
    *,
    position_id: int | None,
) -> dict[str, object] | None:
    if position_id is None:
        return None
    for row in position_rows:
        if _to_int(row.get("id")) == position_id:
            return row
    return None


def _find_position_by_open_trade_date(
    position_rows: list[dict[str, object]],
    *,
    open_trade_date: str,
) -> dict[str, object] | None:
    if not open_trade_date:
        return None
    for row in position_rows:
        if str(row.get("open_trade_date") or "") == open_trade_date:
            return row
    return None


def _pick_effective_position(
    position_rows: list[dict[str, object]],
    *,
    trade_date: str,
) -> dict[str, object] | None:
    candidates = []
    for row in position_rows:
        open_trade_date = str(row.get("open_trade_date") or "")
        close_trade_date = str(row.get("close_trade_date") or "")
        if open_trade_date and open_trade_date > trade_date:
            continue
        if close_trade_date and close_trade_date < trade_date:
            continue
        candidates.append(row)

    candidates.sort(
        key=lambda item: (
            str(item.get("open_trade_date") or ""),
            _to_int(item.get("id")) or 0,
        ),
        reverse=True,
    )
    return candidates[0] if candidates else None


def _derive_history_status_code(item: dict[str, object]) -> str:
    explicit = str(item.get("current_status_code") or "").strip().lower()
    if explicit:
        return explicit

    latest_review = item.get("latest_review")
    if latest_review:
        return "closed"

    snapshot_map = _mapping_dict(item.get("snapshot_map"))
    position = _mapping_dict(item.get("matched_position") or item.get("latest_position"))
    if bool(position.get("is_closed")):
        return "pending_review"
    if snapshot_map:
        return "tracking"

    return "pending_snapshot"


def _derive_position_status_code(
    position: dict[str, object],
    latest_snapshot: dict[str, object] | None,
) -> str:
    if not position:
        return "pending_snapshot"

    current_status = str(position.get("current_status") or "").strip().lower()
    if bool(position.get("is_closed")) or current_status == "closed":
        return "closed"
    if latest_snapshot is None:
        return "pending_snapshot"
    if current_status in {"buy", "open", "tracking", "买入", "加仓", "观察", "持有"}:
        return "tracking"
    return "tracking"


def _pick_latest_snapshot(snapshot_map: dict[str, dict[str, object]]) -> dict[str, object] | None:
    for tag in reversed(WINDOWS):
        snapshot = snapshot_map.get(tag)
        if snapshot:
            return snapshot
    return None


def _group_snapshots_by_position(snapshot_rows: list[Any]) -> dict[int, dict[str, dict[str, object]]]:
    grouped: dict[int, dict[str, dict[str, object]]] = {}
    for raw_row in snapshot_rows:
        row = dict(raw_row)
        position_id = _to_int(row.get("position_id"))
        window_tag = str(row.get("window_tag") or "")
        if position_id is None or not window_tag:
            continue
        grouped.setdefault(position_id, {})[window_tag] = row
    return grouped


def _group_reviews_by_position(review_rows: list[Any]) -> dict[int, dict[str, object]]:
    grouped: dict[int, dict[str, object]] = {}
    for raw_row in review_rows:
        row = dict(raw_row)
        position_id = _to_int(row.get("position_id"))
        if position_id is None:
            continue
        grouped[position_id] = row
    return grouped


def _resolve_history_item_status(
    *,
    position: dict[str, object] | None,
    snapshot_map: dict[str, dict[str, object]],
    latest_review: dict[str, object] | None,
) -> str:
    if latest_review is not None:
        return "closed"
    if position is not None and bool(position.get("is_closed")):
        return "pending_review"
    if snapshot_map:
        return "tracking"
    return "pending_snapshot"


def _mapping_dict(value: Any) -> dict[str, object]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _to_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    return int(value)
