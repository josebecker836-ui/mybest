from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from config.settings import load_settings


router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def _latest_recommendations():
    settings = load_settings()
    conn = sqlite3.connect(settings.app_db_path)
    try:
        trade_date_row = conn.execute("select max(trade_date) from daily_merged_recommendations").fetchone()
        trade_date = trade_date_row[0] if trade_date_row and trade_date_row[0] else None
        if not trade_date:
            return None, []
        rows = conn.execute(
            """
            select trade_date, stock_code, final_action, total_score, merge_reason, risk_level, priority_rank, triggered_strategy_count
            from daily_merged_recommendations
            where trade_date = ?
            order by priority_rank asc
            """,
            (trade_date,),
        ).fetchall()
        return trade_date, [
            {
                "trade_date": row[0],
                "stock_code": row[1],
                "stock_name": "",
                "final_action": row[2],
                "total_score": row[3],
                "merge_reason": row[4],
                "risk_level": row[5],
                "priority_rank": row[6],
                "triggered_strategy_count": row[7],
            }
            for row in rows
        ]
    finally:
        conn.close()


def _stock_detail(stock_code: str):
    settings = load_settings()
    conn = sqlite3.connect(settings.app_db_path)
    try:
        merged = conn.execute(
            """
            select trade_date, stock_code, final_action, total_score, merge_reason, risk_level, priority_rank, triggered_strategy_count
            from daily_merged_recommendations
            where stock_code = ?
            order by trade_date desc
            limit 1
            """,
            (stock_code,),
        ).fetchone()
        raw_rows = conn.execute(
            """
            select trade_date, strategy_id, raw_action, reason_score, reason_text
            from daily_strategy_signals
            where stock_code = ?
            order by trade_date desc, reason_score desc
            """,
            (stock_code,),
        ).fetchall()
        return merged, raw_rows
    finally:
        conn.close()


def _history_rows():
    settings = load_settings()
    conn = sqlite3.connect(settings.app_db_path)
    try:
        rows = conn.execute(
            """
            select trade_date, stock_code, final_action, total_score, priority_rank, triggered_strategy_count
            from daily_merged_recommendations
            order by trade_date desc, priority_rank asc
            """
        ).fetchall()
        return rows
    finally:
        conn.close()


def _review_rows():
    settings = load_settings()
    conn = sqlite3.connect(settings.app_db_path)
    try:
        rows = conn.execute(
            """
            select position_id, review_status, outcome_label, summary_text
            from recommendation_reviews
            order by id desc
            """
        ).fetchall()
        return rows
    finally:
        conn.close()


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    trade_date, recommendations = _latest_recommendations()
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "trade_date": trade_date,
            "recommendations": recommendations,
        },
    )


@router.get("/stocks/{stock_code}", response_class=HTMLResponse)
def stock_detail(request: Request, stock_code: str):
    merged, raw_rows = _stock_detail(stock_code)
    return templates.TemplateResponse(
        "stock_detail.html",
        {
            "request": request,
            "stock_code": stock_code,
            "merged": merged,
            "raw_rows": raw_rows,
        },
    )


@router.get("/history", response_class=HTMLResponse)
def history_page(request: Request):
    return templates.TemplateResponse(
        "history.html",
        {
            "request": request,
            "history_rows": _history_rows(),
        },
    )


@router.get("/reviews", response_class=HTMLResponse)
def reviews_page(request: Request):
    return templates.TemplateResponse(
        "reviews.html",
        {
            "request": request,
            "review_rows": _review_rows(),
        },
    )
