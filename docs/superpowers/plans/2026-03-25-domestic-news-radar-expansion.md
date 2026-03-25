# Domestic News Radar Expansion Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expand `新闻雷达` with domestic official sources, authenticated Tushare ingestion, stronger China-market severity rules, and richer dashboard and `/news` entry-state visibility without breaking the existing global radar flow.

**Architecture:** Keep the current polling cycle and clustering pipeline, but extend source metadata so the system understands authority, region, and access mode. Add one small authenticated Tushare fetch module that returns normalized rows into the existing candidate pipeline, then tighten severity promotion so `red` is reserved for official or strongly corroborated events. Finish by expanding the source catalog and exposing the new dimensions in the dashboard and news page filters.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy models plus sqlite3 access, httpx, Jinja2 templates, pytest

---

## Chunk 1: Source Metadata And Persistence Foundation

### Task 1: Extend settings and catalog parsing for domestic authenticated sources

**Files:**
- Modify: `config/settings.py`
- Modify: `.env.example`
- Modify: `engine/news_radar/types.py`
- Modify: `engine/news_radar/catalog.py`
- Modify: `tests/test_news_radar_config.py`

- [ ] **Step 1: Write the failing configuration tests**

```python
def test_load_settings_exposes_tushare_defaults(monkeypatch):
    from config.settings import load_settings

    monkeypatch.delenv("TUSHARE_TOKEN", raising=False)
    monkeypatch.delenv("TUSHARE_NEWS_ENABLED", raising=False)
    monkeypatch.delenv("TUSHARE_NEWS_CHANNELS", raising=False)

    settings = load_settings()

    assert settings.tushare_token == ""
    assert settings.tushare_news_enabled is True
    assert settings.tushare_news_channels == ("cls", "yicai", "wallstreetcn", "eastmoney", "10jqka", "sina")


def test_catalog_loads_source_tier_region_and_access_mode(tmp_path: Path):
    from engine.news_radar.catalog import load_source_catalog

    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(
        json.dumps(
            [
                {
                    "source_key": "tushare-news",
                    "source_name": "Tushare News",
                    "source_type": "json",
                    "enabled": True,
                    "url": "https://api.tushare.pro",
                    "source_tier": "aggregated",
                    "region": "domestic",
                    "access_mode": "authenticated",
                    "config": {"provider": "tushare", "interface": "news"},
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    source = load_source_catalog(catalog_path)[0]

    assert source.source_tier == "aggregated"
    assert source.region == "domestic"
    assert source.access_mode == "authenticated"


def test_catalog_defaults_existing_public_sources_to_media_global_public(tmp_path: Path):
    from engine.news_radar.catalog import load_source_catalog

    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(
        json.dumps(
            [
                {
                    "source_key": "legacy-rss",
                    "source_name": "Legacy RSS",
                    "source_type": "rss",
                    "enabled": True,
                    "url": "https://example.com/rss.xml",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    source = load_source_catalog(catalog_path)[0]

    assert source.source_tier == "media"
    assert source.region == "global"
    assert source.access_mode == "public"
```

- [ ] **Step 2: Run the config tests to verify they fail**

Run: `pytest tests/test_news_radar_config.py -v`

Expected: FAIL because settings do not yet expose Tushare fields and `NewsSource` does not yet validate or store `source_tier`, `region`, and `access_mode`.

- [ ] **Step 3: Write the minimal configuration implementation**

Implement:

- `AppSettings.tushare_token`
- `AppSettings.tushare_news_enabled`
- `AppSettings.tushare_news_channels`
- tuple parsing helper for comma-delimited channel env vars
- `NewsSource.source_tier`, `NewsSource.region`, and `NewsSource.access_mode`
- validation for `source_tier in {"official", "aggregated", "media"}`
- validation for `region in {"domestic", "global"}`
- validation for `access_mode in {"public", "authenticated"}`
- `.env.example` documentation for the three Tushare env vars
- catalog loading defaults that preserve existing sources as `media/global/public` unless the catalog overrides them

- [ ] **Step 4: Run the config tests to verify they pass**

Run: `pytest tests/test_news_radar_config.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config/settings.py .env.example engine/news_radar/types.py engine/news_radar/catalog.py tests/test_news_radar_config.py
git commit -m "feat: add domestic source metadata and tushare settings"
```

