# Global News Radar Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a first-class `新闻雷达` feature that ingests broad public-web news, classifies `普通 / 重要 / 标红`, immediately pushes `重要 / 标红` items to Feishu, and exposes the feature in both the dashboard and a dedicated `/news` page.

**Architecture:** Build the news radar as an additive domain beside the existing daily recommendation pipeline. Keep source ingestion, normalization, clustering, scoring, persistence, and Feishu alerting inside a focused `engine/news_radar/` package, then surface read models through the existing FastAPI + Jinja app without mixing news semantics into stock recommendation logic.

**Tech Stack:** Python 3.11, FastAPI, Jinja2, APScheduler, SQLite, SQLAlchemy, pytest, httpx, feedparser, BeautifulSoup4

---

**Reference spec:** `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\docs\specs\2026-03-25-global-news-radar-design.md`

**Project root assumption:** `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar`

**Implementation notes before coding:**
- Keep the existing daily recommendation scheduler and Feishu formatter unchanged except where shared app wiring must register the new news job or navigation entry.
- Use TDD for every behavior change. Each task starts with a failing test, then minimal implementation, then verification.
- Prefer rules-based clustering and severity scoring in V1. Do not introduce LLM dependencies or heavyweight NLP packages.
- Keep push de-duplication at the event-cluster level so duplicate source articles do not spam Feishu.

## File Structure Map

**Packaging and operator config**
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\pyproject.toml`
  - Add fetch/parsing dependencies required by the radar adapters.
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\.env.example`
  - Document radar-related runtime settings.
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\README.md`
  - Document source catalog, manual run command, and alert behavior.

**Configuration**
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\config\settings.py`
  - Add radar enable flag, poll interval, cooldown, thresholds, and source catalog path.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\config\news_source_catalog.json`
  - Versioned starter catalog covering RSS, JSON/API, and HTML list sources.

**Database**
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\db\models.py`
  - Add `news_sources`, `news_items`, `news_clusters`, `news_item_cluster_links`, `news_push_events`, `news_fetch_runs`, `news_fetch_run_sources`.
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\db\init_db.py`
  - Ensure new radar tables are created in the existing app database.

**News radar domain**
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\__init__.py`
  - Package marker.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\types.py`
  - Shared dataclasses/enums for candidates, normalized items, cluster decisions, and run summaries.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\catalog.py`
  - Load and validate source definitions from JSON.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\text.py`
  - Title normalization, canonical hash helpers, similarity keys, keyword extraction.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\scoring.py`
  - Heat/impact scoring and `普通 / 重要 / 标红` classification rules.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\clustering.py`
  - Exact duplicate detection, near-duplicate matching, and cluster assignment/escalation logic.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\repository.py`
  - SQLite/SQLAlchemy persistence for sources, items, clusters, runs, and push audit rows.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\queries.py`
  - Read-model queries for dashboard summary, `/news` stream, cluster cards, and status panel.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\service.py`
  - End-to-end polling pipeline orchestration.

**Source adapters**
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\adapters\__init__.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\adapters\base.py`
  - Shared adapter contract and HTTP fetch helpers.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\adapters\rss.py`
  - RSS/Atom parsing.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\adapters\json_feed.py`
  - JSON/API mapping.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\adapters\html_list.py`
  - HTML list-page scraping with selector config.

**Feishu and jobs**
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\integrations\feishu\news_formatter.py`
  - Dedicated alert formatter for `重要 / 标红` news.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\scripts\run_news_radar_job.py`
  - Manual one-shot entrypoint for polling the news radar.
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\main.py`
  - Register a separate APScheduler job for radar polling without disturbing the daily recommendation job.

**Web UI**
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\web\routes.py`
  - Add `/news` and dashboard radar summary data loading.
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\templates\base.html`
  - Add `新闻雷达` top-nav entry.
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\templates\dashboard.html`
  - Add compact radar entry card showing red alert count, latest title, and last fetch time.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\templates\news.html`
  - Dedicated radar page with red strip, stream, cluster cards, and status panel.
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\static\css\app.css`
  - Add radar-specific layout and importance-level visual tokens.

