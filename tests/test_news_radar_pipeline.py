from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace


class FakeResponse:
    def __init__(self, text: str, status_code: int = 200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"http_{self.status_code}")


class FakeHTTPClient:
    def __init__(self, payloads: dict[str, str | Exception]):
        self.payloads = payloads

    def get(self, url: str, timeout: int):
        payload = self.payloads[url]
        if isinstance(payload, Exception):
            raise payload
        return FakeResponse(str(payload))


class FakeFeishuClient:
    def __init__(self):
        self.messages: list[str] = []

    def send_text(self, text: str) -> bool:
        self.messages.append(text)
        return True


def _write_catalog(tmp_path: Path) -> Path:
    return _write_catalog_with_sources(
        tmp_path,
        [
            {
                "source_key": "rss-1",
                "source_name": "RSS One",
                "source_type": "rss",
                "enabled": True,
                "url": "https://example.com/rss.xml",
            },
            {
                "source_key": "html-1",
                "source_name": "HTML One",
                "source_type": "html",
                "enabled": True,
                "url": "https://example.com/news",
                "config": {
                    "item_selector": ".alerts .alert",
                    "link_selector": ".headline",
                    "summary_selector": ".summary",
                    "time_selector": "time",
                },
            },
            {
                "source_key": "broken-json",
                "source_name": "Broken JSON",
                "source_type": "json",
                "enabled": True,
                "url": "https://example.com/api/news",
                "config": {
                    "items_path": "items",
                    "title_field": "title",
                    "url_field": "url",
                },
            },
        ],
    )


def _write_catalog_with_sources(tmp_path: Path, sources: list[dict[str, object]]) -> Path:
    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(
        json.dumps(sources, ensure_ascii=False),
        encoding="utf-8",
    )
    return catalog_path


def _settings(tmp_path: Path, *, catalog_path: Path | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        app_db_path=str(tmp_path / "app.db"),
        news_radar_source_catalog_path=str(catalog_path or _write_catalog(tmp_path)),
        news_radar_http_timeout_seconds=5,
        news_radar_push_cooldown_minutes=30,
        news_radar_cluster_similarity_threshold=0.72,
        news_radar_enabled=True,
        feishu_webhook="",
    )


def test_poll_cycle_persists_clustered_items_and_run_status(tmp_path: Path):
    from engine.news_radar.service import run_news_radar_cycle

    settings = _settings(tmp_path)
    fake_client = FakeHTTPClient(
        {
            "https://example.com/rss.xml": """\
<rss version="2.0">
  <channel>
    <item>
      <title>监管处罚导致停牌</title>
      <link>https://example.com/news/1</link>
      <description>监管机构发布处罚决定</description>
      <pubDate>Wed, 25 Mar 2026 10:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
""",
            "https://example.com/news": """\
<html>
  <body>
    <ul class="alerts">
      <li class="alert">
        <a class="headline" href="/alerts/2">监管处罚导致停牌 - 最新进展</a>
        <p class="summary">第二个来源确认停牌事件。</p>
        <time datetime="2026-03-25T10:05:00Z"></time>
      </li>
    </ul>
  </body>
</html>
""",
            "https://example.com/api/news": RuntimeError("source_down"),
        }
    )
    fake_feishu = FakeFeishuClient()

    result = run_news_radar_cycle(settings, http_client=fake_client, feishu_client=fake_feishu)

    assert result.new_item_count == 2
    assert result.new_cluster_count == 1
    assert result.run_status == "partial_success"
    assert result.push_count == 1
    assert len(fake_feishu.messages) == 1

    conn = sqlite3.connect(settings.app_db_path)
    try:
        item_count = conn.execute("select count(*) from news_items").fetchone()[0]
        cluster_count = conn.execute("select count(*) from news_clusters").fetchone()[0]
        source_count = conn.execute(
            "select source_count from news_clusters limit 1"
        ).fetchone()[0]
        run_source_statuses = {
            row[0]
            for row in conn.execute("select fetch_status from news_fetch_run_sources").fetchall()
        }
    finally:
        conn.close()

    assert item_count == 2
    assert cluster_count == 1
    assert source_count == 2
    assert run_source_statuses == {"success", "failed"}


