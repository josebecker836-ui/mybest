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
    "official_confirmation": "权威来源确认，已升级标红",
    "strong_corroboration": "多源交叉验证，已升级标红",
}
TUSHARE_STATUS_LABELS = {
    "connected": "已连接",
    "success": "已连接",
    "idle": "待抓取",
    "disabled": "已关闭",
    "not_configured": "未配置",
    "permission_denied": "权限不足",
    "failed": "抓取失败",
    "running": "抓取中",
}
SUMMARY_TYPE_LABELS = {
    "pre_open": "盘前命中摘要",
    "post_close": "盘后事件复盘",
}
SUMMARY_SEND_STATUS_LABELS = {
    "sent": "已发送",
    "failed": "发送失败",
    "skipped": "已跳过",
}
VALID_SOURCE_TIERS = {"all", "official", "aggregated", "media"}
VALID_REGIONS = {"all", "domestic", "global"}
VALID_ACCESS_MODES = {"all", "public", "authenticated"}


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


def _tushare_status_label(status: str) -> str:
    return TUSHARE_STATUS_LABELS.get(status, status or "未知")


def _summary_type_label(summary_type: str) -> str:
    return SUMMARY_TYPE_LABELS.get(summary_type, summary_type or "未知")


def _summary_send_status_label(status: str) -> str:
    return SUMMARY_SEND_STATUS_LABELS.get(status, status or "未知")


def _latest_tushare_status(
    conn: sqlite3.Connection,
    *,
    tushare_news_enabled: bool,
    tushare_token: str,
) -> dict[str, str]:
    row = conn.execute(
        """
        select nfrs.fetch_status, nfrs.error_message
        from news_fetch_run_sources nfrs
        join news_sources ns on ns.id = nfrs.source_id
        where ns.source_key like 'tushare-%'
        order by nfrs.created_at desc, nfrs.id desc
        limit 1
        """
    ).fetchone()
    if row:
        status = str(row["fetch_status"] or "").strip() or "idle"
        return {
            "tushare_status": status,
            "tushare_status_label": _tushare_status_label(status),
            "tushare_error_message": str(row["error_message"] or "").strip(),
        }
    if not tushare_news_enabled:
        status = "disabled"
    elif not tushare_token.strip():
        status = "not_configured"
    else:
        status = "connected"
    return {
        "tushare_status": status,
        "tushare_status_label": _tushare_status_label(status),
        "tushare_error_message": "",
    }


def _source_filter_values(
    *,
    source: str,
    tier: str,
    region: str,
    access_mode: str,
    keyword: str,
) -> tuple[str, str, str, str, str]:
    return (
        source.strip(),
        tier if tier in VALID_SOURCE_TIERS else "all",
        region if region in VALID_REGIONS else "all",
        access_mode if access_mode in VALID_ACCESS_MODES else "all",
        keyword.strip(),
    )