### Task 2: Persist source metadata and source-run failure semantics in the app database

**Files:**
- Modify: `app/db/models.py`
- Modify: `app/db/init_db.py`
- Modify: `engine/news_radar/repository.py`
- Create: `tests/test_news_radar_repository.py`

- [ ] **Step 1: Write the failing repository tests**

```python
def test_ensure_source_persists_source_metadata(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository
    from engine.news_radar.types import NewsSource

    repo = NewsRadarRepository(tmp_path / "app.db")
    source = NewsSource(
        source_key="csrc-news",
        source_name="CSRC",
        source_type="html",
        enabled=True,
        url="https://www.csrc.gov.cn",
        source_tier="official",
        region="domestic",
        access_mode="public",
    )

    source_id = repo.ensure_source(source)
    row = repo.get_source(source_id)

    assert row["source_tier"] == "official"
    assert row["region"] == "domestic"
    assert row["access_mode"] == "public"


def test_record_source_run_keeps_nonfatal_failure_reason(tmp_path: Path):
    from engine.news_radar.repository import NewsRadarRepository
    from engine.news_radar.types import NewsSource

    repo = NewsRadarRepository(tmp_path / "app.db")
    run_id = repo.start_run(datetime(2026, 3, 25, 10, 0, tzinfo=timezone.utc))
    source_id = repo.ensure_source(
        NewsSource(
            source_key="tushare-news",
            source_name="Tushare News",
            source_type="json",
            enabled=True,
            url="https://api.tushare.pro",
            source_tier="aggregated",
            region="domestic",
            access_mode="authenticated",
        )
    )

    repo.record_source_run(
        run_id,
        source_id,
        "not_configured",
        fetched_count=0,
        error_message="missing TUSHARE_TOKEN",
    )

    row = repo.list_run_sources(run_id)[0]
    assert row["fetch_status"] == "not_configured"
    assert "TUSHARE_TOKEN" in row["error_message"]
```

- [ ] **Step 2: Run the repository tests to verify they fail**

Run: `pytest tests/test_news_radar_repository.py -v`

Expected: FAIL because the schema does not yet include the extra source metadata columns or helper accessors.

- [ ] **Step 3: Write the minimal persistence implementation**

Implement:

- `news_sources.source_tier`, `news_sources.region`, `news_sources.access_mode`
- a lightweight schema-backfill helper in `app/db/init_db.py` that inspects `pragma_table_info` and adds missing news-radar columns for existing sqlite files
- repository updates so `ensure_source()` writes the new metadata
- repository read helpers used only by tests and UI-safe queries, such as `get_source()` and `list_run_sources()`
- no change to existing recommendation tables or unrelated schema

- [ ] **Step 4: Run the repository and config tests to verify they pass**

Run: `pytest tests/test_news_radar_repository.py tests/test_news_radar_config.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/db/models.py app/db/init_db.py engine/news_radar/repository.py tests/test_news_radar_repository.py tests/test_news_radar_config.py
git commit -m "feat: persist news source metadata in sqlite"
```

## Chunk 2: Authenticated Tushare Ingestion And Severity Control

### Task 3: Add authenticated Tushare fetch normalization with bounded failure handling

**Files:**
- Create: `engine/news_radar/tushare.py`
- Modify: `engine/news_radar/service.py`
- Modify: `tests/test_news_radar_adapters.py`
- Create: `tests/test_news_radar_tushare.py`

- [ ] **Step 1: Write the failing Tushare fetch tests**

```python
def test_tushare_news_fetch_normalizes_rows_and_channels():
    source = NewsSource(
        source_key="tushare-news",
        source_name="Tushare News",
        source_type="json",
        enabled=True,
        url="https://api.tushare.pro",
        source_tier="aggregated",
        region="domestic",
        access_mode="authenticated",
        config={"provider": "tushare", "interface": "news", "limit": 20},
    )

    result = fetch_tushare_candidates(
        http_client=fake_client,
        source=source,
        token="demo-token",
        channels=("cls", "yicai"),
    )

    assert result.fetch_status == "success"
    assert result.fetched_count == 2
    assert result.candidates[0].source_key == "tushare-news"


def test_tushare_missing_token_returns_not_configured():
    result = fetch_tushare_candidates(
        http_client=fake_client,
        source=source,
        token="",
        channels=("cls",),
    )

    assert result.fetch_status == "not_configured"
    assert result.candidates == []


def test_tushare_permission_denied_is_scoped_failure():
    result = fetch_tushare_candidates(
        http_client=fake_client_returning_code_2014,
        source=source,
        token="demo-token",
        channels=("cls",),
    )

    assert result.fetch_status == "permission_denied"
    assert "2014" in result.error_message
```