**Tests**
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_news_radar_config.py`
  - Settings and source catalog coverage.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_news_radar_adapters.py`
  - RSS / JSON / HTML adapter normalization.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_news_radar_scoring.py`
  - Duplicate detection, clustering, severity, cooldown, and escalation rules.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_news_radar_pipeline.py`
  - One polling cycle, partial source failure, push suppression, and severity upgrade behavior.
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_web_routes.py`
  - Verify nav entry, dashboard radar card, and `/news` rendering.
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_daily_job.py`
  - Guard against regressions in the existing daily recommendation job after scheduler changes.

## Chunk 1: Settings, Source Catalog, and Schema Foundation

### Task 1: Extend runtime settings and define the starter source catalog

**Files:**
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\pyproject.toml`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\config\settings.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\config\news_source_catalog.json`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\catalog.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_news_radar_config.py`

- [ ] **Step 1: Write the failing settings/catalog tests**

```python
def test_load_settings_exposes_news_radar_defaults(monkeypatch):
    monkeypatch.delenv("NEWS_RADAR_ENABLED", raising=False)
    settings = load_settings()
    assert settings.news_radar_enabled is True
    assert settings.news_radar_poll_interval_minutes == 3
    assert settings.news_radar_source_catalog_path.endswith("news_source_catalog.json")


def test_catalog_loads_mixed_source_types(tmp_path):
    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(
        '[{"source_key":"rss-1","source_type":"rss","enabled":true},'
        '{"source_key":"json-1","source_type":"json","enabled":true},'
        '{"source_key":"html-1","source_type":"html","enabled":true}]',
        encoding="utf-8",
    )
    sources = load_source_catalog(catalog_path)
    assert {item.source_type for item in sources} == {"rss", "json", "html"}
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_news_radar_config.py -q`
Expected: FAIL because the settings fields, loader, and catalog file do not exist yet.

- [ ] **Step 3: Implement the minimal configuration layer**

```python
class AppSettings(BaseModel):
    news_radar_enabled: bool = True
    news_radar_poll_interval_minutes: int = 3
    news_radar_push_cooldown_minutes: int = 30
    news_radar_source_catalog_path: str = "config/news_source_catalog.json"
    news_radar_http_timeout_seconds: int = 8
```

- [ ] **Step 4: Add the starter source catalog and dependencies**

```json
[
  {
    "source_key": "reuters-world",
    "source_name": "Reuters World",
    "source_type": "rss",
    "enabled": true,
    "url": "https://feeds.reuters.com/Reuters/worldNews"
  }
]
```

- [ ] **Step 5: Run the tests again**

Run: `pytest tests/test_news_radar_config.py -q`
Expected: PASS

- [ ] **Step 6: Commit**

Run: `git add pyproject.toml config/settings.py config/news_source_catalog.json engine/news_radar/catalog.py tests/test_news_radar_config.py`
Run: `git commit -m feat:add_news_radar_config`

### Task 2: Add dedicated news radar tables to the app database

**Files:**
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\db\models.py`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\db\init_db.py`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_bootstrap_project.py`

- [ ] **Step 1: Write the failing schema test**

```python
def test_init_db_creates_news_radar_tables(tmp_path):
    db_path = tmp_path / "app.db"
    init_db(db_path)
    names = set(read_table_names(db_path))
    assert "news_items" in names
    assert "news_clusters" in names
    assert "news_push_events" in names
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_bootstrap_project.py::test_init_db_creates_news_radar_tables -q`
Expected: FAIL because the new ORM models are not defined yet.

- [ ] **Step 3: Implement the minimal schema**

```python
class NewsItem(Base):
    __tablename__ = "news_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(Integer, index=True)
    url: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    canonical_hash: Mapped[str] = mapped_column(String(64), index=True)
    importance_level: Mapped[str] = mapped_column(String(16), default="normal")
    push_status: Mapped[str] = mapped_column(String(16), default="pending")
```

