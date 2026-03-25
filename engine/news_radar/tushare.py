from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

from engine.news_radar.adapters.base import parse_datetime
from engine.news_radar.types import NewsCandidate, NewsSource


CHINA_TZ = timezone(timedelta(hours=8))
DEFAULT_TUSHARE_LIMIT = 20
MAX_TUSHARE_LIMIT = 50
PERMISSION_DENIED_CODES = {2002, 2014}
INTERFACE_FIELDS = {
    "news": "datetime,content,title,channels",
    "major_news": "pub_time,src,title,content",
    "cctv_news": "date,title,content",
}


@dataclass(slots=True)
class TushareFetchResult:
    fetch_status: str
    error_message: str = ""
    fetched_count: int = 0
    candidates: list[NewsCandidate] = field(default_factory=list)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _bounded_limit(source: NewsSource) -> int:
    raw_value = source.config.get("limit", DEFAULT_TUSHARE_LIMIT)
    try:
        limit = int(raw_value)
    except (TypeError, ValueError):
        limit = DEFAULT_TUSHARE_LIMIT
    return max(1, min(limit, MAX_TUSHARE_LIMIT))


def _interface_name(source: NewsSource) -> str:
    return str(source.config.get("interface", "news")).strip().lower() or "news"


def _request_payloads(
    source: NewsSource,
    *,
    token: str,
    channels: tuple[str, ...],
    now: datetime,
) -> list[dict[str, Any]]:
    interface = _interface_name(source)
    limit = _bounded_limit(source)
    lookback_start = (now - timedelta(days=1)).astimezone(CHINA_TZ).strftime("%Y%m%d %H:%M:%S")
    lookback_end = now.astimezone(CHINA_TZ).strftime("%Y%m%d %H:%M:%S")

    if interface == "news":
        channel_values = channels or ("cls",)
        return [
            {
                "api_name": interface,
                "token": token,
                "params": {
                    "src": channel,
                    "start_date": lookback_start,
                    "end_date": lookback_end,
                },
                "fields": INTERFACE_FIELDS[interface],
                "limit": limit,
            }
            for channel in channel_values
        ]

    if interface == "major_news":
        params: dict[str, Any] = {
            "start_date": str(source.config.get("start_date", lookback_start)),
            "end_date": str(source.config.get("end_date", lookback_end)),
        }
        src = str(source.config.get("src", "")).strip()
        if src:
            params["src"] = src
        return [
            {
                "api_name": interface,
                "token": token,
                "params": params,
                "fields": INTERFACE_FIELDS[interface],
                "limit": limit,
            }
        ]

    if interface == "cctv_news":
        cctv_date = str(
            source.config.get("date", now.astimezone(CHINA_TZ).strftime("%Y%m%d"))
        ).strip()
        return [
            {
                "api_name": interface,
                "token": token,
                "params": {"date": cctv_date},
                "fields": INTERFACE_FIELDS[interface],
                "limit": limit,
            }
        ]

    raise ValueError(f"unsupported tushare interface: {interface}")


def _response_json(response: Any) -> dict[str, Any]:
    if hasattr(response, "json"):
        payload = response.json()
    else:
        payload = json.loads(str(getattr(response, "text", "{}")))
    if not isinstance(payload, dict):
        raise ValueError("unexpected tushare response payload")
    return payload


def _is_permission_denied(code: int, message: str) -> bool:
    lowered = message.lower()
    return code in PERMISSION_DENIED_CODES or "permission" in lowered or "权限" in message


def _row_from_fields(fields: list[str], item: Any) -> dict[str, Any] | None:
    if isinstance(item, dict):
        return item
    if not isinstance(item, (list, tuple)):
        return None
    return {
        field_name: item[index] if index < len(item) else ""
        for index, field_name in enumerate(fields)
    }


def _cctv_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.strptime(value, "%Y%m%d")
    except ValueError:
        return None
    return parsed.replace(tzinfo=CHINA_TZ).astimezone(timezone.utc)


def _synthetic_url(source: NewsSource, interface: str, row: dict[str, Any], title: str) -> str:
    base = source.url.rstrip("/")
    parts: list[str] = []
    for key in ("channels", "src", "src_site", "datetime", "pub_time", "date"):
        value = str(row.get(key, "")).strip()
        if value:
            parts.append(f"{key}={quote(value, safe='')}")
    slug = quote(title[:80], safe="")
    query = "&".join(parts)
    if query:
        return f"{base}/{interface}/{slug}?{query}"
    return f"{base}/{interface}/{slug}"


def _candidate_from_row(
    *,
    source: NewsSource,
    interface: str,
    row: dict[str, Any],
    fetched_at: datetime,
) -> NewsCandidate | None:
    title = str(row.get("title", "")).strip()
    if not title:
        return None
    content = str(row.get("content", "")).strip()

    if interface == "news":
        published_at = parse_datetime(str(row.get("datetime", "")).strip())
    elif interface == "major_news":
        published_at = parse_datetime(str(row.get("pub_time", "")).strip())
    else:
        published_at = _cctv_datetime(str(row.get("date", "")).strip())

    return NewsCandidate(
        source_key=source.source_key,
        source_name=source.source_name,
        source_type=source.source_type,
        title=title,
        summary=content,
        content=content,
        url=_synthetic_url(source, interface, row, title),
        published_at=published_at,
        fetched_at=fetched_at,
        raw_payload=row,
    )


def fetch_tushare_candidates(
    *,
    http_client: Any,
    source: NewsSource,
    token: str,
    channels: tuple[str, ...],
    timeout: int = 8,
) -> TushareFetchResult:
    if not token.strip():
        return TushareFetchResult(
            fetch_status="not_configured",
            error_message="missing TUSHARE_TOKEN",
        )

    interface = _interface_name(source)
    fetched_at = _now_utc()
    candidates: list[NewsCandidate] = []

    try:
        for payload in _request_payloads(
            source,
            token=token.strip(),
            channels=channels,
            now=fetched_at,
        ):
            response = http_client.post(source.url, json=payload, timeout=timeout)
            if hasattr(response, "raise_for_status"):
                response.raise_for_status()
            body = _response_json(response)
            code = int(body.get("code", 0) or 0)
            message = str(body.get("msg", "")).strip()
            if code:
                fetch_status = "permission_denied" if _is_permission_denied(code, message) else "failed"
                return TushareFetchResult(
                    fetch_status=fetch_status,
                    error_message=f"{code}: {message}".strip(": "),
                )

            data = body.get("data") or {}
            fields = data.get("fields") or []
            items = data.get("items") or []
            if not items:
                continue
            if not isinstance(fields, list) or not isinstance(items, list):
                raise ValueError("unexpected tushare data format")

            for item in items:
                row = _row_from_fields(fields, item)
                if row is None:
                    continue
                candidate = _candidate_from_row(
                    source=source,
                    interface=interface,
                    row=row,
                    fetched_at=fetched_at,
                )
                if candidate is not None:
                    candidates.append(candidate)
    except Exception as exc:
        return TushareFetchResult(fetch_status="failed", error_message=str(exc))

    return TushareFetchResult(
        fetch_status="success",
        fetched_count=len(candidates),
        candidates=candidates,
    )
