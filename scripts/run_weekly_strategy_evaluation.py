from __future__ import annotations

import json
import sqlite3
import sys
from dataclasses import asdict, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.db.init_db import init_db
from config.settings import load_settings
from engine.runtime_diagnosis import load_runtime_diagnosis
from engine.signal_runner import (
    _build_signal,
    _load_stock_frame,
    fetch_core_universe,
)
from engine.strategy_evaluation import (
    StrategyEvaluationResult,
    StrategyMetricInput,
    finalize_strategy_score,
)
from engine.strategy_evaluation_store import StrategyEvaluationStore
from engine.strategy_registry import StrategyDefinition, StrategyRegistry
from engine.strategy_top10_selection import build_top10_proposal, rank_results

CANDIDATE_POOL_PATH = PROJECT_ROOT / "config" / "strategy_candidate_pool.json"
FALLBACK_CATALOG_PATH = PROJECT_ROOT / "config" / "strategy_catalog.json"
DEFAULT_WINDOW_SIZE = 180
DEFAULT_TOP10_LIMIT = 10
BLOCKING_DIAGNOSIS_CODES = {"market_data_stale"}


def _resolve_run_date(run_date: str | None = None) -> str:
    return run_date or datetime.now().strftime("%Y%m%d")


def _load_catalog_strategy_ids(path: Path) -> list[str]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    if not isinstance(payload, list):
        return []
    return [str(item.get("strategy_id") or "") for item in payload if item.get("strategy_id")]


def _resolve_window_dates(
    market_db_path: str | Path,
    *,
    window_end: str,
    window_size: int = DEFAULT_WINDOW_SIZE,
) -> tuple[str, str]:
    conn = sqlite3.connect(str(market_db_path))
    try:
        rows = conn.execute(
            """
            select distinct trade_date
            from stock_daily
            where trade_date <= ?
            order by trade_date desc
            limit ?
            """,
            (window_end, window_size),
        ).fetchall()
    finally:
        conn.close()

    trade_dates = [str(row[0]) for row in rows if row and row[0]]
    if trade_dates:
        return trade_dates[-1], trade_dates[0]

    end_dt = datetime.strptime(window_end, "%Y%m%d")
    start_dt = end_dt - timedelta(days=window_size - 1)
    return start_dt.strftime("%Y%m%d"), window_end


def _resolve_window_end(
    *,
    run_date: str,
    diagnosis: dict[str, Any],
    market_db_path: str | Path,
) -> str:
    market_latest_trade_date = str(diagnosis.get("market_latest_trade_date") or "")
    if market_latest_trade_date:
        return market_latest_trade_date

    conn = sqlite3.connect(str(market_db_path))
    try:
        row = conn.execute("select max(trade_date) from stock_daily").fetchone()
    finally:
        conn.close()

    if row and row[0]:
        return str(row[0])
    return run_date


def _entry_index(frame, signal_index: int) -> int | None:
    next_index = signal_index + 1
    if next_index >= len(frame):
        return None
    return next_index


def _should_exit(
    strategy: StrategyDefinition,
    *,
    frame,
    index: int,
    entry_close: float,
    peak_close: float,
) -> bool:
    row = frame.iloc[index]
    sell_kind = strategy.sell_kind
    params = strategy.params or {}
    current_close = float(row["close"])
    atr14 = float(row.get("atr14") or 0.0)

    if sell_kind == "double_ma":
        fast = float(row.get(f"ma{int(params.get('fast', 5))}") or 0.0)
        slow = float(row.get(f"ma{int(params.get('slow', 60))}") or 0.0)
        return fast > 0 and slow > 0 and fast < slow

    if sell_kind == "close_atr":
        close_atr_n = float(params.get("close_atr_n", 1.5) or 1.5)
        return atr14 > 0 and (peak_close - current_close) >= close_atr_n * atr14

    if sell_kind == "pre_atr":
        pre_atr_n = float(params.get("pre_atr_n", 1.0) or 1.0)
        return atr14 > 0 and (entry_close - current_close) >= pre_atr_n * atr14

    return False


