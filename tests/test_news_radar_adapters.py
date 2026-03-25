from __future__ import annotations

from engine.news_radar.types import NewsSource


RSS_FIXTURE = """\
<rss version="2.0">
  <channel>
    <item>
      <title>Breaking policy update</title>
      <link>https://example.com/news/1</link>
      <description>Alert body</description>
      <pubDate>Wed, 25 Mar 2026 10:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


JSON_FIXTURE = """\
{
  "items": [
    {
      "title": "Regulator notice",
      "url": "https://example.com/api/news/2",
      "summary": "Important market update",
      "published_at": "2026-03-25T10:00:00Z"
    }
  ]
}
"""


HTML_FIXTURE = """\
<html>
  <body>
    <ul class="alerts">
      <li class="alert">
        <a class="headline" href="/alerts/3">Factory explosion update</a>
        <p class="summary">Authorities issued an urgent warning.</p>
        <time datetime="2026-03-25T10:00:00Z"></time>
      </li>
    </ul>
  </body>
</html>
"""


DOMESTIC_HTML_FIXTURE = """\
<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <title>证监会动态</title>
  </head>
  <body>
    <div class="news-list">
      <div class="item">
        <h3 class="headline"><a href="/csrc/c100028/c7654321/content.shtml"><span>证监会发布市场监管新规</span></a></h3>
      </div>
    </div>
  </body>
</html>
"""


def test_rss_adapter_normalizes_entries():
    from engine.news_radar.adapters.rss import RSSNewsAdapter

    source = NewsSource(
        source_key="rss-1",
        source_name="RSS One",
        source_type="rss",
        url="https://example.com/rss.xml",
        enabled=True,
    )

    items = RSSNewsAdapter(source).parse(RSS_FIXTURE)

    assert items[0].title == "Breaking policy update"
    assert items[0].source_type == "rss"


def test_json_adapter_maps_items():
    from engine.news_radar.adapters.json_feed import JSONFeedNewsAdapter

    source = NewsSource(
        source_key="json-1",
        source_name="JSON One",
        source_type="json",
        url="https://example.com/api/news",
        enabled=True,
        config={
            "items_path": "items",
            "title_field": "title",
            "url_field": "url",
            "summary_field": "summary",
            "published_at_field": "published_at",
        },
    )

    items = JSONFeedNewsAdapter(source).parse(JSON_FIXTURE)

    assert items[0].title == "Regulator notice"
    assert items[0].url == "https://example.com/api/news/2"


def test_html_adapter_extracts_list_rows():
    from engine.news_radar.adapters.html_list import HTMLListNewsAdapter

    source = NewsSource(
        source_key="html-1",
        source_name="HTML One",
        source_type="html",
        url="https://example.com/news",
        enabled=True,
        config={
            "item_selector": ".alerts .alert",
            "link_selector": ".headline",
            "summary_selector": ".summary",
            "time_selector": "time",
        },
    )

    items = HTMLListNewsAdapter(source).parse(HTML_FIXTURE)

    assert items[0].url.startswith("https://example.com/")
    assert items[0].summary == "Authorities issued an urgent warning."


def test_html_adapter_handles_domestic_list_pages_with_missing_summary():
    from engine.news_radar.adapters.html_list import HTMLListNewsAdapter

    source = NewsSource(
        source_key="csrc-news",
        source_name="证监会",
        source_type="html",
        url="https://www.csrc.gov.cn",
        enabled=True,
        source_tier="official",
        region="domestic",
        access_mode="public",
        config={
            "item_selector": ".news-list .item",
            "link_selector": ".headline a",
            "summary_selector": ".summary",
            "time_selector": "time",
        },
    )

    items = HTMLListNewsAdapter(source).parse(DOMESTIC_HTML_FIXTURE)

    assert items[0].title == "证监会发布市场监管新规"
    assert items[0].url.startswith("https://www.csrc.gov.cn/")
    assert items[0].summary == ""
