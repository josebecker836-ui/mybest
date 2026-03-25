# Domestic News Radar Expansion Design

## 1. Goal

Extend the existing `新闻雷达` capability with stronger China-market coverage while preserving the current product rule:

- collect broadly from the public web,
- add domestic official and market-media sources,
- support one authenticated aggregation source through Tushare,
- keep `important / red` Feishu pushes selective instead of pushing every headline,
- preserve the current `新闻雷达` entry as the single feature surface for users.

This design is an additive expansion on top of the already merged global radar capability in [docs/specs/2026-03-25-global-news-radar-design.md](/D:/APP/G/a_share_daily_recommendation_web/docs/specs/2026-03-25-global-news-radar-design.md).

## 2. Product Rules

### 2.1 Coverage Rule

Domestic expansion should follow a `layered architecture with broad-first coverage`:

- official sources for authority and red-flag confidence,
- market and media sources for timeliness,
- Tushare as an authenticated aggregation source that accelerates domestic breaking-news capture,
- public media pages as supplemental coverage where structure is stable and access is open.

The system should prefer adding more sources first, then controlling noise through clustering and severity rules rather than under-collecting.

### 2.2 Alert Rule

The expansion does **not** change the current push philosophy:

- all fetched items are stored and shown in the radar page,
- only `important` and `red` clusters can push to Feishu,
- Tushare or media-only signals should not automatically become `red` without stronger evidence.

### 2.3 Source Authority Rule

Domestic sources are grouped into explicit tiers:

- `official`: regulators, exchanges, and macro-policy ministries,
- `aggregated`: authenticated or public aggregators such as Tushare,
- `media`: direct financial-news sites and public article lists.

UI, filtering, and severity logic should all understand this tiering.

## 3. Scope

### In Scope

- Add domestic official sources to the source catalog.
- Add Tushare-backed domestic news ingestion using the user’s token.
- Add domestic public media sources that are openly accessible and parser-stable.
- Extend the radar UI to expose domestic coverage and authenticated-source state.
- Extend the source model so authenticated sources can be represented without leaking secrets into versioned config.
- Add failure handling for token-missing and permission-denied source states.
- Add tests for authenticated ingestion, severity promotion rules, and the new filters/status tiles.

### Out of Scope

- Private mobile-app APIs or reverse-engineered endpoints.
- Login-required or anti-bot-heavy domestic media sources.
- Manual source management UI.
- A separate domestic-only news module or renamed page.

## 4. Source Plan

### 4.1 Official Verification Layer

The first domestic official layer should include:

- China Securities Regulatory Commission
- Shanghai Stock Exchange
- Shenzhen Stock Exchange
- People’s Bank of China
- National Development and Reform Commission
- Ministry of Industry and Information Technology
- Ministry of Commerce

These sources are the highest-confidence inputs for `red` classification when combined with strong policy, regulatory, exchange, or macro-impact signals.

### 4.2 Authenticated Aggregation Layer

Tushare should be the first authenticated source.

Planned interfaces:

- `news` as the primary real-time domestic quick-news feed,
- `major_news` as long-form supporting coverage,
- `cctv_news` as low-frequency macro context.

Recommended first `news` channels:

- `cls`
- `yicai`
- `wallstreetcn`
- `eastmoney`
- `10jqka`
- `sina`

Role by interface:

- `news`: primary timeliness booster, default ceiling `important`
- `major_news`: supporting context and confidence boost, not an independent `red` trigger
- `cctv_news`: macro context source, low-frequency, not an independent `red` trigger

### 4.3 Public Media Supplemental Layer

The first public domestic media layer should include open, stable pages such as:

- China Securities Journal / 中证网
- China Securities Net / 中国证券网
- Securities Times / 证券时报
- other openly accessible list pages only if HTML structure is stable enough for the current parser model or a small parser upgrade

Rules for this layer:

- no login requirement,
- no private-app packet capture,
- no high-maintenance anti-bot workarounds.

## 5. Architecture Changes

### 5.1 Source Model Extension

The current source model only distinguishes `rss / json / html`. Domestic expansion should extend source metadata without breaking current sources.

Recommended new source metadata:

- `source_tier`: `official / aggregated / media`
- `region`: `domestic / global`
- `access_mode`: `public / authenticated`
- optional adapter config for authenticated request building

The design should keep `source_type` focused on parsing shape, while the new fields describe trust, geography, and auth behavior.

### 5.2 Authenticated Fetch Path

Current radar fetching assumes `GET source.url`. Tushare requires token-based access through an HTTP POST or SDK-style call. To support this safely:

- keep existing public-source fetch behavior unchanged,
- add a dedicated authenticated fetch path for Tushare,
- normalize Tushare responses into the same `NewsCandidate` contract used by public sources,
- record Tushare failures as per-source failures without affecting the rest of the run.