def _simulate_trade(
    strategy: StrategyDefinition,
    *,
    frame,
    signal_index: int,
) -> dict[str, float | int] | None:
    entry_index = _entry_index(frame, signal_index)
    if entry_index is None:
        return None

    entry_row = frame.iloc[entry_index]
    entry_close = float(entry_row["close"])
    peak_close = entry_close
    max_drawdown_pct = 0.0
    exit_index = len(frame) - 1

    for index in range(entry_index, len(frame)):
        current_close = float(frame.iloc[index]["close"])
        peak_close = max(peak_close, current_close)
        if peak_close > 0:
            drawdown_pct = min(0.0, current_close / peak_close - 1.0)
            max_drawdown_pct = min(max_drawdown_pct, drawdown_pct)
        if index == entry_index:
            continue
        if _should_exit(
            strategy,
            frame=frame,
            index=index,
            entry_close=entry_close,
            peak_close=peak_close,
        ):
            exit_index = index
            break

    exit_close = float(frame.iloc[exit_index]["close"])
    return {
        "return_pct": round(exit_close / entry_close - 1.0, 6),
        "holding_days": max(1, exit_index - entry_index + 1),
        "max_drawdown_pct": round(abs(max_drawdown_pct), 6),
        "exit_index": exit_index,
    }


def _empty_result(strategy: StrategyDefinition) -> StrategyEvaluationResult:
    return finalize_strategy_score(
        StrategyMetricInput(
            strategy_id=strategy.strategy_id,
            strategy_name=strategy.strategy_name,
            return_pct=-0.15,
            win_rate=0.0,
            max_drawdown_pct=0.25,
            trade_count=0,
            avg_holding_days=0.0,
            avg_trade_return_pct=0.0,
        ),
        min_trade_count=5,
    )


def _aggregate_strategy_result(
    strategy: StrategyDefinition,
    trades: list[dict[str, float | int]],
) -> StrategyEvaluationResult:
    if not trades:
        result = _empty_result(strategy)
        return replace(result, composite_score=round(result.composite_score * strategy.priority_weight, 6))

    trade_returns = [float(item["return_pct"]) for item in trades]
    holding_days = [float(item["holding_days"]) for item in trades]
    max_drawdowns = [float(item["max_drawdown_pct"]) for item in trades]

    compounded_return = 1.0
    for return_pct in trade_returns:
        compounded_return *= 1.0 + return_pct

    trade_count = len(trade_returns)
    positive_trade_count = sum(1 for return_pct in trade_returns if return_pct > 0)
    result = finalize_strategy_score(
        StrategyMetricInput(
            strategy_id=strategy.strategy_id,
            strategy_name=strategy.strategy_name,
            return_pct=round(compounded_return - 1.0, 6),
            win_rate=round(positive_trade_count / trade_count, 6),
            max_drawdown_pct=round(max(max_drawdowns), 6),
            trade_count=trade_count,
            avg_holding_days=round(sum(holding_days) / trade_count, 6),
            avg_trade_return_pct=round(sum(trade_returns) / trade_count, 6),
        ),
        min_trade_count=5,
    )
    return replace(result, composite_score=round(result.composite_score * strategy.priority_weight, 6))


def evaluate_candidate_pool(
    *,
    registry: StrategyRegistry,
    market_db_path: str | Path,
    window_start: str,
    window_end: str,
) -> list[StrategyEvaluationResult]:
    universe = fetch_core_universe(market_db_path, top_n=10, lookback_days=60)
    strategies = registry.enabled()
    trades_by_strategy: dict[str, list[dict[str, float | int]]] = {
        strategy.strategy_id: [] for strategy in strategies
    }

    conn = sqlite3.connect(str(market_db_path))
    try:
        for stock_code, stock_name in universe:
            frame = _load_stock_frame(conn, stock_code, window_end, lookback_days=320)
            if frame.empty:
                continue

            first_signal_index = None
            for index, trade_date in enumerate(frame["trade_date"].tolist()):
                trade_date_text = str(trade_date)
                if trade_date_text >= window_start:
                    first_signal_index = index
                    break
            if first_signal_index is None:
                continue

            start_index = max(59, first_signal_index)
            for strategy in strategies:
                signal_index = start_index
                while signal_index < len(frame) - 1:
                    trade_date_text = str(frame.iloc[signal_index]["trade_date"])
                    if trade_date_text > window_end:
                        break

                    signal = _build_signal(
                        strategy,
                        stock_code,
                        stock_name,
                        frame.iloc[: signal_index + 1].copy(),
                    )
                    if signal is None:
                        signal_index += 1
                        continue

                    trade_result = _simulate_trade(
                        strategy,
                        frame=frame,
                        signal_index=signal_index,
                    )
                    if trade_result is None:
                        signal_index += 1
                        continue

                    trades_by_strategy[strategy.strategy_id].append(trade_result)
                    signal_index = int(trade_result["exit_index"]) + 1
    finally:
        conn.close()

    return [
        _aggregate_strategy_result(
            strategy,
            trades_by_strategy.get(strategy.strategy_id, []),
        )
        for strategy in strategies
    ]


