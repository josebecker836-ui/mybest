from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from config.settings import load_settings
from engine.news_radar.queries import build_news_page_context, load_news_dashboard_summary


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
            select
              mr.trade_date,
              mr.stock_code,
              coalesce(ds.stock_name, '') as stock_name,
              mr.final_action,
              mr.total_score,
              mr.merge_reason,
              mr.risk_level,
              mr.priority_rank,
              mr.triggered_strategy_count
            from daily_merged_recommendations mr
            left join (
              select trade_date, stock_code, max(stock_name) as stock_name
              from daily_strategy_signals
              group by trade_date, stock_code
            ) ds
              on ds.trade_date = mr.trade_date and ds.stock_code = mr.stock_code
            where mr.trade_date = ?
            order by mr.priority_rank asc
            """,
            (trade_date,),
        ).fetchall()
        return trade_date, [
            {
                "trade_date": row[0],
                "stock_code": row[1],
                "stock_name": row[2],
                "final_action": row[3],
                "total_score": row[4],
                "merge_reason": row[5],
                "risk_level": row[6],
                "priority_rank": row[7],
                "triggered_strategy_count": row[8],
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
            select trade_date, strategy_id, raw_action, reason_score, reason_text, chart_payload_path
            from daily_strategy_signals
            where stock_code = ?
            order by trade_date desc, reason_score desc
            """,
            (stock_code,),
        ).fetchall()
        chart_payload = {}
        chart_path = next((row[5] for row in raw_rows if len(row) > 5 and row[5]), "")
        if chart_path:
            payload_path = Path(chart_path)
            if payload_path.exists():
                chart_payload = json.loads(payload_path.read_text(encoding="utf-8"))
        return merged, raw_rows, chart_payload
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
    settings = load_settings()
    trade_date, recommendations = _latest_recommendations()
    news_radar_summary = load_news_dashboard_summary(
        settings.app_db_path,
        tushare_news_enabled=settings.tushare_news_enabled,
        tushare_token=settings.tushare_token,
    )
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "trade_date": trade_date,
            "recommendations": recommendations,
            "news_radar_summary": news_radar_summary,
        },
    )


@router.get("/stocks/{stock_code}", response_class=HTMLResponse)
def stock_detail(request: Request, stock_code: str):
    merged, raw_rows, chart_payload = _stock_detail(stock_code)
    return templates.TemplateResponse(
        "stock_detail.html",
        {
            "request": request,
            "stock_code": stock_code,
            "merged": merged,
            "raw_rows": raw_rows,
            "chart_payload": json.dumps(chart_payload, ensure_ascii=False),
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


@router.get("/news", response_class=HTMLResponse)
def news_page(
    request: Request,
    level: str = "all",
    source: str = "",
    tier: str = "all",
    region: str = "all",
    access_mode: str = "all",
    keyword: str = "",
):
    settings = load_settings()
    context = build_news_page_context(
        settings.app_db_path,
        level=level,
        source=source,
        tier=tier,
        region=region,
        access_mode=access_mode,
        keyword=keyword,
        tushare_news_enabled=settings.tushare_news_enabled,
        tushare_token=settings.tushare_token,
    )
    return templates.TemplateResponse(
        "news.html",
        {
            "request": request,
            **context,
        },
    )
