# Event Review Feishu Cards Design

## 1. Goal

Add a `dual-window summary` capability on top of the existing `新闻雷达` so the system can send high-signal Feishu card summaries around the trading day:

- a `盘前命中摘要` for same-day pre-open newly hit `important / red` events,
- a `盘后事件复盘` for the full set of same-day `important / red` events,
- both summaries organized `by event first`, with `core stocks` extracted under each event,
- both summaries optimized for `conclusion reading` instead of task management.

This design is intentionally Feishu-first. The website remains the archival and drill-down surface, but the primary user consumption path is the push card itself.

## 2. Product Rules

### 2.1 Delivery Rule

Two summaries are added:

- `pre_open`: morning summary before market open,
- `post_close`: evening summary after market close.

Both summaries are independent from the existing real-time push chain. Real-time pushes still fire when clusters cross `important / red` thresholds; the new summaries are scheduled recap layers.

### 2.2 Event-First Rule

The summary must be organized around `events`, not raw articles and not stock-first ranking.

Each event block should answer:

- what happened,
- why it matters,
- whether the event was strongly confirmed,
- which stocks are the most important to remember.

### 2.3 Selective Push Rule

Summaries are only sent when the relevant window actually contains `important` or `red` event hits.

Required behavior:

- if no qualifying events exist, do not send a Feishu summary,
- record the run as `skipped` rather than `failed`,
- avoid duplicate sends within the same day and summary type.

### 2.4 Reading Outcome Rule

The card should produce a `结论摘要`, not a checklist.

The message should help the reader answer:

- what were the few most important events,
- what is the clearest takeaway for each event,
- which stocks were the core carriers of that event.

## 3. Scope

### In Scope

- Add scheduled `pre_open` and `post_close` Feishu summary jobs.
- Query same-day `important / red` radar events for the two time windows.
- Generate event-first summary content with core-stock extraction.
- Format Feishu card messages for both summary types.
- Persist summary-send records for deduplication, failure tracking, and later re-send support.
- Add light archival visibility in the site for later lookup if needed.

### Out of Scope

- Full stock-first daily reports.
- AI-generated long-form research commentary.
- Intraday recurring digest pushes.
- Human workflow assignment or to-do management.
- A brand-new standalone page dedicated only to summaries.

## 4. User Experience

### 4.1 Pre-Open Summary

The `盘前命中摘要` should answer: `today before the open, what newly emerged and still deserves attention?`

Card structure:

1. header summary
   - summary title
   - trading date
   - event count
   - red count
   - important count
2. event blocks
   - event title
   - severity tag
   - one-line morning judgement
   - core stocks
   - confirmation strength
   - first hit time
3. footer actions
   - open `新闻雷达`
   - open historical event archive

This card should be concise and reminder-oriented.

### 4.2 Post-Close Review

The `盘后事件复盘` should answer: `after the close, what are the most important event conclusions from today?`

Card structure:

1. header summary
   - review title
   - trading date
   - event count
   - red count
   - core stock count
2. event review blocks
   - event title
   - final severity
   - conclusion summary
   - core stocks
   - secondary stocks
   - confirmation strength
   - same-day push recall
3. stock side summary
   - repeated key stocks across multiple events
   - one-line reason why they are the day’s most memorable names
4. footer actions
   - open `新闻雷达`
   - open event archive

This card should be conclusion-oriented and slightly richer than the morning card.

## 5. Time Window Rules

### 5.1 Pre-Open Window

`pre_open` should only include `same-day pre-open newly hit events`.

Recommended window:

- start: local day `00:00`
- end: the moment the pre-open summary job runs

Qualification rule:

- include events that first entered `important / red` in that window,
- include events that upgraded into `important / red` in that window,
- exclude events that were already `important / red` before the day started and had no same-day pre-open change.

### 5.2 Post-Close Window

`post_close` should include `all same-day hit events`.

Recommended window:

- start: local day `00:00`
- end: the moment the post-close summary job runs

Qualification rule:

- include all events that hit `important / red` during that day,
- if an event upgraded from `important` to `red`, show only one final event block,
- preserve the upgrade history in the event’s push recall text.

### 5.3 Timezone Rule

All summary windows should use the user’s market-local timezone, currently `Asia/Shanghai`.

## 6. Summary Generation

### 6.1 Query Layer

Add a dedicated `post summary query` layer that reads from the existing news radar tables instead of rebuilding logic from raw items.

The query should collect for each qualifying event:

- cluster identity and title,
- current severity,
- highlight reason and upgrade path,
- first seen time,
- last seen time,
- same-day push records,
- source counts and source-tier evidence,
- linked stocks and mention density,
- whether the event intersects existing recommendation or signal outputs.

### 6.2 Conclusion Builder

The first version should use `structured rule-based summary generation`, not free-form AI summarization.

Each event conclusion is built from:

1. event facts
   - title
   - severity
   - timing
   - highlight reason
2. confirmation strength
   - official confirmation present or not
   - source count
   - corroboration mix
