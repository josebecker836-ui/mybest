from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


LEVEL_LABELS = {
    "normal": "普通",
    "important": "重要",
    "red": "标红",
}

RUN_STATUS_LABELS = {
    "success": "抓取成功",
    "partial_success": "部分成功",
    "failed": "抓取失败",
    "running": "抓取中",
    "idle": "尚未运行",
}

HIGHLIGHT_REASON_LABELS = {
    "severity_upgrade": "风险等级升级，已立即推送",
    "matched_red_rules": "命中标红规则，建议优先关注",
    "matched_important_rules": "命中重要规则，已进入重点池",
    "captured_signal": "已捕获异动信号",
}


def _connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    candidate = str(value).strip()
    if not candidate:
        return None
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        return None


def _display_time(value: str | None) -> str:
    parsed = _parse_datetime(value)
    if parsed is not None:
        return parsed.strftime("%Y-%m-%d %H:%M")
    return str(value or "")


def _level_label(level: str) -> str:
    return LEVEL_LABELS.get(level, level or "未知")


def _run_status_label(status: str) -> str:
    return RUN_STATUS_LABELS.get(status, status or "未知")


def _highlight_reason_label(reason: str) -> str:
    return HIGHLIGHT_REASON_LABELS.get(reason, reason or "已进入监控列表")


def load_news_dashboard_summary(db_path: str | Path) -> dict[str, Any]:
    conn = _connect(db_path)
    try:
        red_count = int(
            conn.execute(
                "select count(*) from news_clusters where importance_level = 'red'"
            ).fetchone()[0]
        )
        important_count = int(
            conn.execute(
                "select count(*) from news_clusters where importance_level in ('important', 'red')"
            ).fetchone()[0]
        )
        latest_cluster = conn.execute(
            """
            select
              nc.id,
              nc.representative_title,
              nc.importance_level,
              nc.highlight_reason,
              nc.last_seen_at,
              nc.source_count,
              (
                select ni.url
                from news_item_cluster_links nicl
                join news_items ni on ni.id = nicl.item_id
                where nicl.cluster_id = nc.id
                order by ni.fetched_at desc, ni.id desc
                limit 1
              ) as latest_url
            from news_clusters nc
            order by nc.last_seen_at desc, nc.id desc
            limit 1
            """
        ).fetchone()
        latest_run = conn.execute(
            """
            select run_status, completed_at, fetched_source_count, error_count
            from news_fetch_runs
            order by id desc
            limit 1
            """
        ).fetchone()
        enabled_sources = int(
            conn.execute("select count(*) from news_sources where enabled = 1").fetchone()[0]
        )
        return {
            "red_count": red_count,
            "important_count": important_count,
            "active_source_count": enabled_sources,
            "last_fetch_time": _display_time(latest_run["completed_at"]) if latest_run else "",
            "run_status": latest_run["run_status"] if latest_run else "idle",
            "run_status_label": _run_status_label(latest_run["run_status"]) if latest_run else _run_status_label("idle"),
            "last_run_error_count": int(latest_run["error_count"]) if latest_run else 0,
            "latest_title": latest_cluster["representative_title"] if latest_cluster else "",
            "latest_level": latest_cluster["importance_level"] if latest_cluster else "normal",
            "latest_level_label": _level_label(latest_cluster["importance_level"]) if latest_cluster else _level_label("normal"),
            "latest_highlight_reason": _highlight_reason_label(latest_cluster["highlight_reason"]) if latest_cluster else "",
            "latest_url": latest_cluster["latest_url"] if latest_cluster else "",
            "latest_source_count": int(latest_cluster["source_count"]) if latest_cluster else 0,
        }
    finally:
        conn.close()