- [ ] **Step 2: Run the focused Tushare tests to verify they fail**

Run: `pytest tests/test_news_radar_tushare.py tests/test_news_radar_adapters.py -v`

Expected: FAIL because there is no authenticated fetch module and the service still assumes every source is a simple `GET source.url`.

- [ ] **Step 3: Write the minimal authenticated fetch implementation**

Implement:

- `engine/news_radar.tushare.fetch_tushare_candidates(...)`
- a small result dataclass containing `fetch_status`, `error_message`, `fetched_count`, and `candidates`
- support for `news`, `major_news`, and `cctv_news`
- POST request payloads that include the configured interface name, token, bounded row limit, and `src` channel when the interface is `news`
- normalization from returned Tushare rows into `NewsCandidate`
- status mapping for `missing token -> not_configured`, remote permission denial -> `permission_denied`, empty payload -> `success` with zero rows, other transport/parser failures -> `failed`
- no aggressive retry loop inside a single poll cycle

- [ ] **Step 4: Run the focused Tushare tests to verify they pass**

Run: `pytest tests/test_news_radar_tushare.py tests/test_news_radar_adapters.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add engine/news_radar/tushare.py engine/news_radar/service.py tests/test_news_radar_adapters.py tests/test_news_radar_tushare.py
git commit -m "feat: add authenticated tushare news ingestion"
```

### Task 4: Integrate source-aware severity promotion and keep Feishu pushes selective

**Files:**
- Modify: `engine/news_radar/scoring.py`
- Modify: `engine/news_radar/service.py`
- Modify: `engine/news_radar/queries.py`
- Modify: `tests/test_news_radar_scoring.py`
- Modify: `tests/test_news_radar_pipeline.py`

- [ ] **Step 1: Write the failing scoring and pipeline tests**

```python
def test_tushare_only_regulatory_headline_caps_at_important():
    source = NewsSource(
        source_key="tushare-news",
        source_name="Tushare News",
        source_type="json",
        enabled=True,
        url="https://api.tushare.pro",
        source_tier="aggregated",
        region="domestic",
        access_mode="authenticated",
    )

    level = classify_importance(source=source, title="监管处罚导致停牌", summary="快讯")

    assert level == "important"


def test_official_domestic_regulatory_headline_can_be_red():
    source = NewsSource(
        source_key="csrc-news",
        source_name="CSRC",
        source_type="html",
        enabled=True,
        url="https://www.csrc.gov.cn",
        source_tier="official",
        region="domestic",
        access_mode="public",
    )

    level = classify_importance(source=source, title="监管处罚导致停牌", summary="正式公告")

    assert level == "red"


def test_major_news_and_cctv_news_only_raise_corroboration_not_red():
    major_news_source = NewsSource(
        source_key="tushare-major-news",
        source_name="Tushare Major News",
        source_type="json",
        enabled=True,
        url="https://api.tushare.pro",
        source_tier="aggregated",
        region="domestic",
        access_mode="authenticated",
        config={"provider": "tushare", "interface": "major_news"},
    )

    cctv_source = NewsSource(
        source_key="tushare-cctv-news",
        source_name="Tushare CCTV News",
        source_type="json",
        enabled=True,
        url="https://api.tushare.pro",
        source_tier="aggregated",
        region="domestic",
        access_mode="authenticated",
        config={"provider": "tushare", "interface": "cctv_news"},
    )

    assert classify_importance(source=major_news_source, title="监管处罚导致停牌", summary="长文") == "important"
    assert classify_importance(source=cctv_source, title="宏观政策观察", summary="晚间综述") != "red"


def test_pipeline_upgrades_to_red_only_after_official_confirmation(tmp_path: Path):
    result = run_news_radar_cycle(settings, http_client=fake_client, feishu_client=fake_feishu)

    assert result.push_count == 1
    conn = sqlite3.connect(str(tmp_path / "app.db"))
    try:
        level = conn.execute(
            "select importance_level from news_clusters order by id desc limit 1"
        ).fetchone()[0]
    finally:
        conn.close()

    assert level == "red"
```

