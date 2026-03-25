from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from engine.news_radar.types import NewsSource


class FakeTushareResponse:
    def __init__(self, payload: dict, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code
        self.text = json.dumps(payload, ensure_ascii=False)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"http_{self.status_code}")

    def json(self) -> dict:
        return self._payload


class FakeTushareHTTPClient:
    def __init__(self, payloads: dict[tuple[str, str, str], dict | Exception]):
        self.payloads = payloads
        self.calls: list[dict] = []

    def get(self, url: str, timeout: int):
        raise AssertionError("tushare source should not use GET fetch path")

    def post(self, url: str, json: dict, timeout: int):
        params = json.get("params", {})
        key = (
            str(json.get("api_name", "")),
            str(params.get("src", "")),
            str(params.get("date", "")),
        )
        self.calls.append({"url": url, "json": json, "timeout": timeout})
        payload = self.payloads[key]
        if isinstance(payload, Exception):
            raise payload
        return FakeTushareResponse(payload)


class FakeFeishuClient:
    def __init__(self):
        self.messages: list[str] = []

    def send_text(self, text: str) -> bool:
        self.messages.append(text)
        return True


def _build_source(**overrides):
    payload = {
        "source_key": "tushare-news",
        "source_name": "Tushare News",
        "source_type": "json",
        "enabled": True,
        "url": "https://api.tushare.pro",
        "source_tier": "aggregated",
        "region": "domestic",
        "access_mode": "authenticated",
        "config": {
            "provider": "tushare",
            "interface": "news",
            "limit": 20,
        },
    }
    payload.update(overrides)
    return NewsSource(**payload)


def _success_payload(*rows: list[str]) -> dict:
    return {
        "code": 0,
        "msg": "",
        "data": {
            "fields": ["datetime", "content", "title", "channels"],
            "items": list(rows),
        },
    }