- [ ] **Step 4: Run the test again**

Run: `pytest tests/test_bootstrap_project.py::test_init_db_creates_news_radar_tables -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git add app/db/models.py app/db/init_db.py tests/test_bootstrap_project.py`
Run: `git commit -m feat:add_news_radar_schema`

## Chunk 2: Adapters, Normalization, and Severity Rules

### Task 3: Create the normalized candidate contract and source adapters

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\types.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\adapters\__init__.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\adapters\base.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\adapters\rss.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\adapters\json_feed.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\adapters\html_list.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_news_radar_adapters.py`

- [ ] **Step 1: Write the failing adapter tests**

```python
def test_rss_adapter_normalizes_entries():
    items = RSSNewsAdapter(source).parse(RSS_FIXTURE)
    assert items[0].title == "Breaking policy update"
    assert items[0].source_type == "rss"


def test_html_adapter_extracts_list_rows():
    items = HTMLListNewsAdapter(source).parse(HTML_FIXTURE)
    assert items[0].url.startswith("https://example.com/")
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_news_radar_adapters.py -q`
Expected: FAIL because the adapter classes and candidate types do not exist yet.

- [ ] **Step 3: Implement the minimal adapter contract**

```python
@dataclass
class NewsCandidate:
    source_key: str
    source_name: str
    source_type: str
    title: str
    summary: str
    content: str
    url: str
    published_at: datetime | None
    fetched_at: datetime
    raw_payload: dict[str, Any]
```

- [ ] **Step 4: Run the tests again**

Run: `pytest tests/test_news_radar_adapters.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git add engine/news_radar/types.py engine/news_radar/adapters tests/test_news_radar_adapters.py`
Run: `git commit -m feat:add_news_radar_adapters`

### Task 4: Implement text normalization, clustering, severity scoring, and cooldown decisions

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\text.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\scoring.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\clustering.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_news_radar_scoring.py`

- [ ] **Step 1: Write the failing clustering and scoring tests**

```python
def test_duplicate_titles_share_similarity_key():
    left = build_candidate(title="【快讯】监管发布新规")
    right = build_candidate(title="监管发布新规 - 快讯")
    assert similarity_key(left.title) == similarity_key(right.title)


def test_severity_upgrade_allows_one_red_push():
    decision = decide_alert(
        previous_level="important",
        current_level="red",
        cooldown_minutes=30,
        last_pushed_at=datetime(2026, 3, 25, 10, 0),
        now=datetime(2026, 3, 25, 10, 5),
    )
    assert decision.should_push is True
    assert decision.reason == "severity_upgrade"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_news_radar_scoring.py -q`
Expected: FAIL because normalization, classification, and alert decision helpers do not exist yet.

- [ ] **Step 3: Implement the rules-based decision modules**

```python
RED_KEYWORDS = {"制裁", "爆炸", "停牌", "网络攻击", "流动性危机", "监管处罚"}

def classify_importance(heat_score: float, impact_score: float, keywords: set[str]) -> str:
    if keywords & RED_KEYWORDS or impact_score >= 90:
        return "red"
    if heat_score + impact_score >= 110:
        return "important"
    return "normal"
```

- [ ] **Step 4: Run the tests again**

Run: `pytest tests/test_news_radar_scoring.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git add engine/news_radar/text.py engine/news_radar/scoring.py engine/news_radar/clustering.py tests/test_news_radar_scoring.py`
Run: `git commit -m feat:add_news_radar_rules`

## Chunk 3: Persistence, Polling Pipeline, and Feishu Alerting

### Task 5: Build the repository and one-cycle polling pipeline

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\repository.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\service.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_news_radar_pipeline.py`

- [ ] **Step 1: Write the failing end-to-end pipeline tests**

```python
def test_poll_cycle_persists_clustered_items_and_run_status(tmp_path):
    result = run_news_radar_cycle(settings, http_client=fake_client, feishu_client=fake_feishu)
    assert result.new_item_count == 2
    assert result.new_cluster_count == 1
    assert result.run_status == "partial_success"