- [ ] **Step 2: Run the scoring and pipeline tests to verify they fail**

Run: `pytest tests/test_news_radar_scoring.py tests/test_news_radar_pipeline.py -v`

Expected: FAIL because severity is still keyword-only and cannot distinguish `official`, `aggregated`, or corroborated domestic events.

- [ ] **Step 3: Write the minimal severity implementation**

Implement:

- `classify_importance(source, title, summary, corroborated_source_tiers=(), corroborated_source_count=1)`
- source-aware promotion rules:
  - domestic `official` + strong regulatory/policy keywords -> `red`
  - domestic `aggregated` and `media` -> cap at `important` by themselves
  - `major_news` and `cctv_news` can add corroboration context but must never independently create a `red` cluster
  - cluster can upgrade to `red` when an `official` source joins or when corroboration crosses the chosen threshold
- new highlight reasons for official confirmation or strong corroboration
- query label mapping so new highlight reasons render readable Chinese copy
- service updates that recompute cluster level after each linked item using source metadata already stored in sqlite

- [ ] **Step 4: Run the scoring and pipeline tests to verify they pass**

Run: `pytest tests/test_news_radar_scoring.py tests/test_news_radar_pipeline.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add engine/news_radar/scoring.py engine/news_radar/service.py engine/news_radar/queries.py tests/test_news_radar_scoring.py tests/test_news_radar_pipeline.py
git commit -m "feat: make news severity aware of source authority"
```

## Chunk 3: Domestic Catalog Expansion And Feature Entry UI

### Task 5: Expand the checked-in source catalog with domestic official, media, and Tushare entries

**Files:**
- Modify: `config/news_source_catalog.json`
- Modify: `engine/news_radar/adapters/html_list.py`
- Modify: `tests/test_news_radar_adapters.py`
- Modify: `tests/test_news_radar_config.py`

- [ ] **Step 1: Write the failing catalog and parser assertions**

```python
def test_production_catalog_includes_domestic_official_and_authenticated_sources():
    sources = load_source_catalog(Path("config") / "news_source_catalog.json")

    assert "csrc-news" in {item.source_key for item in sources}
    assert "tushare-news" in {item.source_key for item in sources}
    assert any(item.region == "domestic" and item.source_tier == "official" for item in sources)
    assert any(item.access_mode == "authenticated" for item in sources)
    assert all(
        item.source_tier in {"official", "aggregated", "media"}
        and item.region in {"domestic", "global"}
        and item.access_mode in {"public", "authenticated"}
        for item in sources
    )


def test_html_adapter_handles_domestic_list_pages_with_missing_summary():
    items = HTMLListNewsAdapter(source).parse(DOMESTIC_HTML_FIXTURE)
    assert items[0].title
    assert items[0].url.startswith("https://")
```

- [ ] **Step 2: Run the catalog and adapter tests to verify they fail**

Run: `pytest tests/test_news_radar_config.py tests/test_news_radar_adapters.py -v`

Expected: FAIL because the checked-in catalog still contains only the original global sources and the HTML parser is tuned only to the simplest list structure.

- [ ] **Step 3: Update the production catalog and parser robustness**

Add catalog entries for:

- official: `csrc-news`, `sse-news`, `szse-news`, `pbc-news`, `ndrc-news`, `miit-news`, `mofcom-news`
- aggregated authenticated: `tushare-news`, `tushare-major-news`, `tushare-cctv-news`
- media: stable public pages for `cs-com-cn`, `cnstock`, `stcn`

Implementation rules:

- official entries use `source_tier="official"`, `region="domestic"`, `access_mode="public"`
- Tushare entries use `source_tier="aggregated"`, `region="domestic"`, `access_mode="authenticated"`
- media entries use `source_tier="media"`, `region="domestic"`, `access_mode="public"`
- keep secrets out of catalog config
- rely on Task 1 catalog-loader validation so the checked-in catalog proves the new metadata is accepted and deserialized cleanly
- only make the HTML adapter more tolerant of missing summary/time and nested anchors; do not introduce a second HTML parser family unless a focused failing test proves it is necessary

