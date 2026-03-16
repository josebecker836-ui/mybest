# T-007 Detail Explanations And Strategy Comparison Design

## Goal

Improve the recommendation-reading experience so one stock can be reviewed quickly by a human without guessing:

- which top strategies triggered,
- which top strategies did not trigger,
- what the buy and sell logic of each strategy is,
- what the chart is saying in plain language,
- and how the same stock performed in prior recommendations or after closeout.

## Scope

This design covers the existing Web surfaces of the standalone A-share recommendation app:

1. Enrich the stock detail page with a full top-10 strategy comparison instead of only listing triggered rows.
2. Turn chart payload rendering into a more explanatory analysis block for manual review.
3. Expand history and review pages so recommendation outcomes and post-close context are visible without opening raw database records.

This design does not change:

- daily run scheduling,
- Feishu push rules,
- strategy scoring logic,
- merge priorities,
- or the fixed top-10 strategy pool.

## Current Gaps

The current UI works but leaves too much interpretation to the operator:

- `stock_detail.html` only shows the final action, triggered strategies, and a basic K-line chart.
- `history.html` only shows a minimal recommendation table without later performance context.
- `reviews.html` only shows a short review summary without the structured trading outcome fields already stored in the database.
- `charts.js` draws K-line plus moving averages but does not explain what the chart means.

The result is that a stock can be recommended, but the operator still has to infer which strategies were not triggered, why a signal looks strong or weak, and how similar recommendations ended later.

## Decisions

### Explanation-First UI Enhancement

- Approach: keep the current `FastAPI + Jinja + ECharts` architecture and enrich server-rendered view models.
- Recommendation: do not build a separate SPA or heavy analysis workbench for T-007.

Reasoning:

- the user is a single operator doing manual review,
- the current app already has the needed data sources,
- and the main problem is explainability, not missing interaction mechanics.

This keeps implementation small while materially improving readability.

### Stock Detail Page Becomes Four Review Blocks

The stock detail page should be organized into four blocks:

1. `决策总览`
2. `策略对比榜`
3. `图表解读`
4. `关联回顾`

#### 决策总览

Show the current merged recommendation in one concise summary:

- trade date,
- stock code and name,
- final action,
- merged score,
- risk level,
- triggered strategy count,
- and merged reason text.

This remains the fastest “what should I do with this stock” read.

#### 策略对比榜

Show all top-10 configured strategies for the stock on the selected day, not only the triggered ones.

Each strategy row should include:

- strategy name,
- strategy ID,
- buy rule text,
- sell rule text,
- priority weight,
- triggered status,
- raw action if triggered,
- reason score if triggered,
- reason text if triggered.

Rows should be visually split into:

- triggered strategies,
- non-triggered strategies.

The first version does not need to explain the exact blocking condition for non-triggered strategies if the current signal pipeline does not persist that information. In that case, the row should explicitly say `今日未出信号` instead of pretending to know more.

This gives the operator a true comparison board for the full production strategy set.

#### 图表解读

Keep the ECharts K-line view, but add a human-readable explanation panel above or beside it.

The explanation panel should summarize what can be safely inferred from the available payload:

- whether price is above or below `MA20`,
- whether price is above or below `MA60`,
- whether `MA20` is above or below `MA60`,
- whether price is near a recent breakout area,
- whether recent volatility looks elevated,
- and whether the chart supports or weakens the recommendation tone.

The chart remains visual evidence; the explanation panel turns it into a fast operator summary.

#### 关联回顾

Show nearby historical context for the same stock:

- recent recommendation dates,
- final action for each recommendation,
- triggered strategy count,
- later status such as `跟踪中` or `已平仓`,
- and review outcome if a closeout already exists.

This allows the operator to answer “has this stock been recommended recently, and how did that go?” without leaving the detail page.

### History Page Becomes A Recommendation Ledger

The history page should evolve from a plain table into a human-review ledger.

Each row should include:

- trade date,
- stock code and name,
- final action,
- merged score,
- priority rank,
- triggered strategy count,
- triggered strategy summary,
- recommendation status,
- `1d / 3d / 5d / 10d / 20d` return snapshots when available.

Each row should also link to:

- stock detail,
- and review detail or review list context when available.

The purpose is not only to prove that a recommendation existed, but to show how it developed after the push.

### Review Page Uses Structured Closeout Data

The review page should stop relying on a single free-text summary and instead expose the structured fields already stored in `recommendation_reviews`.

Each review row should include:

- position ID,
- stock code and name,
- open trade date,
- close trade date,
- holding days,
- open action,
- close action,
- return percentage,
- max run-up percentage,
- max drawdown percentage,
- strategy bundle,
- close reason,
- outcome label,
- summary text.

This page becomes a genuine post-close analysis surface rather than a minimal audit log.

### Server-Side View Models Over Thin Templates

The route layer should shape richer view models instead of passing raw SQLite tuples directly into templates.

Recommended view-model groups:

- `summary`
- `strategy_comparison`
- `chart_analysis`
- `related_history`
- `history_rows`
- `review_rows`

This improves:

- template readability,
- testability,
- and future API reuse.

Templates should render named fields rather than tuple indexes wherever practical.

### Strategy Metadata Comes From The Existing Catalog

The comparison board should use `config/strategy_catalog.json` as the source of truth for:

- strategy display name,
- buy rule text,
- sell rule text,
- and priority weight.

Triggered signal rows from `daily_strategy_signals` should be joined onto this catalog data by `strategy_id`.

This keeps the page aligned with the actual retained top-10 strategy pool and avoids duplicating strategy descriptions in templates.

### Chart Explanation Uses Safe Summary Logic

The first version of chart explanation should prefer conservative summaries over clever inference.

Input sources may include:

- chart payload content,
- `reason_text`,
- and `features_json` where available.

If a conclusion cannot be supported by current data, it should not be stated. For example:

- acceptable: `股价站上 MA20，但仍接近 MA60，趋势确认度一般`
- not acceptable: a detailed ATR or breakout explanation if the payload does not actually provide the needed reference values

This keeps the explanation trustworthy for manual trading review.

### Empty States Must Stay Informative

The new pages should degrade gracefully:

- no chart payload: show that chart data is unavailable and keep strategy comparison visible,
- no history for the stock: show that no prior recommendation context exists,
- no review record yet: show `跟踪中`,
- no snapshot for a return window: leave the field empty or show `-`, not fabricated values.

The operator should always know whether data is missing versus simply negative.

## Data Flow

### Stock Detail

1. Load the latest merged recommendation for the stock.
2. Load the latest raw strategy signals for the same stock and date.
3. Load the strategy catalog.
4. Build the top-10 comparison list by catalog order or configured priority.
5. Load chart payload from its stored file path if present.
6. Generate chart explanation text from payload and signal fields.
7. Load recent historical merged rows for the same stock.
8. Join open-position and review status where available.

### History Page

1. Load merged recommendation rows ordered by trade date and priority.
2. Join stock names from strategy signal rows where needed.
3. Join recommendation position status.
4. Join window snapshots from `recommendation_performance_snapshots`.
5. Collapse snapshots into a small `1d / 3d / 5d / 10d / 20d` outcome block per row.

### Review Page

1. Load review rows ordered by newest first.
2. Join position metadata for stock code and stock name.
3. Render structured outcome fields alongside the existing summary text.

## File Impact

### Runtime And Data Shaping

- `app/web/routes.py`
  - replace tuple-heavy page data with named dictionaries or lightweight view models
  - build strategy comparison rows from catalog plus triggered signals
  - aggregate related history and review context for stock detail
  - aggregate performance snapshots for history rows

### Templates

- `app/templates/stock_detail.html`
  - add the four-block layout and render the comparison board, chart explanation, and related history
- `app/templates/history.html`
  - expand row content to include trigger summary, status, and return windows
- `app/templates/reviews.html`
  - show structured closeout columns

### Frontend Assets

- `app/static/js/charts.js`
  - continue chart rendering
  - optionally support lightweight markers or overlays if the payload already contains enough data
- `app/static/css/app.css`
  - add visual grouping for triggered versus non-triggered strategies
  - style explanation cards, snapshot chips, and review metrics while preserving the current light visual language

### Tests

- `tests/test_web_routes.py`
  - assert stock detail includes triggered and non-triggered strategy sections
  - assert strategy names and rule text render
  - assert chart explanation text renders
  - assert history page includes return-window context and recommendation status
  - assert review page includes structured outcome metrics

## Risks And Mitigations

### Risk: non-triggered strategies look falsely precise

Mitigation:

- show full strategy metadata for all top-10 strategies,
- but use a generic `今日未出信号` state when the precise miss reason is unavailable.

### Risk: chart explanation becomes misleading

Mitigation:

- keep explanation logic conservative,
- only summarize facts supported by current payload fields,
- and prefer partial explanation over fabricated detail.

### Risk: templates become hard to maintain if they keep tuple indexing

Mitigation:

- move more shaping into the route layer,
- render named fields in templates,
- and keep each page focused on display, not transformation logic.

### Risk: history page becomes visually dense

Mitigation:

- keep expanded metrics compact,
- use short labels for return windows,
- and prioritize scan speed over showing every possible field.

## Testing Strategy

1. Add failing route tests for the new detail, history, and review content.
2. Seed representative strategy catalog, merged recommendation, signal, snapshot, position, and review data in test fixtures.
3. Implement server-side shaping and template updates until the new tests pass.
4. Run the full `python -m pytest -q` suite.

## Expected Outcome

After T-007:

- one stock detail page is enough to understand the final recommendation and its strategy context,
- the operator can compare triggered and non-triggered top strategies directly,
- chart sections explain the setup in human language rather than showing only a raw plot,
- history rows reveal what happened after the recommendation,
- and review pages expose the outcome metrics needed for post-close learning.