def test_duplicate_source_article_is_saved_but_not_re_pushed(tmp_path):
    first = run_news_radar_cycle(settings, http_client=fake_client, feishu_client=fake_feishu)
    second = run_news_radar_cycle(settings, http_client=fake_client, feishu_client=fake_feishu)
    assert first.push_count == 1
    assert second.push_count == 0
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_news_radar_pipeline.py -q`
Expected: FAIL because the repository and orchestration service do not exist yet.

- [ ] **Step 3: Implement the minimal persistence and orchestration path**

```python
def run_news_radar_cycle(settings, http_client, feishu_client):
    run_id = repo.start_run()
    for source in catalog.enabled_sources():
        try:
            candidates = adapter.fetch_candidates(http_client)
            repo.record_source_success(run_id, source, fetched_count=len(candidates))
        except Exception as exc:
            repo.record_source_failure(run_id, source, str(exc))
            continue
```

- [ ] **Step 4: Run the tests again**

Run: `pytest tests/test_news_radar_pipeline.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git add engine/news_radar/repository.py engine/news_radar/service.py tests/test_news_radar_pipeline.py`
Run: `git commit -m feat:add_news_radar_pipeline`

### Task 6: Add dedicated Feishu news formatting and a separate scheduler job

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\integrations\feishu\news_formatter.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\scripts\run_news_radar_job.py`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\main.py`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_daily_job.py`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_news_radar_pipeline.py`

- [ ] **Step 1: Write the failing alert and scheduler tests**

```python
def test_red_alert_formatter_includes_reason_and_source_count():
    message = render_news_alert(cluster_payload(level="red", source_count=3))
    assert "标红" in message
    assert "3个来源" in message


def test_create_app_registers_news_radar_job(monkeypatch):
    app = create_app()
    assert scheduler.get_job("news_radar_poll") is not None
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_news_radar_pipeline.py::test_red_alert_formatter_includes_reason_and_source_count tests/test_daily_job.py -q`
Expected: FAIL because the formatter, job entrypoint, and scheduler registration are missing.

- [ ] **Step 3: Implement alert formatting and scheduler wiring**

```python
scheduler.add_job(
    run_news_radar_job,
    "interval",
    minutes=settings.news_radar_poll_interval_minutes,
    id="news_radar_poll",
    replace_existing=True,
)
```

- [ ] **Step 4: Run the tests again**

Run: `pytest tests/test_news_radar_pipeline.py tests/test_daily_job.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git add integrations/feishu/news_formatter.py scripts/run_news_radar_job.py app/main.py tests/test_daily_job.py tests/test_news_radar_pipeline.py`
Run: `git commit -m feat:add_news_radar_job`

## Chunk 4: Feature Entry, Radar Page, and Read Models

### Task 7: Add dashboard summary queries and the `/news` route

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\engine\news_radar\queries.py`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\web\routes.py`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_web_routes.py`

- [ ] **Step 1: Write the failing route tests**

```python
def test_dashboard_shows_news_radar_summary_card(tmp_path, monkeypatch):
    response = client.get("/")
    assert "新闻雷达" in response.text
    assert "最近标红" in response.text


def test_news_page_renders_red_alert_strip_and_status_panel(tmp_path, monkeypatch):
    response = client.get("/news")
    assert response.status_code == 200
    assert "实时新闻流" in response.text
    assert "雷达状态" in response.text
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_web_routes.py -q`
Expected: FAIL because the dashboard summary and `/news` route are not implemented yet.

- [ ] **Step 3: Implement the read-model queries and route context**

```python
@router.get("/news", response_class=HTMLResponse)
def news_page(request: Request, level: str = "all", source: str = "", keyword: str = ""):
    context = build_news_page_context(level=level, source=source, keyword=keyword)
    return templates.TemplateResponse("news.html", {"request": request, **context})
```

- [ ] **Step 4: Run the tests again**

Run: `pytest tests/test_web_routes.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git add engine/news_radar/queries.py app/web/routes.py tests/test_web_routes.py`
Run: `git commit -m feat:add_news_radar_routes`