def build_news_page_context(
    db_path: str | Path,
    *,
    level: str = "all",
    source: str = "",
    keyword: str = "",
) -> dict[str, Any]:
    level_value = level if level in {"all", "normal", "important", "red"} else "all"
    source_value = source.strip()
    keyword_value = keyword.strip()

    conn = _connect(db_path)
    try:
        red_rows = conn.execute(
            """
            select
              nc.id,
              nc.representative_title,
              nc.highlight_reason,
              nc.source_count,
              nc.last_seen_at,
              nc.last_pushed_at,
              (
                select ni.url
                from news_item_cluster_links nicl
                join news_items ni on ni.id = nicl.item_id
                where nicl.cluster_id = nc.id
                order by ni.fetched_at desc, ni.id desc
                limit 1
              ) as latest_url
            from news_clusters nc
            where nc.importance_level = 'red'
            order by nc.last_seen_at desc, nc.id desc
            limit 6
            """
        ).fetchall()

        filters: list[str] = []
        params: list[Any] = []
        if level_value != "all":
            filters.append("ni.importance_level = ?")
            params.append(level_value)
        if source_value:
            filters.append("ns.source_key = ?")
            params.append(source_value)
        if keyword_value:
            filters.append("(ni.title like ? or ni.summary like ? or nc.representative_title like ?)")
            params.extend([f"%{keyword_value}%", f"%{keyword_value}%", f"%{keyword_value}%"])
        where_sql = f"where {' and '.join(filters)}" if filters else ""

        stream_rows = conn.execute(
            f"""
            select
              ni.id,
              ni.title,
              ni.summary,
              ni.url,
              ni.importance_level,
              ni.push_status,
              ni.fetched_at,
              ns.source_key,
              ns.source_name,
              coalesce(nc.highlight_reason, '') as highlight_reason,
              coalesce(nc.source_count, 1) as cluster_source_count
            from news_items ni
            join news_sources ns on ns.id = ni.source_id
            left join news_item_cluster_links nicl on nicl.item_id = ni.id
            left join news_clusters nc on nc.id = nicl.cluster_id
            {where_sql}
            order by ni.fetched_at desc, ni.id desc
            limit 24
            """,
            params,
        ).fetchall()

        cluster_rows = conn.execute(
            """
            select
              nc.id,
              nc.representative_title,
              nc.importance_level,
              nc.highlight_reason,
              nc.source_count,
              nc.item_count,
              nc.last_seen_at,
              nc.last_pushed_at,
              (
                select ni.url
                from news_item_cluster_links nicl
                join news_items ni on ni.id = nicl.item_id
                where nicl.cluster_id = nc.id
                order by ni.fetched_at desc, ni.id desc
                limit 1
              ) as latest_url
            from news_clusters nc
            order by nc.last_seen_at desc, nc.id desc
            limit 8
            """
        ).fetchall()

        source_rows = conn.execute(
            """
            select source_key, source_name
            from news_sources
            where enabled = 1
            order by source_name asc
            """
        ).fetchall()
        latest_run = conn.execute(
            """
            select id, run_status, completed_at, fetched_source_count, new_item_count, new_cluster_count, push_count, error_count
            from news_fetch_runs
            order by id desc
            limit 1
            """
        ).fetchone()

        failed_sources = 0
        success_sources = 0
        if latest_run:
            failed_sources = int(
                conn.execute(
                    """
                    select count(*)
                    from news_fetch_run_sources
                    where run_id = ? and fetch_status = 'failed'
                    """,
                    (latest_run["id"],),
                ).fetchone()[0]
            )
            success_sources = int(
                conn.execute(
                    """
                    select count(*)
                    from news_fetch_run_sources
                    where run_id = ? and fetch_status = 'success'
                    """,
                    (latest_run["id"],),
                ).fetchone()[0]
            )

        totals = {
            "sources": int(conn.execute("select count(*) from news_sources where enabled = 1").fetchone()[0]),
            "clusters": int(conn.execute("select count(*) from news_clusters").fetchone()[0]),
            "items": int(conn.execute("select count(*) from news_items").fetchone()[0]),
            "red_clusters": int(
                conn.execute("select count(*) from news_clusters where importance_level = 'red'").fetchone()[0]
            ),
        }

        red_alerts = [
            {
                "title": row["representative_title"],
                "highlight_reason": row["highlight_reason"],
                "highlight_reason_label": _highlight_reason_label(row["highlight_reason"]),
                "source_count": int(row["source_count"]),
                "last_seen_at_display": _display_time(row["last_seen_at"]),
                "last_pushed_at_display": _display_time(row["last_pushed_at"]),
                "latest_url": row["latest_url"] or "",
            }
            for row in red_rows
        ]
        stream_items = [
            {
                "title": row["title"],
                "summary": row["summary"],
                "url": row["url"],
                "level": row["importance_level"],
                "level_label": _level_label(row["importance_level"]),
                "push_status": row["push_status"],
                "push_status_label": "已推送" if row["push_status"] == "sent" else "待推送",
                "fetched_at_display": _display_time(row["fetched_at"]),
                "source_key": row["source_key"],
                "source_name": row["source_name"],
                "highlight_reason_label": _highlight_reason_label(row["highlight_reason"]),
                "cluster_source_count": int(row["cluster_source_count"]),
            }
            for row in stream_rows
        ]
        cluster_cards = [
            {
                "title": row["representative_title"],
                "level": row["importance_level"],
                "level_label": _level_label(row["importance_level"]),
                "highlight_reason_label": _highlight_reason_label(row["highlight_reason"]),
                "source_count": int(row["source_count"]),
                "item_count": int(row["item_count"]),
                "last_seen_at_display": _display_time(row["last_seen_at"]),
                "last_pushed_at_display": _display_time(row["last_pushed_at"]),
                "latest_url": row["latest_url"] or "",
            }
            for row in cluster_rows
        ]
        source_options = [
            {"source_key": row["source_key"], "source_name": row["source_name"]}
            for row in source_rows
        ]

        return {
            "summary": load_news_dashboard_summary(db_path),
            "selected_level": level_value,
            "selected_source": source_value,
            "keyword": keyword_value,
            "source_options": source_options,
            "red_alerts": red_alerts,
            "stream_items": stream_items,
            "cluster_cards": cluster_cards,
            "status": {
                "run_status": latest_run["run_status"] if latest_run else "idle",
                "run_status_label": _run_status_label(latest_run["run_status"]) if latest_run else _run_status_label("idle"),
                "last_fetch_time": _display_time(latest_run["completed_at"]) if latest_run else "",
                "fetched_source_count": int(latest_run["fetched_source_count"]) if latest_run else 0,
                "new_item_count": int(latest_run["new_item_count"]) if latest_run else 0,
                "new_cluster_count": int(latest_run["new_cluster_count"]) if latest_run else 0,
                "push_count": int(latest_run["push_count"]) if latest_run else 0,
                "error_count": int(latest_run["error_count"]) if latest_run else 0,
                "successful_sources": success_sources,
                "failed_sources": failed_sources,
                "total_sources": totals["sources"],
                "total_clusters": totals["clusters"],
                "total_items": totals["items"],
                "red_cluster_count": totals["red_clusters"],
            },
        }
    finally:
        conn.close()