- [ ] **Step 4: Run the catalog and adapter tests to verify they pass**

Run: `pytest tests/test_news_radar_config.py tests/test_news_radar_adapters.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config/news_source_catalog.json engine/news_radar/adapters/html_list.py tests/test_news_radar_adapters.py tests/test_news_radar_config.py
git commit -m "feat: add domestic official media and tushare sources"
```

### Task 6: Expose domestic coverage, Tushare health, push recall, and new filters in the UI

**Files:**
- Modify: `engine/news_radar/queries.py`
- Modify: `app/web/routes.py`
- Modify: `app/templates/dashboard.html`
- Modify: `app/templates/news.html`
- Modify: `app/static/css/app.css`
- Modify: `tests/test_web_routes.py`
- Modify: `scripts/run_news_radar_job.py`

- [ ] **Step 1: Write the failing route and summary tests**

```python
def test_dashboard_shows_domestic_coverage_tushare_state_and_recent_pushes(tmp_path: Path, monkeypatch):
    response = client.get("/")
    assert "国内来源覆盖" in response.text
    assert "Tushare" in response.text
    assert "最近推送回顾" in response.text


def test_news_page_supports_tier_region_and_access_mode_filters(tmp_path: Path, monkeypatch):
    response = client.get("/news?tier=official&region=domestic&access_mode=authenticated")
    assert response.status_code == 200
    assert "来源层级" in response.text
    assert "接入方式" in response.text


def test_news_page_filters_change_the_returned_stream(tmp_path: Path, monkeypatch):
    filtered = client.get("/news?tier=official&region=domestic")
    unfiltered = client.get("/news")

    assert filtered.status_code == 200
    assert filtered.text != unfiltered.text
```

- [ ] **Step 2: Run the route tests to verify they fail**

Run: `pytest tests/test_web_routes.py -v`

Expected: FAIL because the dashboard summary does not yet expose domestic counts or recent push recall, and `/news` only supports `level`, `source`, and `keyword` filters.

- [ ] **Step 3: Write the minimal query, route, and template implementation**

Implement:

- dashboard summary fields for `domestic_source_count`, `tushare_status`, `tushare_status_label`, and `recent_pushes`
- compute `domestic_source_count` from persisted `news_sources` rows where `region="domestic"` and `enabled=1`
- compute `tushare_status` from the latest available Tushare source-run outcome when present, otherwise fall back to `connected / not_configured` based on runtime settings and token presence
- compute `recent_pushes` from the newest pushed `news_clusters` rows already recorded in sqlite, including title, importance level, source label, and pushed timestamp
- `/news` query args for `tier`, `region`, and `access_mode`
- filtered stream query predicates that join against `news_sources.source_tier`, `news_sources.region`, and `news_sources.access_mode`
- query-level tests that seed rows covering at least one official domestic source and one non-matching source so `tier`, `region`, and `access_mode` are proven to affect the returned stream rather than only rendering controls
- route plumbing for the new filters
- dashboard template updates that keep `/news` as the single feature entry while showing the extra domestic/authenticated coverage signals
- `/news` template updates for the three new filters and the richer status panel
- CSS only for the new chips, tiles, and recall list needed by these templates
- `run_news_radar_job()` return payload extension only if needed by tests or future monitoring summaries; avoid changing scheduler wiring

- [ ] **Step 4: Run the UI-focused tests to verify they pass**

Run: `pytest tests/test_web_routes.py -v`

Expected: PASS

- [ ] **Step 5: Run the full regression suite**

Run: `pytest -q`

Expected: PASS with the suite count increasing beyond the current 31 passing tests.

- [ ] **Step 6: Commit**

```bash
git add engine/news_radar/queries.py app/web/routes.py app/templates/dashboard.html app/templates/news.html app/static/css/app.css tests/test_web_routes.py scripts/run_news_radar_job.py
git commit -m "feat: surface domestic news radar coverage in the ui"
```

Plan complete and saved to `docs/superpowers/plans/2026-03-25-domestic-news-radar-expansion.md`. Continue by executing the tasks in order with TDD.