def _append_stream_filters(
    filters: list[str],
    params: list[Any],
    *,
    level: str,
    source: str,
    tier: str,
    region: str,
    access_mode: str,
    keyword: str,
) -> None:
    if level != "all":
        filters.append("ni.importance_level = ?")
        params.append(level)
    if source:
        filters.append("ns.source_key = ?")
        params.append(source)
    if tier != "all":
        filters.append("ns.source_tier = ?")
        params.append(tier)
    if region != "all":
        filters.append("ns.region = ?")
        params.append(region)
    if access_mode != "all":
        filters.append("ns.access_mode = ?")
        params.append(access_mode)
    if keyword:
        filters.append("(ni.title like ? or ni.summary like ? or nc.representative_title like ?)")
        params.extend([f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"])


def _cluster_filter_sql(
    *,
    source: str,
    tier: str,
    region: str,
    access_mode: str,
    keyword: str,
) -> tuple[str, list[Any]]:
    filters: list[str] = []
    params: list[Any] = []
    if source:
        filters.append("filter_ns.source_key = ?")
        params.append(source)
    if tier != "all":
        filters.append("filter_ns.source_tier = ?")
        params.append(tier)
    if region != "all":
        filters.append("filter_ns.region = ?")
        params.append(region)
    if access_mode != "all":
        filters.append("filter_ns.access_mode = ?")
        params.append(access_mode)
    if keyword:
        filters.append("(filter_ni.title like ? or filter_ni.summary like ? or nc.representative_title like ?)")
        params.extend([f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"])
    if not filters:
        return "", []
    return (
        """
        and exists (
            select 1
            from news_item_cluster_links filter_nicl
            join news_items filter_ni on filter_ni.id = filter_nicl.item_id
            join news_sources filter_ns on filter_ns.id = filter_ni.source_id
            where filter_nicl.cluster_id = nc.id
              and """
        + " and ".join(filters)
        + "\n        )",
        params,
    )


def load_news_dashboard_summary(
    db_path: str | Path,
    *,
    tushare_news_enabled: bool = True,
    tushare_token: str = "",
) -> dict[str, Any]:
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
        domestic_sources = int(
            conn.execute(
                "select count(*) from news_sources where enabled = 1 and region = 'domestic'"
            ).fetchone()[0]
        )
        authenticated_sources = int(
            conn.execute(
                "select count(*) from news_sources where enabled = 1 and access_mode = 'authenticated'"
            ).fetchone()[0]
        )
        recent_push_rows = conn.execute(
            """
            select
              nc.representative_title,
              npe.importance_level,
              npe.pushed_at,
              coalesce(
                (
                  select ns.source_name
                  from news_item_cluster_links nicl
                  join news_items ni on ni.id = nicl.item_id
                  join news_sources ns on ns.id = ni.source_id
                  where nicl.cluster_id = nc.id
                  order by ni.fetched_at desc, ni.id desc
                  limit 1
                ),
                '多来源聚合'
              ) as source_name
            from news_push_events npe
            join news_clusters nc on nc.id = npe.cluster_id
            where npe.push_status = 'sent'
            order by npe.pushed_at desc, npe.id desc
            limit 5
            """
        ).fetchall()
        tushare_status = _latest_tushare_status(
            conn,
            tushare_news_enabled=tushare_news_enabled,
            tushare_token=tushare_token,
        )
        return {
            "red_count": red_count,
            "important_count": important_count,
            "active_source_count": enabled_sources,
            "domestic_source_count": domestic_sources,
            "authenticated_source_count": authenticated_sources,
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
            "recent_pushes": [
                {
                    "title": row["representative_title"],
                    "level": row["importance_level"],
                    "level_label": _level_label(row["importance_level"]),
                    "source_name": row["source_name"],
                    "pushed_at_display": _display_time(row["pushed_at"]),
                }
                for row in recent_push_rows
            ],
            **tushare_status,
        }
    finally:
        conn.close()


def build_news_page_context(
    db_path: str | Path,
    *,
    level: str = "all",
    source: str = "",
    tier: str = "all",
    region: str = "all",
    access_mode: str = "all",
    keyword: str = "",
    tushare_news_enabled: bool = True,
    tushare_token: str = "",
) -> dict[str, Any]:
    level_value = level if level in {"all", "normal", "important", "red"} else "all"
    source_value, tier_value, region_value, access_mode_value, keyword_value = _source_filter_values(
        source=source,
        tier=tier,
        region=region,
        access_mode=access_mode,
        keyword=keyword,
    )
    cluster_filter_sql, cluster_filter_params = _cluster_filter_sql(
        source=source_value,
        tier=tier_value,
        region=region_value,
        access_mode=access_mode_value,
        keyword=keyword_value,
    )

    conn = _connect(db_path)
    try:
        red_rows = conn.execute(
            f"""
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
            {cluster_filter_sql}
            order by nc.last_seen_at desc, nc.id desc
            limit 6
            """,
            cluster_filter_params,
        ).fetchall()

        filters: list[str] = []
        params: list[Any] = []
        _append_stream_filters(
            filters,
            params,
            level=level_value,
            source=source_value,
            tier=tier_value,
            region=region_value,
            access_mode=access_mode_value,
            keyword=keyword_value,
        )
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
            f"""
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
            where 1 = 1
            {cluster_filter_sql}
            order by nc.last_seen_at desc, nc.id desc
            limit 8
            """,
            cluster_filter_params,
        ).fetchall()

        source_filters = ["enabled = 1"]
        source_params: list[Any] = []
        if tier_value != "all":
            source_filters.append("source_tier = ?")
            source_params.append(tier_value)
        if region_value != "all":
            source_filters.append("region = ?")
            source_params.append(region_value)
        if access_mode_value != "all":
            source_filters.append("access_mode = ?")
            source_params.append(access_mode_value)
        source_rows = conn.execute(
            f"""
            select source_key, source_name
            from news_sources
            where {' and '.join(source_filters)}
            order by source_name asc
            """,
            source_params,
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
                    where run_id = ? and fetch_status != 'success'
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
            "domestic_sources": int(
                conn.execute(
                    "select count(*) from news_sources where enabled = 1 and region = 'domestic'"
                ).fetchone()[0]
            ),
            "authenticated_sources": int(
                conn.execute(
                    "select count(*) from news_sources where enabled = 1 and access_mode = 'authenticated'"
                ).fetchone()[0]
            ),
            "clusters": int(conn.execute("select count(*) from news_clusters").fetchone()[0]),
            "items": int(conn.execute("select count(*) from news_items").fetchone()[0]),
            "red_clusters": int(
                conn.execute("select count(*) from news_clusters where importance_level = 'red'").fetchone()[0]
            ),
        }
        summary = load_news_dashboard_summary(
            db_path,
            tushare_news_enabled=tushare_news_enabled,
            tushare_token=tushare_token,
        )
        summary_send_rows: list[sqlite3.Row] = []
        try:
            summary_send_rows = conn.execute(
                """
                select summary_type, summary_date, status, event_count, red_count, important_count, sent_at, error_message
                from news_summary_sends
                where summary_type in ('pre_open', 'post_close')
                order by summary_date desc, sent_at desc, id desc
                limit 8
                """
            ).fetchall()
        except sqlite3.OperationalError:
            summary_send_rows = []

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
        summary_send_history = [
            {
                "summary_type": row["summary_type"],
                "summary_type_label": _summary_type_label(row["summary_type"]),
                "summary_date": row["summary_date"] or "",
                "status": row["status"],
                "status_label": _summary_send_status_label(row["status"]),
                "event_count": int(row["event_count"] or 0),
                "red_count": int(row["red_count"] or 0),
                "important_count": int(row["important_count"] or 0),
                "sent_at_display": _display_time(row["sent_at"]),
                "error_message": str(row["error_message"] or "").strip(),
            }
            for row in summary_send_rows
        ]

        return {
            "summary": summary,
            "selected_level": level_value,
            "selected_source": source_value,
            "selected_tier": tier_value,
            "selected_region": region_value,
            "selected_access_mode": access_mode_value,
            "keyword": keyword_value,
            "source_options": source_options,
            "tier_options": [
                {"value": "all", "label": "全部层级"},
                {"value": "official", "label": "官方"},
                {"value": "aggregated", "label": "聚合"},
                {"value": "media", "label": "媒体"},
            ],
            "region_options": [
                {"value": "all", "label": "全部区域"},
                {"value": "domestic", "label": "国内"},
                {"value": "global", "label": "全球"},
            ],
            "access_mode_options": [
                {"value": "all", "label": "全部方式"},
                {"value": "public", "label": "公开"},
                {"value": "authenticated", "label": "鉴权"},
            ],
            "red_alerts": red_alerts,
            "stream_items": stream_items,
            "cluster_cards": cluster_cards,
            "summary_send_history": summary_send_history,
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
                "domestic_source_count": totals["domestic_sources"],
                "authenticated_source_count": totals["authenticated_sources"],
                "total_clusters": totals["clusters"],
                "total_items": totals["items"],
                "red_cluster_count": totals["red_clusters"],
                "tushare_status": summary["tushare_status"],
                "tushare_status_label": summary["tushare_status_label"],
                "recent_pushes": summary["recent_pushes"],
            },
        }
    finally:
        conn.close()