def _write_catalog(tmp_path: Path, source: NewsSource) -> Path:
    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(
        json.dumps(
            [
                {
                    "source_key": source.source_key,
                    "source_name": source.source_name,
                    "source_type": source.source_type,
                    "enabled": source.enabled,
                    "url": source.url,
                    "source_tier": source.source_tier,
                    "region": source.region,
                    "access_mode": source.access_mode,
                    "config": source.config,
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return catalog_path


def _settings(tmp_path: Path, source: NewsSource) -> SimpleNamespace:
    return SimpleNamespace(
        app_db_path=str(tmp_path / "app.db"),
        news_radar_source_catalog_path=str(_write_catalog(tmp_path, source)),
        news_radar_http_timeout_seconds=5,
        news_radar_push_cooldown_minutes=30,
        news_radar_cluster_similarity_threshold=0.72,
        news_radar_enabled=True,
        feishu_webhook="",
        tushare_token="demo-token",
        tushare_news_enabled=True,
        tushare_news_channels=("cls", "yicai"),
    )


def test_tushare_news_fetch_normalizes_rows_and_channels():
    from engine.news_radar.tushare import fetch_tushare_candidates

    source = _build_source()
    fake_client = FakeTushareHTTPClient(
        {
            ("news", "cls", ""): _success_payload(
                ["2026-03-25 10:00:00", "财联社监管快讯", "监管处罚导致停牌", "cls"]
            ),
            ("news", "yicai", ""): _success_payload(
                ["2026-03-25 10:01:00", "第一财经确认消息", "监管处罚导致停牌最新进展", "yicai"]
            ),
        }
    )

    result = fetch_tushare_candidates(
        http_client=fake_client,
        source=source,
        token="demo-token",
        channels=("cls", "yicai"),
    )

    assert result.fetch_status == "success"
    assert result.error_message == ""
    assert result.fetched_count == 2
    assert [item.source_key for item in result.candidates] == ["tushare-news", "tushare-news"]
    assert [call["json"]["params"]["src"] for call in fake_client.calls] == ["cls", "yicai"]
    assert all(call["json"]["token"] == "demo-token" for call in fake_client.calls)


def test_tushare_missing_token_returns_not_configured():
    from engine.news_radar.tushare import fetch_tushare_candidates

    source = _build_source()
    fake_client = FakeTushareHTTPClient({})

    result = fetch_tushare_candidates(
        http_client=fake_client,
        source=source,
        token="",
        channels=("cls",),
    )

    assert result.fetch_status == "not_configured"
    assert result.candidates == []
    assert result.fetched_count == 0
    assert "TUSHARE_TOKEN" in result.error_message
    assert fake_client.calls == []


def test_tushare_permission_denied_is_scoped_failure():
    from engine.news_radar.tushare import fetch_tushare_candidates

    source = _build_source()
    fake_client = FakeTushareHTTPClient(
        {
            ("news", "cls", ""): {
                "code": 2014,
                "msg": "permission denied",
                "data": {"fields": [], "items": []},
            }
        }
    )

    result = fetch_tushare_candidates(
        http_client=fake_client,
        source=source,
        token="demo-token",
        channels=("cls",),
    )

    assert result.fetch_status == "permission_denied"
    assert result.candidates == []
    assert result.fetched_count == 0
    assert "2014" in result.error_message


def test_tushare_major_news_fetch_normalizes_pub_time_rows():
    from engine.news_radar.tushare import fetch_tushare_candidates

    source = _build_source(
        source_key="tushare-major-news",
        source_name="Tushare Major News",
        config={
            "provider": "tushare",
            "interface": "major_news",
            "limit": 10,
        },
    )
    fake_client = FakeTushareHTTPClient(
        {
            ("major_news", "", ""): {
                "code": 0,
                "msg": "",
                "data": {
                    "fields": ["pub_time", "src", "title", "content"],
                    "items": [
                        ["2026-03-25 10:30:00", "xinhua", "宏观政策要闻", "长文摘要"]
                    ],
                },
            }
        }
    )

    result = fetch_tushare_candidates(
        http_client=fake_client,
        source=source,
        token="demo-token",
        channels=("cls", "yicai"),
    )

    assert result.fetch_status == "success"
    assert result.fetched_count == 1
    assert result.candidates[0].title == "宏观政策要闻"
    assert fake_client.calls[0]["json"]["api_name"] == "major_news"


def test_tushare_cctv_news_fetch_normalizes_daily_rows():
    from engine.news_radar.tushare import fetch_tushare_candidates

    source = _build_source(
        source_key="tushare-cctv-news",
        source_name="Tushare CCTV News",
        config={
            "provider": "tushare",
            "interface": "cctv_news",
            "date": "20260325",
            "limit": 10,
        },
    )
    fake_client = FakeTushareHTTPClient(
        {
            ("cctv_news", "", "20260325"): {
                "code": 0,
                "msg": "",
                "data": {
                    "fields": ["date", "title", "content"],
                    "items": [["20260325", "晚间新闻摘要", "央视晚间播报内容"]],
                },
            }
        }
    )

    result = fetch_tushare_candidates(
        http_client=fake_client,
        source=source,
        token="demo-token",
        channels=("cls",),
    )

    assert result.fetch_status == "success"
    assert result.fetched_count == 1
    assert result.candidates[0].title == "晚间新闻摘要"
    assert fake_client.calls[0]["json"]["params"]["date"] == "20260325"


def test_run_news_radar_cycle_uses_tushare_authenticated_fetch_path(tmp_path: Path):
    from engine.news_radar.service import run_news_radar_cycle

    source = _build_source()
    settings = _settings(tmp_path, source)
    fake_feishu = FakeFeishuClient()
    fake_client = FakeTushareHTTPClient(
        {
            ("news", "cls", ""): _success_payload(
                ["2026-03-25 10:00:00", "财联社监管快讯", "监管处罚导致停牌", "cls"]
            ),
            ("news", "yicai", ""): _success_payload(
                ["2026-03-25 10:01:00", "第一财经确认消息", "监管处罚导致停牌最新进展", "yicai"]
            ),
        }
    )

    result = run_news_radar_cycle(
        settings,
        http_client=fake_client,
        feishu_client=fake_feishu,
    )

    assert result.run_status == "success"
    assert result.fetched_source_count == 1
    assert result.new_item_count == 2
    assert len(fake_feishu.messages) == 1

    conn = sqlite3.connect(settings.app_db_path)
    try:
        run_source_row = conn.execute(
            "select fetch_status, fetched_count from news_fetch_run_sources"
        ).fetchone()
    finally:
        conn.close()

    assert run_source_row == ("success", 2)


def test_run_news_radar_cycle_skips_tushare_when_disabled(tmp_path: Path):
    from engine.news_radar.service import run_news_radar_cycle

    source = _build_source()
    settings = _settings(tmp_path, source)
    settings.tushare_news_enabled = False
    fake_feishu = FakeFeishuClient()
    fake_client = FakeTushareHTTPClient({})

    result = run_news_radar_cycle(
        settings,
        http_client=fake_client,
        feishu_client=fake_feishu,
    )

    assert result.run_status == "success"
    assert result.fetched_source_count == 0
    assert result.new_item_count == 0
    assert fake_client.calls == []
    assert fake_feishu.messages == []

    conn = sqlite3.connect(settings.app_db_path)
    try:
        run_source_row = conn.execute(
            "select fetch_status, fetched_count, error_message from news_fetch_run_sources"
        ).fetchone()
    finally:
        conn.close()

    assert run_source_row == ("not_configured", 0, "TUSHARE_NEWS_ENABLED=false")