The first authenticated integration should be Tushare only. This keeps the abstraction small and avoids over-engineering a generic credential system before it is needed.

Recommended authenticated fetch contract:

- input: source metadata, Tushare interface name, token, channel list, and a bounded time window or row limit
- output: a normalized list of candidate rows ready for `NewsCandidate` conversion plus structured fetch metadata such as source status, error type, and fetched row count
- rate limiting: treat remote rate limits or permission denials as source-scoped failures for the current run and do not retry aggressively inside the same polling cycle
- caching: no persistent caching is required for V1 beyond the existing item de-duplication and cluster logic
- failure surfacing: token missing, permission denied, remote validation failure, or empty payload should all be surfaced as explicit source-run outcomes so the UI can distinguish `not configured` from `temporarily failed`

### 5.3 Parser Strategy

No new parser families are required for the first step. We should continue to support:

- `rss`
- `json`
- `html`

Tushare output can map into the existing `json` normalization layer after an authenticated fetch step. Domestic HTML parsing may need modest robustness improvements because the current HTML adapter is intentionally lightweight.

## 6. Settings And Secrets

Tushare secrets must not live in the source catalog.

Recommended new environment variables:

- `TUSHARE_TOKEN`
- `TUSHARE_NEWS_ENABLED=true/false`
- `TUSHARE_NEWS_CHANNELS=cls,yicai,wallstreetcn,eastmoney,10jqka,sina`

The versioned source catalog should only hold non-secret source metadata such as:

- source identity,
- interface name,
- default channels,
- polling hints,
- parsing fields.

If `TUSHARE_TOKEN` is absent, Tushare should be treated as unavailable rather than as a fatal application misconfiguration.

## 7. Severity And Push Design

### 7.1 Promotion Rules

Domestic expansion should harden the promotion rules to preserve signal quality:

- official domestic source + strong policy/regulatory/exchange keywords can directly become `red`
- Tushare `news` can become `important` on its own
- Tushare `news` only becomes `red` if confirmed by an official source or by strong multi-source consistency
- `major_news` and `cctv_news` raise confidence but do not independently create `red`
- public media sources default to `normal / important` unless corroborated

### 7.2 Why This Rule Exists

The domestic media layer will increase item volume sharply. Without stricter red-promotion logic, Feishu would be flooded by duplicated market headlines. The system should therefore use:

- wider ingestion,
- tighter red promotion,
- clustering before push,
- existing cooldown rules after push.

## 8. UI And Entry Design

### 8.1 Entry Point

Keep the current product entry structure:

- dashboard summary card on `/`
- full radar page at `/news`

Do not split into a separate domestic page. `新闻雷达` remains the single user-facing entry.

### 8.2 Dashboard Additions

The dashboard radar card should add:

- domestic-source coverage count,
- authenticated-source state for Tushare such as `connected / not configured / permission denied`,
- recent push recall preview for the latest few push events.

### 8.3 Radar Page Additions

The `/news` page should keep the existing live-stream and cluster structure, then add filters for:

- source tier: `official / aggregated / media`
- region: `domestic / global`
- access mode: `public / authenticated`

This makes Tushare visible as a distinct authenticated aggregation source rather than an ordinary RSS feed.

## 9. Failure Handling And Degradation

Domestic expansion introduces new authenticated failure states.

Expected non-fatal failures:

- token missing,
- permission denied for a Tushare interface,
- remote empty response,
- one domestic HTML page structure changing.

Required behavior:

- mark the affected source as failed for that run,
- store the failure reason in run/source status,
- keep all other sources running,
- do not send Feishu system-noise pushes for ingestion failures,
- allow the source to recover automatically on a later run.

This ensures Tushare behaves like an optional coverage booster instead of a single point of failure.

## 10. Testing And Acceptance

### 10.1 Test Layers

The expansion should add at least four test groups:

- configuration tests for new environment variables and no-token startup behavior
- adapter/fetch tests for Tushare `news`, `major_news`, and `cctv_news` normalization
- scoring/push tests to prove Tushare-only headlines do not incorrectly escalate to `red`
- route/query tests for the new filters, dashboard status, and recent push recall display

### 10.2 Acceptance Criteria

This work is considered complete when all of the following are true:

1. With a valid Tushare token and interface access, domestic quick-news coverage is materially higher and items cluster correctly.
2. Without a Tushare token or with insufficient privileges, the radar still runs successfully using public sources only.
3. Feishu push volume remains controlled, with `red` reserved for official or strongly corroborated events rather than any single media headline.

## 11. Implementation Shape

The implementation should stay incremental:

1. extend settings and source metadata,
2. add the authenticated Tushare fetch path and normalization,
3. register the first domestic sources,
4. tighten severity promotion rules,
5. update dashboard and `/news` filters/status,
6. add regression tests.

This sequence lets us validate the authenticated path before expanding the domestic source list too aggressively.
