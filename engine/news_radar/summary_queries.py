from __future__ import annotations

import sqlite3
from collections import defaultdict
from datetime import datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from engine.news_radar.types import NewsSummaryEvent, NewsSummarySnapshot, NewsSummaryStock


SUMMARY_TYPES = {"pre_open", "post_close"}
LEVEL_ORDER = {"normal": 0, "important": 1, "red": 2}
SHANGHAI = ZoneInfo("Asia/Shanghai")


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
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _window_bounds(summary_type: str, now: datetime) -> tuple[str, datetime, datetime]:
    if summary_type not in SUMMARY_TYPES:
        raise ValueError(f"unsupported summary type: {summary_type}")
    current = now.astimezone(SHANGHAI) if now.tzinfo else now.replace(tzinfo=SHANGHAI)
    summary_date = current.strftime("%Y%m%d")
    start_local = datetime.combine(current.date(), time.min, tzinfo=SHANGHAI)
    return summary_date, start_local.astimezone(timezone.utc), current.astimezone(timezone.utc)


def _recommendation_rows(conn: sqlite3.Connection, summary_date: str) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """
            select
              mr.stock_code,
              coalesce(ds.stock_name, '') as stock_name,
              mr.final_action,
              mr.priority_rank,
              mr.total_score,
              mr.triggered_strategy_count
            from daily_merged_recommendations mr
            left join (
              select trade_date, stock_code, max(stock_name) as stock_name
              from daily_strategy_signals
              where trade_date = ?
              group by trade_date, stock_code
            ) ds
              on ds.trade_date = mr.trade_date and ds.stock_code = mr.stock_code
            where mr.trade_date = ?
            order by mr.priority_rank asc, mr.total_score desc, mr.stock_code asc
            """,
            (summary_date, summary_date),
        ).fetchall()
    )


def _match_stocks(
    *,
    event_title: str,
    event_text: str,
    event_level: str,
    recommendation_rows: list[sqlite3.Row],
) -> tuple[tuple[NewsSummaryStock, ...], dict[str, NewsSummaryStock]]:
    matches: list[NewsSummaryStock] = []
    spotlight: dict[str, NewsSummaryStock] = {}
    title_text = event_title.lower()
    body_text = event_text.lower()

    for row in recommendation_rows:
        stock_name = str(row["stock_name"] or "").strip()
        if not stock_name:
            continue
        name_key = stock_name.lower()
        if name_key not in body_text:
            continue
        title_match = name_key in title_text
        mention_count = body_text.count(name_key)
        stock = NewsSummaryStock(
            stock_code=str(row["stock_code"]),
            stock_name=stock_name,
            final_action=str(row["final_action"]),
            priority_rank=int(row["priority_rank"]),
            total_score=float(row["total_score"]),
            triggered_strategy_count=int(row["triggered_strategy_count"]),
            mention_count=max(1, mention_count),
            title_match=title_match,
            highest_level=event_level,
        )
        matches.append(stock)

        existing = spotlight.get(stock.stock_code)
        if existing is None:
            spotlight[stock.stock_code] = NewsSummaryStock(
                stock_code=stock.stock_code,
                stock_name=stock.stock_name,
                final_action=stock.final_action,
                priority_rank=stock.priority_rank,
                total_score=stock.total_score,
                triggered_strategy_count=stock.triggered_strategy_count,
                mention_count=stock.mention_count,
                title_match=stock.title_match,
                event_count=1,
                highest_level=event_level,
            )
        else:
            spotlight[stock.stock_code] = NewsSummaryStock(
                stock_code=existing.stock_code,
                stock_name=existing.stock_name,
                final_action=existing.final_action,
                priority_rank=min(existing.priority_rank, stock.priority_rank),
                total_score=max(existing.total_score, stock.total_score),
                triggered_strategy_count=max(existing.triggered_strategy_count, stock.triggered_strategy_count),
                mention_count=existing.mention_count + stock.mention_count,
                title_match=existing.title_match or stock.title_match,
                event_count=existing.event_count + 1,
                highest_level=event_level
                if LEVEL_ORDER.get(event_level, 0) >= LEVEL_ORDER.get(existing.highest_level, 0)
                else existing.highest_level,
            )

    matches.sort(
        key=lambda item: (
            not item.title_match,
            -item.mention_count,
            item.priority_rank,
            -item.total_score,
            item.stock_code,
        )
    )
    return tuple(matches[:3]), spotlight


def _stock_spotlight(stocks: dict[str, NewsSummaryStock]) -> tuple[NewsSummaryStock, ...]:
    ordered = sorted(
        stocks.values(),
        key=lambda item: (
            -item.event_count,
            -LEVEL_ORDER.get(item.highest_level, 0),
            not item.title_match,
            item.priority_rank,
            -item.total_score,
            item.stock_code,
        ),
    )
    return tuple(ordered[:6])


