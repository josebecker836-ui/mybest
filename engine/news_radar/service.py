from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from engine.news_radar.adapters.html_list import HTMLListNewsAdapter
from engine.news_radar.adapters.json_feed import JSONFeedNewsAdapter
from engine.news_radar.adapters.rss import RSSNewsAdapter
from engine.news_radar.catalog import load_source_catalog
from engine.news_radar.clustering import titles_match
from engine.news_radar.repository import NewsRadarRepository
from engine.news_radar.scoring import classify_importance, decide_alert
from engine.news_radar.text import canonical_hash, similarity_key
from engine.news_radar.types import NewsRadarRunResult, NewsSource
from integrations.feishu.client import FeishuClient
from integrations.feishu.news_formatter import render_news_alert


_LEVEL_ORDER = {"normal": 0, "important": 1, "red": 2}


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _build_adapter(source: NewsSource):
    if source.source_type == "rss":
        return RSSNewsAdapter(source)
    if source.source_type == "json":
        return JSONFeedNewsAdapter(source)
    if source.source_type == "html":
        return HTMLListNewsAdapter(source)
    raise ValueError(f"unsupported source type: {source.source_type}")


def _fetch_payload(http_client: Any, url: str, timeout: int) -> str:
    response = http_client.get(url, timeout=timeout)
    if hasattr(response, "raise_for_status"):
        response.raise_for_status()
    return str(getattr(response, "text", response))


def _cluster_reason(level: str) -> str:
    if level == "red":
        return "matched_red_rules"
    if level == "important":
        return "matched_important_rules"
    return "captured_signal"


def _pick_cluster(repo: NewsRadarRepository, title: str) -> dict[str, Any] | None:
    desired_key = similarity_key(title)
    for cluster in repo.list_clusters():
        if cluster["cluster_key"] == desired_key:
            return cluster
        if titles_match(cluster["representative_title"], title):
            return cluster
    return None


def _promote_level(current_level: str, incoming_level: str) -> str:
    if _LEVEL_ORDER[incoming_level] > _LEVEL_ORDER[current_level]:
        return incoming_level
    return current_level


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    candidate = value
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        return None


def _send_alert(feishu_client: Any, payload: dict[str, Any]) -> bool:
    if feishu_client is None:
        return False
    return bool(feishu_client.send_text(render_news_alert(payload)))


def run_news_radar_cycle(settings, http_client: Any | None = None, feishu_client: Any | None = None) -> NewsRadarRunResult:
    repo = NewsRadarRepository(settings.app_db_path)
    sources = [source for source in load_source_catalog(settings.news_radar_source_catalog_path) if source.enabled]
    run_started_at = _now_utc()
    run_id = repo.start_run(run_started_at)
    timeout = int(getattr(settings, "news_radar_http_timeout_seconds", 8))
    cooldown_minutes = int(getattr(settings, "news_radar_push_cooldown_minutes", 30))

    owned_http_client = http_client is None
    owned_feishu_client = feishu_client is None
    if http_client is None:
        http_client = httpx.Client()
    if feishu_client is None:
        feishu_client = FeishuClient(getattr(settings, "feishu_webhook", ""))

    fetched_source_count = 0
    error_count = 0
    new_item_count = 0
    new_cluster_count = 0
    push_count = 0

    try:
        for source in sources:
            source_id = repo.ensure_source(source)
            try:
                payload = _fetch_payload(http_client, source.url, timeout)
                candidates = _build_adapter(source).parse(payload)
                repo.record_source_run(
                    run_id,
                    source_id,
                    "success",
                    fetched_count=len(candidates),
                    created_at=_now_utc(),
                )
                fetched_source_count += 1
            except Exception as exc:
                repo.record_source_run(
                    run_id,
                    source_id,
                    "failed",
                    fetched_count=0,
                    error_message=str(exc),
                    created_at=_now_utc(),
                )
                error_count += 1
                continue

            for candidate in candidates:
                candidate_hash = canonical_hash(candidate.title, candidate.url)
                if repo.find_item_by_hash(candidate_hash):
                    continue

                importance_level = classify_importance(candidate.title, candidate.summary)
                cluster = _pick_cluster(repo, candidate.title)
                cluster_reason = _cluster_reason(importance_level)
                seen_at = candidate.published_at or candidate.fetched_at

                if cluster is None:
                    cluster_id = repo.create_cluster(
                        cluster_key=similarity_key(candidate.title) or candidate_hash[:32],
                        title=candidate.title,
                        importance_level=importance_level,
                        highlight_reason=cluster_reason,
                        seen_at=seen_at,
                    )
                    new_cluster_count += 1
                    cluster = repo.get_cluster(cluster_id)
                    match_type = "new"
                else:
                    cluster_id = int(cluster["id"])
                    promoted_level = _promote_level(cluster["importance_level"], importance_level)
                    repo.update_cluster(
                        cluster_id,
                        title=candidate.title,
                        importance_level=promoted_level,
                        highlight_reason=_cluster_reason(promoted_level),
                        seen_at=seen_at,
                    )
                    cluster = repo.get_cluster(cluster_id)
                    match_type = "similar"

                item_id = repo.insert_item(
                    source_id,
                    candidate,
                    canonical_hash=candidate_hash,
                    similarity_value=similarity_key(candidate.title),
                    importance_level=importance_level,
                )
                repo.link_item_cluster(item_id, cluster_id, match_type, candidate.fetched_at)
                repo.refresh_cluster_counts(cluster_id)
                cluster = repo.get_cluster(cluster_id)
                new_item_count += 1

                last_push = repo.get_last_push(cluster_id)
                decision = decide_alert(
                    previous_level=last_push["importance_level"] if last_push else None,
                    current_level=cluster["importance_level"],
                    cooldown_minutes=cooldown_minutes,
                    last_pushed_at=_parse_datetime(last_push["pushed_at"]) if last_push else None,
                    now=candidate.fetched_at,
                )
                if not decision.should_push:
                    continue

                payload_snapshot = {
                    "level": cluster["importance_level"],
                    "title": cluster["representative_title"],
                    "highlight_reason": decision.reason,
                    "source_count": cluster["source_count"],
                    "latest_url": candidate.url,
                }
                sent = _send_alert(feishu_client, payload_snapshot)
                repo.record_push_event(
                    cluster_id,
                    importance_level=cluster["importance_level"],
                    push_reason=decision.reason,
                    push_status="sent" if sent else "failed",
                    payload_snapshot=json.dumps(payload_snapshot, ensure_ascii=False),
                    pushed_at=candidate.fetched_at,
                )
                if sent:
                    push_count += 1

        if fetched_source_count and error_count:
            run_status = "partial_success"
        elif error_count and not fetched_source_count:
            run_status = "failed"
        else:
            run_status = "success"
        repo.complete_run(
            run_id,
            run_status=run_status,
            fetched_source_count=fetched_source_count,
            new_item_count=new_item_count,
            new_cluster_count=new_cluster_count,
            push_count=push_count,
            error_count=error_count,
            completed_at=_now_utc(),
        )
        return NewsRadarRunResult(
            run_id=run_id,
            run_status=run_status,
            fetched_source_count=fetched_source_count,
            error_count=error_count,
            new_item_count=new_item_count,
            new_cluster_count=new_cluster_count,
            push_count=push_count,
        )
    finally:
        if owned_http_client and hasattr(http_client, "close"):
            http_client.close()
        if owned_feishu_client and hasattr(feishu_client, "close"):
            feishu_client.close()