3. stock concentration
   - which stocks appear most centrally in the event’s linked coverage
   - whether they also intersect strategy outputs
4. push recall
   - whether the event was already pushed in real time
   - whether it upgraded within the day

This should produce stable one-line or two-line human-readable conclusions such as:

- `该事件已由官方来源确认，且当天完成升级推送，核心影响集中在 X、Y 两只股票。`
- `该事件当前仍以聚合与媒体信号为主，已进入重点观察，但尚未达到官方确认级别。`

### 6.3 Core Stock Selection

Core stocks must not be ranked by mention count alone.

Recommended priority:

1. stock mention density inside the event,
2. intersection with existing strategy or recommendation outputs,
3. presence during upgrade-to-red paths or high-authority confirmations,
4. recency and repeat appearance inside the same event cluster.

Output targets:

- `1 to 3` core stocks per event,
- remaining related stocks shown as secondary support only when useful.

## 7. Feishu Card Design

### 7.1 Card Shape

The first version should send `one card per summary run`, not one card per event.

Reason:

- easier to read in chat,
- lower notification noise,
- clearer daily archive,
- simpler deduplication and re-send behavior.

### 7.2 Severity Presentation

The card should visually distinguish:

- `red` as explicit risk / urgent review,
- `important` as emphasized but secondary to red.

The visual emphasis should remain readable and compact rather than decorative.

### 7.3 Footer Actions

Both cards should include direct actions back into the system:

- open the `/news` radar page,
- open an event archive or filtered review surface if available,
- optionally open the most relevant same-day filtered query later.

## 8. Persistence And Idempotency

### 8.1 Summary Send Log

Add a new persistence table for summary sends.

Recommended fields:

- `summary_type` (`pre_open` / `post_close`)
- `summary_date`
- `status` (`sent` / `failed` / `skipped`)
- `event_count`
- `red_count`
- `important_count`
- `sent_at`
- `payload_snapshot`
- `error_message`

### 8.2 Idempotency Rule

For each `(summary_type, summary_date)` pair:

- if already `sent`, later runs should skip,
- if `failed`, later manual or scheduled retry may reattempt,
- if `skipped`, later rerun may send only if newly qualifying events now exist and product policy allows it.

The default first-version policy should be conservative:

- one successful send per summary type per day,
- no duplicate sends caused by scheduler retries.

## 9. Scheduling

### 9.1 Pre-Open Job

The morning summary should run once before the market opens.

Recommended initial slot:

- approximately `08:30 Asia/Shanghai`

### 9.2 Post-Close Job

The evening review should run once after the market closes and after enough time has passed for same-day clustering and push stabilization.

Recommended initial slot:

- approximately `15:30 Asia/Shanghai`

### 9.3 Scheduler Behavior

Both jobs should:

1. load same-day qualifying events,
2. build structured summary data,
3. short-circuit to `skipped` when there are no qualifying events,
4. format a Feishu card,
5. send to Feishu,
6. persist the final status.

## 10. Website Support

The website is not the primary reading surface, but it should support lookup and traceability.

Recommended lightweight support:

- keep the current dashboard and radar entry unchanged as the main site entry,
- allow later surfacing of recent morning/evening summary history,
- avoid introducing a large new page in V1 unless it is required for debugging.

The site role for this feature is `archive and drill-down`, not primary consumption.

## 11. Failure Handling

Expected non-fatal failures:

- no qualifying events,
- Feishu send failure,
- malformed card payload response,
- partial data gaps in linked stock extraction,
- duplicate scheduler trigger on the same day.

Required behavior:

- `no events` becomes `skipped`,
- `Feishu send failure` becomes `failed` with captured error text,
- malformed or partially missing stock linkage should degrade gracefully and still send an event-focused summary when possible,
- duplicate triggers should not create duplicate successful sends.

## 12. Testing And Acceptance

### 12.1 Test Groups

At minimum, add:

- query tests for pre-open and post-close window selection,
- summary-builder tests for event conclusion generation,
- core-stock ranking tests,
- Feishu formatter tests for morning and evening card structure,
- job tests for `sent / skipped / failed / duplicate-send` paths.

### 12.2 Acceptance Criteria

This work is complete when:

1. `pre_open` sends only when same-day pre-open new `important / red` events exist.
2. `post_close` sends only when same-day `important / red` events exist.
3. Both cards are event-first and contain core-stock extraction.
4. Both jobs are idempotent per summary type and day.
5. Failures are recorded without breaking the rest of the news radar pipeline.

## 13. Implementation Shape

Recommended incremental sequence:

1. add summary-send persistence,
2. add event summary query layer,
3. add structured summary builder and core-stock selector,
4. add Feishu card formatter,
5. add scheduled `pre_open` and `post_close` jobs,
6. add archival visibility if needed,
7. add regression coverage across the two time windows.

This sequencing keeps the new summary capability modular and lets us validate the business rules before expanding UI scope.