def load_news_summary_snapshot(
    db_path: str | Path,
    *,
    summary_type: str,
    now: datetime,
) -> NewsSummarySnapshot:
    summary_date, start_at, end_at = _window_bounds(summary_type, now)
    conn = _connect(db_path)
    try:
        window_rows = list(
            conn.execute(
                """
                select
                  nc.id as cluster_id,
                  nc.representative_title,
                  nc.highlight_reason,
                  nc.source_count,
                  nc.item_count,
                  npe.id as push_event_id,
                  npe.importance_level as push_level,
                  npe.push_reason,
                  npe.pushed_at
                from news_push_events npe
                join news_clusters nc on nc.id = npe.cluster_id
                where npe.push_status = 'sent'
                  and npe.importance_level in ('important', 'red')
                  and julianday(npe.pushed_at) >= julianday(?)
                  and julianday(npe.pushed_at) <= julianday(?)
                order by nc.id asc, julianday(npe.pushed_at) asc, npe.id asc
                """,
                (start_at.isoformat(), end_at.isoformat()),
            ).fetchall()
        )
        if not window_rows:
            return NewsSummarySnapshot(
                summary_type=summary_type,
                summary_date=summary_date,
                generated_at=end_at.astimezone(SHANGHAI),
                event_count=0,
                red_count=0,
                important_count=0,
            )

        cluster_ids = sorted({int(row["cluster_id"]) for row in window_rows})
        placeholders = ",".join("?" for _ in cluster_ids)
        item_rows = list(
            conn.execute(
                f"""
                select
                  nicl.cluster_id,
                  ni.title,
                  ni.summary,
                  ni.content,
                  ni.url,
                  ni.fetched_at,
                  ns.source_name
                from news_item_cluster_links nicl
                join news_items ni on ni.id = nicl.item_id
                join news_sources ns on ns.id = ni.source_id
                where nicl.cluster_id in ({placeholders})
                order by nicl.cluster_id asc, julianday(ni.fetched_at) desc, ni.id desc
                """,
                cluster_ids,
            ).fetchall()
        )
        previous_rows = list(
            conn.execute(
                f"""
                select cluster_id, importance_level
                from (
                  select
                    cluster_id,
                    importance_level,
                    row_number() over (partition by cluster_id order by pushed_at desc, id desc) as rn
                  from news_push_events
                  where push_status = 'sent'
                    and importance_level in ('important', 'red')
                    and cluster_id in ({placeholders})
                    and julianday(pushed_at) < julianday(?)
                )
                where rn = 1
                """,
                [*cluster_ids, start_at.isoformat()],
            ).fetchall()
        )
        recommendation_rows = _recommendation_rows(conn, summary_date)
    finally:
        conn.close()

    items_by_cluster: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for row in item_rows:
        items_by_cluster[int(row["cluster_id"])].append(row)

    previous_level_by_cluster = {int(row["cluster_id"]): str(row["importance_level"]) for row in previous_rows}
    push_rows_by_cluster: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for row in window_rows:
        push_rows_by_cluster[int(row["cluster_id"])].append(row)

    events: list[NewsSummaryEvent] = []
    spotlight_accumulator: dict[str, NewsSummaryStock] = {}
    for cluster_id in cluster_ids:
        cluster_push_rows = push_rows_by_cluster[cluster_id]
        first_row = cluster_push_rows[0]
        last_row = cluster_push_rows[-1]
        cluster_item_rows = items_by_cluster.get(cluster_id, [])
        latest_url = str(cluster_item_rows[0]["url"]) if cluster_item_rows else ""
        source_names = tuple(dict.fromkeys(str(row["source_name"]) for row in cluster_item_rows if row["source_name"]))
        text_parts = [str(first_row["representative_title"] or "")]
        for item_row in cluster_item_rows:
            text_parts.extend(
                [
                    str(item_row["title"] or ""),
                    str(item_row["summary"] or ""),
                    str(item_row["content"] or ""),
                ]
            )
        core_stocks, stock_hits = _match_stocks(
            event_title=str(first_row["representative_title"]),
            event_text=" ".join(part for part in text_parts if part),
            event_level=str(last_row["push_level"]),
            recommendation_rows=recommendation_rows,
        )
        for stock_code, stock in stock_hits.items():
            existing = spotlight_accumulator.get(stock_code)
            if existing is None:
                spotlight_accumulator[stock_code] = stock
                continue
            spotlight_accumulator[stock_code] = NewsSummaryStock(
                stock_code=existing.stock_code,
                stock_name=existing.stock_name,
                final_action=existing.final_action,
                priority_rank=min(existing.priority_rank, stock.priority_rank),
                total_score=max(existing.total_score, stock.total_score),
                triggered_strategy_count=max(existing.triggered_strategy_count, stock.triggered_strategy_count),
                mention_count=existing.mention_count + stock.mention_count,
                title_match=existing.title_match or stock.title_match,
                event_count=existing.event_count + stock.event_count,
                highest_level=stock.highest_level
                if LEVEL_ORDER.get(stock.highest_level, 0) >= LEVEL_ORDER.get(existing.highest_level, 0)
                else existing.highest_level,
            )
        events.append(
            NewsSummaryEvent(
                cluster_id=cluster_id,
                title=str(first_row["representative_title"]),
                highlight_reason=str(first_row["highlight_reason"] or ""),
                previous_level=previous_level_by_cluster.get(cluster_id),
                first_level=str(first_row["push_level"]),
                final_level=str(last_row["push_level"]),
                latest_push_reason=str(last_row["push_reason"] or ""),
                first_hit_at=_parse_datetime(str(first_row["pushed_at"])) or start_at,
                latest_hit_at=_parse_datetime(str(last_row["pushed_at"])) or end_at,
                source_count=int(first_row["source_count"]),
                item_count=int(first_row["item_count"]),
                window_push_count=len(cluster_push_rows),
                latest_url=latest_url,
                source_names=source_names,
                core_stocks=core_stocks,
            )
        )

    events.sort(
        key=lambda item: (
            -LEVEL_ORDER.get(item.final_level, 0),
            -item.latest_hit_at.timestamp(),
            -item.source_count,
            item.cluster_id,
        )
    )
    red_count = sum(1 for item in events if item.final_level == "red")
    important_count = sum(1 for item in events if item.final_level == "important")
    return NewsSummarySnapshot(
        summary_type=summary_type,
        summary_date=summary_date,
        generated_at=end_at.astimezone(SHANGHAI),
        event_count=len(events),
        red_count=red_count,
        important_count=important_count,
        events=tuple(events),
        stock_spotlight=_stock_spotlight(spotlight_accumulator),
    )
