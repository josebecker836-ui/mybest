from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.db.init_db import init_db
from engine.news_radar.types import NewsCandidate, NewsSource


def _isoformat_or_empty(value: datetime | None) -> str:
    return value.isoformat() if value else ""


class NewsRadarRepository:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        init_db(self.db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def ensure_source(self, source: NewsSource) -> int:
        conn = self._connect()
        try:
            row = conn.execute(
                "select id from news_sources where source_key = ?",
                (source.source_key,),
            ).fetchone()
            if row:
                conn.execute(
                    """
                    update news_sources
                    set source_name = ?, source_type = ?, source_tier = ?, region = ?, access_mode = ?,
                        enabled = ?, source_url = ?, config_json = ?
                    where id = ?
                    """,
                    (
                        source.source_name,
                        source.source_type,
                        source.source_tier,
                        source.region,
                        source.access_mode,
                        1 if source.enabled else 0,
                        source.url,
                        json.dumps(source.config, ensure_ascii=False),
                        row["id"],
                    ),
                )
                conn.commit()
                return int(row["id"])
            cur = conn.execute(
                """
                insert into news_sources
                (source_key, source_name, source_type, source_tier, region, access_mode, enabled, source_url, config_json)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source.source_key,
                    source.source_name,
                    source.source_type,
                    source.source_tier,
                    source.region,
                    source.access_mode,
                    1 if source.enabled else 0,
                    source.url,
                    json.dumps(source.config, ensure_ascii=False),
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()

    def start_run(self, started_at: datetime) -> int:
        conn = self._connect()
        try:
            cur = conn.execute(
                """
                insert into news_fetch_runs
                (started_at, run_status, fetched_source_count, new_item_count, new_cluster_count, push_count, error_count)
                values (?, 'running', 0, 0, 0, 0, 0)
                """,
                (_isoformat_or_empty(started_at),),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()

    def record_source_run(
        self,
        run_id: int,
        source_id: int,
        fetch_status: str,
        fetched_count: int = 0,
        error_message: str = "",
        created_at: datetime | None = None,
    ) -> None:
        conn = self._connect()
        try:
            effective_created_at = created_at or datetime.now(timezone.utc)
            conn.execute(
                """
                insert into news_fetch_run_sources
                (run_id, source_id, fetch_status, fetched_count, error_message, created_at)
                values (?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    source_id,
                    fetch_status,
                    fetched_count,
                    error_message,
                    _isoformat_or_empty(effective_created_at),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def complete_run(
        self,
        run_id: int,
        *,
        run_status: str,
        fetched_source_count: int,
        new_item_count: int,
        new_cluster_count: int,
        push_count: int,
        error_count: int,
        completed_at: datetime,
    ) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                update news_fetch_runs
                set completed_at = ?, run_status = ?, fetched_source_count = ?, new_item_count = ?,
                    new_cluster_count = ?, push_count = ?, error_count = ?
                where id = ?
                """,
                (
                    _isoformat_or_empty(completed_at),
                    run_status,
                    fetched_source_count,
                    new_item_count,
                    new_cluster_count,
                    push_count,
                    error_count,
                    run_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_source(self, source_id: int) -> dict[str, Any]:
        conn = self._connect()
        try:
            row = conn.execute(
                "select * from news_sources where id = ?",
                (source_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"missing source {source_id}")
            return dict(row)
        finally:
            conn.close()

    def list_run_sources(self, run_id: int) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                select id, run_id, source_id, fetch_status, fetched_count, error_message, created_at
                from news_fetch_run_sources
                where run_id = ?
                order by id asc
                """,
                (run_id,),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def find_item_by_hash(self, canonical_hash: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute(
                "select * from news_items where canonical_hash = ? limit 1",
                (canonical_hash,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def insert_item(
        self,
        source_id: int,
        candidate: NewsCandidate,
        *,
        canonical_hash: str,
        similarity_value: str,
        importance_level: str,
    ) -> int:
        conn = self._connect()
        try:
            cur = conn.execute(
                """
                insert into news_items
                (source_id, external_id, url, title, summary, content, published_at, fetched_at,
                 canonical_hash, similarity_key, importance_level, push_status, raw_payload_json)
                values (?, '', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    source_id,
                    candidate.url,
                    candidate.title,
                    candidate.summary,
                    candidate.content,
                    _isoformat_or_empty(candidate.published_at),
                    _isoformat_or_empty(candidate.fetched_at),
                    canonical_hash,
                    similarity_value,
                    importance_level,
                    json.dumps(candidate.raw_payload, ensure_ascii=False),
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()

    def list_clusters(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                select id, cluster_key, representative_title, importance_level, highlight_reason,
                       first_seen_at, last_seen_at, source_count, item_count, last_pushed_at
                from news_clusters
                order by id asc
                """
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def list_cluster_items(self, cluster_id: int) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                select
                  ni.id,
                  ni.source_id,
                  ni.title,
                  ni.summary,
                  ni.url,
                  ni.importance_level,
                  ni.published_at,
                  ni.fetched_at,
                  ns.source_key,
                  ns.source_name,
                  ns.source_type,
                  ns.source_tier,
                  ns.region,
                  ns.access_mode,
                  ns.enabled,
                  ns.source_url,
                  ns.config_json
                from news_item_cluster_links nicl
                join news_items ni on ni.id = nicl.item_id
                join news_sources ns on ns.id = ni.source_id
                where nicl.cluster_id = ?
                order by ni.fetched_at asc, ni.id asc
                """,
                (cluster_id,),
            ).fetchall()
            items: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                item["source_config"] = json.loads(item.pop("config_json") or "{}")
                items.append(item)
            return items
        finally:
            conn.close()

    def create_cluster(
        self,
        *,
        cluster_key: str,
        title: str,
        importance_level: str,
        highlight_reason: str,
        seen_at: datetime,
    ) -> int:
        conn = self._connect()
        try:
            cur = conn.execute(
                """
                insert into news_clusters
                (cluster_key, representative_title, importance_level, highlight_reason,
                 first_seen_at, last_seen_at, source_count, item_count, last_pushed_at)
                values (?, ?, ?, ?, ?, ?, 0, 0, null)
                """,
                (
                    cluster_key,
                    title,
                    importance_level,
                    highlight_reason,
                    _isoformat_or_empty(seen_at),
                    _isoformat_or_empty(seen_at),
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()

    def update_cluster(
        self,
        cluster_id: int,
        *,
        title: str,
        importance_level: str,
        highlight_reason: str,
        seen_at: datetime,
    ) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                update news_clusters
                set representative_title = ?, importance_level = ?, highlight_reason = ?, last_seen_at = ?
                where id = ?
                """,
                (
                    title,
                    importance_level,
                    highlight_reason,
                    _isoformat_or_empty(seen_at),
                    cluster_id,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def link_item_cluster(self, item_id: int, cluster_id: int, match_type: str, created_at: datetime) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                insert into news_item_cluster_links (item_id, cluster_id, match_type, created_at)
                values (?, ?, ?, ?)
                """,
                (item_id, cluster_id, match_type, _isoformat_or_empty(created_at)),
            )
            conn.commit()
        finally:
            conn.close()

    def refresh_cluster_counts(self, cluster_id: int) -> None:
        conn = self._connect()
        try:
            item_count = conn.execute(
                """
                select count(distinct nicl.item_id)
                from news_item_cluster_links nicl
                where nicl.cluster_id = ?
                """,
                (cluster_id,),
            ).fetchone()[0]
            source_count = conn.execute(
                """
                select count(distinct ni.source_id)
                from news_item_cluster_links nicl
                join news_items ni on ni.id = nicl.item_id
                where nicl.cluster_id = ?
                """,
                (cluster_id,),
            ).fetchone()[0]
            conn.execute(
                """
                update news_clusters
                set item_count = ?, source_count = ?
                where id = ?
                """,
                (item_count, source_count, cluster_id),
            )
            conn.commit()
        finally:
            conn.close()

    def get_cluster(self, cluster_id: int) -> dict[str, Any]:
        conn = self._connect()
        try:
            row = conn.execute(
                "select * from news_clusters where id = ?",
                (cluster_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"missing cluster {cluster_id}")
            return dict(row)
        finally:
            conn.close()

    def get_last_push(self, cluster_id: int) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                select importance_level, pushed_at
                from news_push_events
                where cluster_id = ?
                order by id desc
                limit 1
                """,
                (cluster_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def record_push_event(
        self,
        cluster_id: int,
        *,
        importance_level: str,
        push_reason: str,
        push_status: str,
        payload_snapshot: str,
        pushed_at: datetime,
    ) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                insert into news_push_events
                (cluster_id, pushed_at, importance_level, push_reason, push_status, payload_snapshot)
                values (?, ?, ?, ?, ?, ?)
                """,
                (
                    cluster_id,
                    _isoformat_or_empty(pushed_at),
                    importance_level,
                    push_reason,
                    push_status,
                    payload_snapshot,
                ),
            )
            if push_status == "sent":
                conn.execute(
                    "update news_clusters set last_pushed_at = ? where id = ?",
                    (_isoformat_or_empty(pushed_at), cluster_id),
                )
            conn.commit()
        finally:
            conn.close()

    def get_summary_send(self, summary_type: str, summary_date: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                select *
                from news_summary_sends
                where summary_type = ? and summary_date = ?
                limit 1
                """,
                (summary_type, summary_date),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def record_summary_send(
        self,
        *,
        summary_type: str,
        summary_date: str,
        status: str,
        event_count: int = 0,
        red_count: int = 0,
        important_count: int = 0,
        sent_at: datetime | None = None,
        payload_snapshot: str = "",
        error_message: str = "",
    ) -> int:
        conn = self._connect()
        try:
            existing = conn.execute(
                """
                select id, status
                from news_summary_sends
                where summary_type = ? and summary_date = ?
                limit 1
                """,
                (summary_type, summary_date),
            ).fetchone()
            if existing:
                if str(existing["status"] or "").strip() == "sent":
                    raise sqlite3.IntegrityError(
                        "UNIQUE constraint failed: news_summary_sends.summary_type, news_summary_sends.summary_date"
                    )
                conn.execute(
                    """
                    update news_summary_sends
                    set status = ?,
                        event_count = ?,
                        red_count = ?,
                        important_count = ?,
                        sent_at = ?,
                        payload_snapshot = ?,
                        error_message = ?
                    where id = ?
                    """,
                    (
                        status,
                        event_count,
                        red_count,
                        important_count,
                        _isoformat_or_empty(sent_at) or None,
                        payload_snapshot,
                        error_message,
                        int(existing["id"]),
                    ),
                )
                conn.commit()
                return int(existing["id"])
            cur = conn.execute(
                """
                insert into news_summary_sends
                (
                    summary_type,
                    summary_date,
                    status,
                    event_count,
                    red_count,
                    important_count,
                    sent_at,
                    payload_snapshot,
                    error_message
                )
                values (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    summary_type,
                    summary_date,
                    status,
                    event_count,
                    red_count,
                    important_count,
                    _isoformat_or_empty(sent_at) or None,
                    payload_snapshot,
                    error_message,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()

    def summary_send_can_retry(self, summary_type: str, summary_date: str) -> bool:
        row = self.get_summary_send(summary_type, summary_date)
        if row is None:
            return True
        return str(row.get("status") or "").strip() != "sent"

