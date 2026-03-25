from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import load_settings
from engine.action_merger import MergedSignal, RawSignal, merge_signals
from engine.charts import build_stock_chart_payload
from engine.lifecycle import load_open_positions, upsert_position
from engine.performance import write_snapshots
from engine.review_writer import write_review
from engine.signal_runner import (
    fetch_latest_trade_date,
    run_daily_strategy_scan,
    run_monthly_strategy_scan,
)
from engine.strategy_registry import StrategyRegistry
from integrations.feishu.client import FeishuClient
from integrations.feishu.formatter import render_text_batches
from integrations.market_data.update_adapter import run_market_update


def _ensure_reference_price(market_db_path: str | Path, stock_code: str, trade_date: str) -> float:
    conn = sqlite3.connect(str(market_db_path))
    try:
        row = conn.execute(
            "select close from stock_daily where ts_code = ? and trade_date = ?",
            (stock_code, trade_date),
        ).fetchone()
        return float(row[0]) if row else 0.0
    finally:
        conn.close()


def _stock_name_map(market_db_path: str | Path) -> dict[str, str]:
    conn = sqlite3.connect(str(market_db_path))
    try:
        rows = conn.execute("select ts_code, name from stock_basic").fetchall()
        return {row[0]: row[1] for row in rows}
    finally:
        conn.close()


def _persist_raw_signals(app_db_path: str | Path, signals) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        for signal in signals:
            conn.execute(
                """
                insert into daily_strategy_signals
                (trade_date, stock_code, stock_name, strategy_id, raw_action, reason_score, reason_text, chart_payload_path, features_json)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    signal.trade_date,
                    signal.stock_code,
                    signal.stock_name,
                    signal.strategy_id,
                    signal.raw_action,
                    signal.reason_score,
                    signal.reason_text,
                    signal.chart_payload_path,
                    signal.features_json,
                ),
            )
        conn.commit()
    finally:
        conn.close()


def _merge_for_day(signals, market_db_path: str | Path, app_db_path: str | Path):
    names = _stock_name_map(market_db_path)
    open_positions = load_open_positions(app_db_path)
    grouped: dict[str, list] = {}
    for signal in signals:
        grouped.setdefault(signal.stock_code, []).append(signal)

    merged_rows: list[dict] = []
    for stock_code, group in grouped.items():
        raw = [RawSignal(stock_code=item.stock_code, strategy_id=item.strategy_id, raw_action=item.raw_action, reason_score=item.reason_score) for item in group]
        merged = merge_signals(raw)
        has_position = stock_code in open_positions
        final_action = merged.final_action
        if has_position:
            if final_action == "买入":
                final_action = "加仓" if merged.direction_count >= 2 else "持有"
            elif final_action == "观察":
                final_action = "持有"
        else:
            if final_action in {"卖出", "减仓"}:
                final_action = "观察"
        merged_rows.append(
            {
                "trade_date": group[0].trade_date,
                "stock_code": stock_code,
                "stock_name": names.get(stock_code, stock_code),
                "final_action": final_action,
                "priority_rank": 0,
                "triggered_strategy_count": merged.triggered_strategy_count,
                "total_score": merged.total_score,
                "merge_reason": "；".join(sorted({item.reason_text for item in group})),
                "risk_level": "high" if final_action in {"卖出", "减仓"} else "medium" if final_action in {"买入", "加仓"} else "low",
                "strategy_bundle": json.dumps([item.strategy_id for item in group], ensure_ascii=False),
                "strategy_names": [item.strategy_id for item in group],
                "detail_path": f"/stocks/{stock_code}",
            }
        )

    merged_rows.sort(key=lambda item: (item["triggered_strategy_count"], item["total_score"]), reverse=True)
    for index, item in enumerate(merged_rows, start=1):
        item["priority_rank"] = index
    return merged_rows


def _persist_merged(app_db_path: str | Path, merged_rows: list[dict]) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        for item in merged_rows:
            conn.execute(
                """
                insert into daily_merged_recommendations
                (trade_date, stock_code, final_action, total_score, merge_reason, risk_level, priority_rank, triggered_strategy_count)
                values (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["trade_date"],
                    item["stock_code"],
                    item["final_action"],
                    item["total_score"],
                    item["merge_reason"],
                    item["risk_level"],
                    item["priority_rank"],
                    item["triggered_strategy_count"],
                ),
            )
        conn.commit()
    finally:
        conn.close()