def run_weekly_strategy_evaluation(run_date: str | None = None) -> dict[str, Any]:
    settings = load_settings()
    init_db(settings.app_db_path)
    effective_run_date = _resolve_run_date(run_date)
    diagnosis = load_runtime_diagnosis(
        app_db_path=settings.app_db_path,
        market_db_path=settings.market_db_path,
        run_date=effective_run_date,
    )
    if str(diagnosis.get("diagnosis_code") or "") in BLOCKING_DIAGNOSIS_CODES:
        return {
            "status": "blocked",
            "run_date": effective_run_date,
            "reason": str(diagnosis.get("diagnosis_code") or "blocked"),
            "message": str(diagnosis.get("diagnosis_label") or ""),
            "diagnosis": diagnosis,
        }

    store = StrategyEvaluationStore(settings.app_db_path)
    registry = StrategyRegistry.load_from_file(CANDIDATE_POOL_PATH)
    active_top10 = store.load_latest_confirmed_top10() or _load_catalog_strategy_ids(
        FALLBACK_CATALOG_PATH
    )
    window_end = _resolve_window_end(
        run_date=effective_run_date,
        diagnosis=diagnosis,
        market_db_path=settings.market_db_path,
    )
    window_start, normalized_window_end = _resolve_window_dates(
        settings.market_db_path,
        window_end=window_end,
    )

    previous_ranks = {
        strategy_id: index for index, strategy_id in enumerate(active_top10, start=1)
    }

    try:
        evaluated = evaluate_candidate_pool(
            registry=registry,
            market_db_path=settings.market_db_path,
            window_start=window_start,
            window_end=normalized_window_end,
        )
        ranked = rank_results(evaluated, previous_ranks=previous_ranks)
        proposal = build_top10_proposal(
            ranked,
            current_ids=active_top10,
            limit=DEFAULT_TOP10_LIMIT,
        )
        run_id = store.create_run(
            run_date=effective_run_date,
            window_start=window_start,
            window_end=normalized_window_end,
            status="ready",
            is_success=True,
            summary_text=proposal.summary_text,
        )
        store.save_results(run_id, [asdict(item) for item in ranked])
        snapshot_id = store.save_snapshot(
            run_id,
            active_top10=active_top10,
            candidate_top10=proposal.candidate_ids,
            keep_list=proposal.keep_list,
            add_list=proposal.add_list,
            drop_list=proposal.drop_list,
            summary_text=proposal.summary_text,
        )
    except Exception as exc:
        run_id = store.create_run(
            run_date=effective_run_date,
            window_start=window_start,
            window_end=normalized_window_end,
            status="failed",
            is_success=False,
            failure_reason=repr(exc),
            summary_text="",
        )
        return {
            "status": "failed",
            "run_date": effective_run_date,
            "run_id": run_id,
            "reason": "evaluation_failed",
            "message": repr(exc),
            "diagnosis": diagnosis,
        }

    return {
        "status": "ready",
        "run_date": effective_run_date,
        "run_id": run_id,
        "snapshot_id": snapshot_id,
        "window_start": window_start,
        "window_end": normalized_window_end,
        "active_top10_count": len(active_top10),
        "candidate_top10_count": len(proposal.candidate_ids),
        "summary_text": proposal.summary_text,
        "diagnosis": diagnosis,
    }


if __name__ == "__main__":
    print(json.dumps(run_weekly_strategy_evaluation(), ensure_ascii=False, indent=2))
