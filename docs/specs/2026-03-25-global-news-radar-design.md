# Global News Radar Design

## 1. Goal

Add a new `新闻雷达` capability to the existing Web application so that it can:

- collect near-real-time news from broad public web sources instead of only stock-market data sources,
- normalize and de-duplicate multi-source news into reusable event records,
- classify `普通 / 重要 / 标红` levels,
- immediately push important or red-flagged items to Feishu,
- provide a first-class Web entry for browsing the live news stream and recent alerts.

The first version should optimize for reliable ingestion, clear operator visibility, and safe extensibility of sources rather than claiming perfect internet-wide coverage on day one.

## 2. Scope

### In Scope

- Add a `新闻雷达` navigation entry in the current Web app.
- Add a homepage summary hook so the dashboard exposes recent red alerts.
- Add a scheduled polling pipeline for multi-source public news ingestion.
- Support source adapters for:
  - `RSS / Atom`
  - `JSON / API`
  - `HTML list page scraping`
- Normalize fetched items into a unified news schema.
- De-duplicate repeated stories and cluster likely identical events.
- Score news for heat and impact, then assign `普通 / 重要 / 标红`.
- Send immediate Feishu alerts for `重要` and `标红` items.
- Persist fetched items, event clusters, source health, and push attempts.
- Show ingestion status and recent source failures in the Web UI.

### Out of Scope for V1

- Full-text semantic summarization with LLMs.
- Personalized watchlists or per-user subscriptions.
- Admin UI for editing rules and sources.
- Long-form analytics dashboards.
- Cross-platform mobile notifications outside Feishu.
- Guaranteeing exhaustive internet coverage.

## 3. Product Rules

### 3.1 Source Coverage Rule

The system should behave like a `global public news radar`, not a finance-only feed.

The initial source catalog should intentionally mix:

- mainstream headline sources,
- finance and policy sources,
- government or regulatory bulletin sources,
- global breaking-news style feeds.

V1 should make it easy to add new sources without rewriting the ingestion pipeline.

### 3.2 Importance Rule

All high-heat and high-impact items should alert, even if they are not finance-specific.

Alerting logic:

- `普通`: store and display only.
- `重要`: store, display, and push to Feishu immediately.
- `标红`: store, display with red emphasis, and push to Feishu immediately.

### 3.3 Red-Flag Rule

Any item matching one or more of the following should be eligible for `标红`:

- policy, regulation, sanctions, or enforcement events,
- war, disaster, safety incidents, or public emergency events,
- major company events with broad market or social impact,
- financial risk, liquidity stress, fraud, cyberattack, or service outage,
- multi-source repeated breaking coverage within a short window,
- strong impact keywords from a curated high-severity rule set.

### 3.4 Push De-Duplication Rule

The system must prevent Feishu spam.

Rules:

- the same canonical item or event cluster should not be pushed repeatedly,
- if a duplicate article arrives from another source, store it but do not re-push,
- if the same event’s severity escalates from `重要` to `标红`, allow one upgrade push,
- apply a cooldown window per event cluster before re-alerting.

## 4. User Experience

### 4.1 Navigation

Update the top navigation to include:

- `今日推荐`
- `新闻雷达`
- existing pages that already exist in the project

The new entry must feel like a first-class feature, not a buried diagnostic page.

### 4.2 Dashboard Hook

The existing dashboard should surface a compact news module showing:

- current count of recent `标红` items,
- latest red alert title,
- last radar fetch time,
- a direct link to the news radar page.

This lets the current homepage act as a true feature entry point.

### 4.3 News Radar Page

The `新闻雷达` page should include four blocks:

#### A. Red Alert Strip

Pinned top area showing the most recent `标红` items with:

- title,
- source,
- publication time,
- trigger reason,
- original link,
- push state.

#### B. Live Stream

Time-descending stream of fetched articles with:

- title,
- short summary,
- source tag,
- level badge,
- fetched time,
- published time,
- pushed or not pushed state.

#### C. Event Clusters

Cluster cards summarizing repeated coverage of the same event:

- canonical headline,
- source count,
- latest update time,
- cluster severity,
- related article count.

#### D. Radar Status

Operational panel showing:

- last polling time,
- number of configured sources,
- successful sources,
- failed sources,
- newly inserted items,
- newly pushed alerts,
- recent source error messages.

### 4.4 Filters

V1 filters should stay lightweight:

- level filter: `全部 / 重要 / 标红`
- source filter
- keyword search

## 5. Data Model

Add a dedicated news-radar domain instead of reusing recommendation tables.

Recommended tables:

- `news_sources`
- `news_items`
- `news_clusters`
- `news_item_cluster_links`
- `news_push_events`
- `news_fetch_runs`
- `news_fetch_run_sources`

### 5.1 `news_sources`

Purpose: configuration and source identity.

Suggested fields:

- `id`
- `source_key`
- `source_name`
- `source_type`
- `enabled`
- `base_url`
- `poll_interval_seconds`
- `parser_config_json`
- `priority_weight`

### 5.2 `news_items`

Purpose: store normalized fetched items.

Suggested fields:

- `id`
- `source_id`
- `source_item_id`
- `url`
- `title`
- `summary`
- `content`
- `keywords_json`
- `published_at`
- `fetched_at`
- `canonical_hash`
- `similarity_key`
- `heat_score`
- `impact_score`
- `importance_level`
- `is_red`
- `highlight_reason`
- `push_status`
- `pushed_at`
- `raw_payload_json`

### 5.3 `news_clusters`

Purpose: aggregate multiple articles about the same event.

Suggested fields:

- `id`
- `cluster_key`
- `canonical_title`
- `importance_level`
- `is_red`
- `highlight_reason`
- `article_count`
- `source_count`
- `first_seen_at`
- `last_seen_at`
- `last_pushed_level`
- `last_pushed_at`

### 5.4 `news_item_cluster_links`

Purpose: many-to-one relation from items to clusters.

Suggested fields:

- `id`
- `news_item_id`
- `news_cluster_id`

### 5.5 `news_push_events`

Purpose: audit Feishu push attempts.

Suggested fields:

- `id`
- `news_cluster_id`
- `news_item_id`
- `target_level`
- `push_channel`
- `push_status`
- `payload_snapshot`
- `created_at`

### 5.6 `news_fetch_runs`

Purpose: one poll cycle summary.

Suggested fields:

- `id`
- `started_at`
- `finished_at`
- `new_item_count`
- `new_cluster_count`
- `push_count`
- `run_status`

### 5.7 `news_fetch_run_sources`

Purpose: per-source health and failure logging.

Suggested fields:

- `id`
- `fetch_run_id`
- `source_id`
- `fetched_count`
- `inserted_count`
- `error_message`
- `source_status`

## 6. Ingestion Architecture

### 6.1 Adapter Design

Create a source adapter layer with one normalized output contract.

Recommended adapter interface:

- fetch raw entries from one source,
- map raw fields into a normalized `NewsCandidate`,
- tolerate partial parsing failures,
- return structured errors rather than crashing the full run.

Adapter implementations:

- `rss_adapter.py`
- `json_adapter.py`
- `html_adapter.py`

### 6.2 Normalized Candidate

Every adapter should emit the same shape:

- `source_key`
- `source_name`
- `source_type`
- `title`
- `summary`
- `content`
- `url`
- `published_at`
- `fetched_at`
- `raw_payload`

### 6.3 Pipeline

Recommended processing order:

1. load enabled sources,
2. fetch source entries,
3. normalize into candidates,
4. reject invalid items,
5. compute canonical hash and similarity key,
6. de-duplicate known items,
7. assign or create event cluster,
8. compute heat and impact,
9. persist item and cluster updates,
10. decide alerting,
11. push Feishu if needed,
12. persist push audit,
13. persist run health summary.

### 6.4 Failure Handling

The full run must survive single-source failures.

Rules:

- if one source fails, record the failure and continue,
- if one item fails to parse, skip the item and continue,
- if Feishu push fails, mark the event as failed and keep it visible for retry or inspection,
- if the polling cycle partially fails, the run is still recorded with partial status.

## 7. De-Duplication and Clustering

### 7.1 Exact Duplicate Rule

If an item matches an existing URL or canonical hash, treat it as the same article.

### 7.2 Near-Duplicate Rule

Use a normalized title similarity key to collapse obvious reprints.

Normalization should remove:

- punctuation noise,
- repeated whitespace,
- standard bracket or prefix variations,
- source-specific headline suffixes,
- case differences for English text.

### 7.3 Event Cluster Rule

If new items are not exact duplicates but appear to describe the same event within a short time window, link them into one cluster.

V1 clustering should stay rules-based:

- normalized title overlap,
- keyword overlap,
- publication-time proximity.

Avoid expensive NLP dependencies in V1.

## 8. Scoring and Alert Rules

### 8.1 Heat Score

Heat score should reflect:

- repeated reporting by multiple sources,
- recency,
- headline urgency markers,
- source priority weight.

### 8.2 Impact Score

Impact score should reflect:

- policy or regulatory significance,
- public safety or macro risk,
- company or market significance,
- severity keyword matches,
- cluster breadth.

### 8.3 Final Level

Suggested V1 rule:

- `标红` if high-severity keywords hit or impact score crosses a hard threshold,
- `重要` if heat plus impact crosses an alert threshold,
- `普通` otherwise.

### 8.4 Explainability

Every important or red item should store the human-readable reason used for highlighting.

Examples:

- `命中高危关键词：制裁, 停牌, 爆炸`
- `3个来源在20分钟内重复报道`
- `政策/监管类来源 + 高影响评分`

## 9. Feishu Push

### 9.1 Push Content

News alerts should use a dedicated formatter rather than the daily recommendation formatter.

Each alert should include:

- level marker,
- title,
- source,
- published time,
- highlight reason,
- article link,
- cluster source count when relevant.

### 9.2 Alert Style

- `重要` alerts should be concise and readable.
- `标红` alerts should use stronger wording and visual emphasis in plain text.

### 9.3 Retry Visibility

Failed push attempts should be visible in the radar status area and the stored audit log.

## 10. Scheduling

Add a separate scheduler job for news polling.

Recommended defaults:

- polling frequency: every `3` minutes,
- Feishu alerts: immediate during the polling cycle,
- recommendation daily push job remains separate.

The news job must not block or delay the existing recommendation scheduler.

## 11. Web Architecture Changes

### 11.1 Routes

Add routes for:

- `/news`
- optional detail route such as `/news/clusters/{cluster_id}`

### 11.2 Templates

Add one dedicated template for the radar page and update shared layout files:

- navigation update in `base.html`,
- radar entry summary on `dashboard.html`,
- full radar page in a new template.

### 11.3 Styling

Preserve the project’s current warm paper-like theme, but add level-specific visual tokens:

- neutral surfaces for ordinary items,
- amber accents for important items,
- muted red emphasis for red alerts.

The design should feel information-dense and intentional without clashing with the existing site.

## 12. Configuration

Extend settings with dedicated news-radar configuration:

- enable or disable radar scheduler,
- polling interval,
- cooldown minutes,
- source catalog path,
- alert thresholds,
- source timeout.

Store source definitions in a versioned config file rather than hardcoding them in routes.

## 13. Testing Strategy

### 13.1 Unit Tests

Cover:

- adapter normalization,
- title normalization,
- duplicate detection,
- cluster assignment,
- importance classification,
- alert eligibility,
- Feishu formatter output.

### 13.2 Integration Tests

Cover:

- one polling cycle with multiple sources,
- duplicate sources feeding one cluster,
- severity upgrade from `重要` to `标红`,
- push suppression during cooldown,
- route rendering for dashboard entry and radar page.

### 13.3 Regression Protection

Existing recommendation features and scheduler wiring must keep working unchanged.

## 14. Implementation Notes

Build this as an additive module that sits beside the existing recommendation pipeline.

Do not:

- overload recommendation tables with news semantics,
- mix radar push formatting with stock recommendation formatting,
- make the route layer responsible for ingestion logic.

Prefer focused modules for:

- ingestion,
- normalization,
- scoring,
- persistence,
- push formatting,
- route queries.

## 15. Deliverables

V1 is complete when the project has:

- an isolated news-radar ingestion pipeline,
- persistent news and cluster storage,
- immediate Feishu alerts for `重要 / 标红`,
- a `新闻雷达` navigation entry,
- a dashboard summary entry point,
- a dedicated radar page,
- source/run health visibility,
- tests for ingest, scoring, pushing, and page rendering.