def _persist_push_records(app_db_path: str | Path, merged_rows: list[dict], push_count: int) -> None:
    conn = sqlite3.connect(str(app_db_path))
    try:
        trade_date = merged_rows[0]["trade_date"] if merged_rows else ""
        batch_no = 0
        for index in range(0, len(merged_rows), 5):
            batch_no += 1
            batch_rows = merged_rows[index:index + 5]
            cur = conn.execute(
                """
                insert into push_batches (trade_date, batch_no, message_count, push_channel, push_status, payload_snapshot)
                values (?, ?, ?, 'feishu', ?, ?)
                """,
                (
                    trade_date,
                    batch_no,
                    len(batch_rows),
                    "sent" if push_count >= batch_no else "failed",
                    json.dumps(batch_rows, ensure_ascii=False),
                ),
            )
            batch_id = cur.lastrowid
            for item in batch_rows:
                conn.execute(
                    """
                    insert into push_items (batch_id, trade_date, stock_code, final_action, priority_rank, summary_text)
                    values (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        batch_id,
                        trade_date,
                        item["stock_code"],
                        item["final_action"],
                        item["priority_rank"],
                        item["merge_reason"],
                    ),
                )
        conn.commit()
    finally:
        conn.close()


def _update_positions_and_snapshots(settings, merged_rows: list[dict]) -> None:
    for item in merged_rows:
        price = _ensure_reference_price(settings.market_db_path, item["stock_code"], item["trade_date"])
        position = upsert_position(
            settings.app_db_path,
            stock_code=item["stock_code"],
            stock_name=item["stock_name"],
            strategy_bundle=item["strategy_bundle"],
            trade_date=item["trade_date"],
            action=item["final_action"],
            reference_price=price,
            merge_reason=item["merge_reason"],
        )
        if position.id is None:
            continue
        base_price = position.open_price or price or 1.0
        return_pct = (price - base_price) / base_price if base_price else 0.0
        write_snapshots(
            settings.app_db_path,
            position_id=position.id,
            snapshot_date=item["trade_date"],
            holding_days=max(0, 1),
            close_price=price,
            return_pct=return_pct,
            max_runup_pct=max(return_pct, 0.0),
            max_drawdown_pct=min(return_pct, 0.0),
        )
        if position.is_closed:
            write_review(
                settings.app_db_path,
                position_id=position.id,
                review_status="closed",
                outcome_label="positive" if return_pct > 0 else "negative",
                summary_text=f"{item['stock_code']} 在 {item['trade_date']} 因 {item['final_action']} 信号结束跟踪，区间收益 {return_pct * 100:.2f}%。",
            )


def run_daily_job():
    settings = load_settings()
    project_root = PROJECT_ROOT
    strategy_catalog_path = project_root / "config" / "strategy_catalog.json"
    strategy_top_n = int(getattr(settings, "strategy_top_n", 20))
    monthly_buy_kinds = tuple(getattr(settings, "monthly_buy_kinds", ("month_trigger",)))
    copied_script = project_root / "integrations" / "market_data" / "copied_update_data.py"
    update_ok, update_message = run_market_update(copied_script)

    trade_date = fetch_latest_trade_date(settings.market_db_path)
    registry = StrategyRegistry.load_from_file(
        strategy_catalog_path,
        monthly_buy_kinds=monthly_buy_kinds,
    )
    daily_pool = registry.daily_pool(limit=strategy_top_n)
    monthly_pool = registry.monthly_portfolio(limit=strategy_top_n)

    signals = run_daily_strategy_scan(
        settings.market_db_path,
        strategy_catalog_path,
        trade_date,
        strategy_top_n=strategy_top_n,
        monthly_buy_kinds=monthly_buy_kinds,
    )
    monthly_signals = run_monthly_strategy_scan(
        settings.market_db_path,
        strategy_catalog_path,
        trade_date,
        strategy_top_n=strategy_top_n,
        monthly_buy_kinds=monthly_buy_kinds,
    )
    chart_dir = project_root / getattr(settings, "chart_storage_dir", "storage/charts")
    chart_cache: dict[str, str] = {}
    for signal in signals:
        if signal.stock_code not in chart_cache:
            chart_cache[signal.stock_code] = build_stock_chart_payload(
                settings.market_db_path,
                trade_date=signal.trade_date,
                stock_code=signal.stock_code,
                output_dir=chart_dir,
            )
        signal.chart_payload_path = chart_cache[signal.stock_code]
    _persist_raw_signals(settings.app_db_path, signals)
    merged_rows = _merge_for_day(signals, settings.market_db_path, settings.app_db_path)
    _persist_merged(settings.app_db_path, merged_rows)
    _update_positions_and_snapshots(settings, merged_rows)

    batches = render_text_batches(merged_rows)
    push_count = FeishuClient(settings.feishu_webhook).send_batches(batches) if merged_rows else 0
    _persist_push_records(settings.app_db_path, merged_rows, push_count)

    return {
        "update_ok": update_ok,
        "update_message": update_message,
        "trade_date": trade_date,
        "raw_signal_count": len(signals),
        "merged_count": len(merged_rows),
        "push_batches": push_count,
        "daily_pool_size": len(daily_pool),
        "monthly_pool_size": len(monthly_pool),
        "monthly_signal_count": len(monthly_signals),
    }


if __name__ == "__main__":
    print(json.dumps(run_daily_job(), ensure_ascii=False, indent=2))