### Task 8: Build the navigation entry, dashboard card, and dedicated radar page UI

**Files:**
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\templates\base.html`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\templates\dashboard.html`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\templates\news.html`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\app\static\css\app.css`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_web_routes.py`

- [ ] **Step 1: Write the failing UI assertions**

```python
def test_base_nav_links_to_news_radar(client):
    response = client.get("/")
    assert '<a href="/news">新闻雷达</a>' in response.text


def test_news_page_shows_level_badges_and_push_state(client):
    response = client.get("/news")
    assert "标红" in response.text
    assert "已推送" in response.text
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_web_routes.py -q`
Expected: FAIL because the templates and styling do not yet expose the required UI blocks.

- [ ] **Step 3: Implement the UI**

```html
<section class="news-red-strip">
  <h2>最近标红</h2>
  {% for item in red_alerts %}
  <article class="news-alert-card level-red">
    <a href="{{ item.url }}">{{ item.title }}</a>
    <span>{{ item.highlight_reason }}</span>
  </article>
  {% endfor %}
</section>
```

- [ ] **Step 4: Run the tests again**

Run: `pytest tests/test_web_routes.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git add app/templates/base.html app/templates/dashboard.html app/templates/news.html app/static/css/app.css tests/test_web_routes.py`
Run: `git commit -m feat:add_news_radar_ui`

## Chunk 5: Regression Protection, Docs, and Final Verification

### Task 9: Document operation and protect existing recommendation behavior

**Files:**
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\README.md`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\.env.example`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\.worktrees\codex\global-news-radar\tests\test_daily_job.py`

- [ ] **Step 1: Write the failing regression/documentation smoke test**

```python
def test_existing_daily_job_still_runs_with_news_scheduler_present(tmp_path, monkeypatch):
    result = run_daily_job()
    assert result["merged_count"] >= 1
```

- [ ] **Step 2: Run the regression tests to verify the baseline still holds**

Run: `pytest tests/test_daily_job.py tests/test_web_routes.py tests/test_news_radar_pipeline.py -q`
Expected: PASS for completed chunks; FAIL only if scheduler wiring or route changes regress the daily recommendation flow.

- [ ] **Step 3: Update the operator docs**

```bash
python scripts/run_news_radar_job.py
uvicorn app.main:app --reload
```

- [ ] **Step 4: Run the full suite**

Run: `pytest -q`
Expected: PASS

- [ ] **Step 5: Optional manual smoke check**

Run: `python scripts/run_news_radar_job.py`
Expected: JSON summary with run status, fetched source count, inserted item count, and push count.

- [ ] **Step 6: Commit**

Run: `git add README.md .env.example tests/test_daily_job.py`
Run: `git commit -m docs:add_news_radar_runbook`

## Verification Commands

Run these as each chunk lands:

```bash
pytest tests/test_news_radar_config.py -q
pytest tests/test_bootstrap_project.py::test_init_db_creates_news_radar_tables -q
pytest tests/test_news_radar_adapters.py -q
pytest tests/test_news_radar_scoring.py -q
pytest tests/test_news_radar_pipeline.py -q
pytest tests/test_web_routes.py -q
pytest tests/test_daily_job.py -q
pytest -q
python scripts/run_news_radar_job.py
```

## Definition of Done

- `新闻雷达` appears in the top navigation and the dashboard acts as a clear entry point.
- `/news` renders the red alert strip, live stream, cluster cards, and radar status.
- Mixed-source public-web ingestion works for RSS, JSON/API, and HTML list feeds.
- Duplicate articles are stored once per canonical item, clustered by event, and only trigger Feishu once per cooldown window unless severity upgrades.
- `重要 / 标红` items are formatted with the dedicated news formatter and pushed immediately.
- Existing daily recommendation scheduler, routes, and tests continue to pass unchanged from a user perspective.

## Execution Handoff

Plan complete and saved to `docs/plans/2026-03-25-global-news-radar.md`. Ready to execute.