def test_duplicate_source_article_is_saved_once_and_not_re_pushed(tmp_path: Path):
    from engine.news_radar.service import run_news_radar_cycle

    settings = _settings(tmp_path)
    fake_client = FakeHTTPClient(
        {
            "https://example.com/rss.xml": """\
<rss version="2.0">
  <channel>
    <item>
      <title>监管处罚导致停牌</title>
      <link>https://example.com/news/1</link>
      <description>监管机构发布处罚决定</description>
      <pubDate>Wed, 25 Mar 2026 10:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
""",
            "https://example.com/news": "<html><body><ul class=\"alerts\"></ul></body></html>",
            "https://example.com/api/news": "{\"items\": []}",
        }
    )
    fake_feishu = FakeFeishuClient()

    first = run_news_radar_cycle(settings, http_client=fake_client, feishu_client=fake_feishu)
    second = run_news_radar_cycle(settings, http_client=fake_client, feishu_client=fake_feishu)

    assert first.push_count == 1
    assert second.push_count == 0
    assert len(fake_feishu.messages) == 1

    conn = sqlite3.connect(settings.app_db_path)
    try:
        item_count = conn.execute("select count(*) from news_items").fetchone()[0]
        push_count = conn.execute("select count(*) from news_push_events").fetchone()[0]
    finally:
        conn.close()

    assert item_count == 1
    assert push_count == 1


def test_pipeline_upgrades_to_red_after_official_confirmation(tmp_path: Path):
    from engine.news_radar.queries import build_news_page_context
    from engine.news_radar.service import run_news_radar_cycle

    catalog_path = _write_catalog_with_sources(
        tmp_path,
        [
            {
                "source_key": "domestic-wire",
                "source_name": "Domestic Wire",
                "source_type": "rss",
                "enabled": True,
                "url": "https://example.com/domestic-wire.xml",
                "source_tier": "aggregated",
                "region": "domestic",
                "access_mode": "authenticated",
            },
            {
                "source_key": "cnstock",
                "source_name": "中国证券网",
                "source_type": "rss",
                "enabled": True,
                "url": "https://example.com/cnstock.xml",
                "source_tier": "media",
                "region": "domestic",
                "access_mode": "public",
            },
            {
                "source_key": "csrc-news",
                "source_name": "证监会",
                "source_type": "rss",
                "enabled": True,
                "url": "https://example.com/csrc.xml",
                "source_tier": "official",
                "region": "domestic",
                "access_mode": "public",
            },
        ],
    )
    settings = _settings(tmp_path, catalog_path=catalog_path)
    fake_client = FakeHTTPClient(
        {
            "https://example.com/domestic-wire.xml": """\
<rss version="2.0">
  <channel>
    <item>
      <title>监管处罚导致停牌</title>
      <link>https://example.com/news/domestic-wire</link>
      <description>市场快讯率先披露。</description>
      <pubDate>Wed, 25 Mar 2026 10:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
""",
            "https://example.com/cnstock.xml": """\
<rss version="2.0">
  <channel>
    <item>
      <title>监管处罚导致停牌</title>
      <link>https://example.com/news/cnstock</link>
      <description>媒体持续跟进同一事件。</description>
      <pubDate>Wed, 25 Mar 2026 10:03:00 GMT</pubDate>
    </item>
  </channel>
</rss>
""",
            "https://example.com/csrc.xml": """\
<rss version="2.0">
  <channel>
    <item>
      <title>监管处罚导致停牌</title>
      <link>https://example.com/news/csrc</link>
      <description>证监会发布正式公告确认。</description>
      <pubDate>Wed, 25 Mar 2026 10:05:00 GMT</pubDate>
    </item>
  </channel>
</rss>
""",
        }
    )
    fake_feishu = FakeFeishuClient()

    result = run_news_radar_cycle(settings, http_client=fake_client, feishu_client=fake_feishu)

    assert result.push_count == 2
    assert len(fake_feishu.messages) == 2

    conn = sqlite3.connect(settings.app_db_path)
    try:
        level, highlight_reason = conn.execute(
            "select importance_level, highlight_reason from news_clusters order by id desc limit 1"
        ).fetchone()
    finally:
        conn.close()

    assert level == "red"
    assert highlight_reason == "official_confirmation"

    page = build_news_page_context(settings.app_db_path)
    assert any(card["highlight_reason_label"] == "权威来源确认，已升级标红" for card in page["cluster_cards"])


def test_red_alert_formatter_includes_reason_and_source_count():
    from integrations.feishu.news_formatter import render_news_alert

    message = render_news_alert(
        {
            "level": "red",
            "title": "监管处罚导致停牌",
            "highlight_reason": "severity_upgrade",
            "source_count": 3,
            "latest_url": "https://example.com/news/1",
        }
    )

    assert "标红" in message
    assert "3个来源" in message
    assert "severity_upgrade" in message
