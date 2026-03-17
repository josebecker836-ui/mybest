from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass
class RecommendationPositionState:
    id: int | None
    stock_code: str
    stock_name: str
    strategy_bundle: str
    open_trade_date: str
    open_action: str
    open_price: float
    current_status: str
    close_trade_date: str
    close_action: str
    close_price: float
    close_reason: str
    is_closed: bool


def load_open_positions(app_db_path: str | Path) -> dict[str, RecommendationPositionState]:
    conn = sqlite3.connect(str(app_db_path))
    try:
        rows = conn.execute(
            """
            select id, stock_code, stock_name, strategy_bundle, open_trade_date, open_action, open_price,
                   current_status, close_trade_date, close_action, close_price, close_reason, is_closed
            from recommendation_positions
            where is_closed = 0
            """
        ).fetchall()
        result = {}
        for row in rows:
            state = RecommendationPositionState(
                id=row[0],
                stock_code=row[1],
                stock_name=row[2],
                strategy_bundle=row[3],
                open_trade_date=row[4],
                open_action=row[5],
                open_price=float(row[6]),
                current_status=row[7],
                close_trade_date=row[8] or "",
                close_action=row[9] or "",
                close_price=float(row[10] or 0.0),
                close_reason=row[11] or "",
                is_closed=bool(row[12]),
            )
            result[state.stock_code] = state
        return result
    finally:
        conn.close()


def load_effective_open_positions(
    app_db_path: str | Path,
    trade_date: str,
) -> dict[str, RecommendationPositionState]:
    conn = sqlite3.connect(str(app_db_path))
    try:
        rows = conn.execute(
            """
            select id, stock_code, stock_name, strategy_bundle, open_trade_date, open_action, open_price,
                   current_status, close_trade_date, close_action, close_price, close_reason, is_closed
            from recommendation_positions
            where open_trade_date < ?
              and (
                    is_closed = 0
                    or close_trade_date = ''
                    or close_trade_date is null
                    or close_trade_date >= ?
                  )
            """
            ,
            (trade_date, trade_date),
        ).fetchall()
        result = {}
        for row in rows:
            state = RecommendationPositionState(
                id=row[0],
                stock_code=row[1],
                stock_name=row[2],
                strategy_bundle=row[3],
                open_trade_date=row[4],
                open_action=row[5],
                open_price=float(row[6]),
                current_status=row[7],
                close_trade_date=row[8] or "",
                close_action=row[9] or "",
                close_price=float(row[10] or 0.0),
                close_reason=row[11] or "",
                is_closed=bool(row[12]),
            )
            result[state.stock_code] = state
        return result
    finally:
        conn.close()


def upsert_position(
    app_db_path: str | Path,
    stock_code: str,
    stock_name: str,
    strategy_bundle: str,
    trade_date: str,
    action: str,
    reference_price: float,
    merge_reason: str,
) -> RecommendationPositionState:
    open_positions = load_open_positions(app_db_path)
    conn = sqlite3.connect(str(app_db_path))
    try:
        if stock_code not in open_positions and action in {"买入", "加仓"}:
            cur = conn.execute(
                """
                insert into recommendation_positions
                (stock_code, stock_name, strategy_bundle, open_trade_date, open_action, open_price,
                 current_status, close_trade_date, close_action, close_price, close_reason, is_closed)
                values (?, ?, ?, ?, ?, ?, ?, '', '', 0, '', 0)
                """,
                (stock_code, stock_name, strategy_bundle, trade_date, action, reference_price, action),
            )
            conn.commit()
            return RecommendationPositionState(
                id=cur.lastrowid,
                stock_code=stock_code,
                stock_name=stock_name,
                strategy_bundle=strategy_bundle,
                open_trade_date=trade_date,
                open_action=action,
                open_price=reference_price,
                current_status=action,
                close_trade_date="",
                close_action="",
                close_price=0.0,
                close_reason="",
                is_closed=False,
            )

        if stock_code in open_positions:
            position = open_positions[stock_code]
            if action in {"卖出", "减仓"}:
                conn.execute(
                    """
                    update recommendation_positions
                    set current_status = ?, close_trade_date = ?, close_action = ?, close_price = ?, close_reason = ?, is_closed = 1
                    where id = ?
                    """,
                    (action, trade_date, action, reference_price, merge_reason, position.id),
                )
                conn.commit()
                position.current_status = action
                position.close_trade_date = trade_date
                position.close_action = action
                position.close_price = reference_price
                position.close_reason = merge_reason
                position.is_closed = True
                return position

            conn.execute(
                "update recommendation_positions set current_status = ?, strategy_bundle = ? where id = ?",
                (action, strategy_bundle, position.id),
            )
            conn.commit()
            position.current_status = action
            position.strategy_bundle = strategy_bundle
            return position

        return RecommendationPositionState(
            id=None,
            stock_code=stock_code,
            stock_name=stock_name,
            strategy_bundle=strategy_bundle,
            open_trade_date=trade_date,
            open_action=action,
            open_price=reference_price,
            current_status=action,
            close_trade_date="",
            close_action="",
            close_price=0.0,
            close_reason="",
            is_closed=False,
        )
    finally:
        conn.close()
