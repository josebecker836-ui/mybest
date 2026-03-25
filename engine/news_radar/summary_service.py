from __future__ import annotations

import json
from datetime import datetime
from zoneinfo import ZoneInfo

from engine.news_radar.repository import NewsRadarRepository
from engine.news_radar.summary_builder import build_news_summary_payload
from engine.news_radar.summary_queries import load_news_summary_snapshot
from integrations.feishu.client import FeishuClient
from integrations.feishu.news_summary_cards import build_news_summary_card


SHANGHAI = ZoneInfo("Asia/Shanghai")


def _json_dumps(payload: dict[str, object]) -> str:
    return json.dumps(payload, ensure_ascii=False)


def run_news_summary(
    settings,
    *,
    summary_type: str,
    now: datetime | None = None,
    feishu_client: FeishuClient | None = None,
) -> dict[str, object]:
    current = now or datetime.now(SHANGHAI)
    snapshot = load_news_summary_snapshot(
        settings.app_db_path,
        summary_type=summary_type,
        now=current,
    )
    repository = NewsRadarRepository(settings.app_db_path)
    existing = repository.get_summary_send(snapshot.summary_type, snapshot.summary_date)
    if existing and str(existing.get("status") or "").strip() == "sent":
        return {
            "summary_type": snapshot.summary_type,
            "summary_date": snapshot.summary_date,
            "status": "already_sent",
            "event_count": int(existing.get("event_count") or 0),
            "red_count": int(existing.get("red_count") or 0),
            "important_count": int(existing.get("important_count") or 0),
        }

    if snapshot.event_count == 0:
        repository.record_summary_send(
            summary_type=snapshot.summary_type,
            summary_date=snapshot.summary_date,
            status="skipped",
            event_count=0,
            red_count=0,
            important_count=0,
            sent_at=current,
        )
        return {
            "summary_type": snapshot.summary_type,
            "summary_date": snapshot.summary_date,
            "status": "skipped",
            "event_count": 0,
            "red_count": 0,
            "important_count": 0,
        }

    payload = build_news_summary_payload(snapshot)
    card = build_news_summary_card(payload)
    payload_snapshot = _json_dumps(payload)
    client = feishu_client or FeishuClient(getattr(settings, "news_summary_feishu_webhook", ""))
    sent = client.send_card(card)
    if sent:
        repository.record_summary_send(
            summary_type=snapshot.summary_type,
            summary_date=snapshot.summary_date,
            status="sent",
            event_count=snapshot.event_count,
            red_count=snapshot.red_count,
            important_count=snapshot.important_count,
            sent_at=current,
            payload_snapshot=payload_snapshot,
        )
        return {
            "summary_type": snapshot.summary_type,
            "summary_date": snapshot.summary_date,
            "status": "sent",
            "event_count": snapshot.event_count,
            "red_count": snapshot.red_count,
            "important_count": snapshot.important_count,
        }

    repository.record_summary_send(
        summary_type=snapshot.summary_type,
        summary_date=snapshot.summary_date,
        status="failed",
        event_count=snapshot.event_count,
        red_count=snapshot.red_count,
        important_count=snapshot.important_count,
        sent_at=current,
        payload_snapshot=payload_snapshot,
        error_message="feishu_send_failed",
    )
    return {
        "summary_type": snapshot.summary_type,
        "summary_date": snapshot.summary_date,
        "status": "failed",
        "event_count": snapshot.event_count,
        "red_count": snapshot.red_count,
        "important_count": snapshot.important_count,
        "error_message": "feishu_send_failed",
    }
