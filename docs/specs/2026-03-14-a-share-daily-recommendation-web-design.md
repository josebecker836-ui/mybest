# A-Share Daily Recommendation Web Tool Design

## 1. Project Goal

Build a standalone single-user Web application that:

- reuses the current A-share database update script and database snapshot,
- keeps the overall top 20 validated strategies as the production strategy pool,
- splits monthly fixed-day buy strategies into a separate monthly portfolio, while daily recommendations only use the non-monthly subset inside the same top 20,
- runs every day at `08:00`,
- merges multi-strategy signals into one final action per stock,
- pushes detailed Feishu recommendations in batches of 5 stocks per message,
- provides a Web dashboard for daily recommendations, signal reasoning, chart analysis, historical tracking, and closed-trade review.

The system is for personal use but must be easy to redeploy on another computer later.

## 2. Reused Assets

The new project should copy and then reorganize these existing assets:

- Market data update script: [update_data_60days.py](/D:/APP/D/update_data_60days.py)
- Current market database: [local_stock_data.db](/D:/APP/D/local_stock_data.db)
- Existing Feishu push logic: [feishu_pusher.py](/D:/APP/D/feishu_pusher.py)
- Current multi-strategy screening reference: [main.py](/D:/APP/D/main.py)
- Existing simplified production notes: [README.md](/D:/APP/D/README.md)

The currently selected strategy evidence should also be preserved as input references:

- Long-window strategy results: [abu_70_core10_2019_20260313.md](/D:/APP/G/output/abu_70_core10_2019_20260313.md)
- Human-readable top strategies: [abu_70_core10_top20_human.md](/D:/APP/G/output/abu_70_core10_top20_human.md)
- One-year rerun report: [abu_top20_one_year_20250314_20260313.md](/D:/APP/G/output/abu_top20_one_year_20250314_20260313.md)

## 3. Product Scope

### In Scope

- A standalone Web dashboard.
- Daily scheduled strategy execution at `08:00`.
- Top 20 strategy pool fixed in configuration for V1.
- Monthly fixed-day buy strategies are separated into a monthly portfolio and excluded from daily recommendation ranking.
- Final action per stock:
  - `买入`
  - `加仓`
  - `持有`
  - `减仓`
  - `卖出`
  - `观察`
- Multi-message Feishu push with 5 stocks per message.
- Detailed recommendation reasoning.
- Chart-based analysis view.
- Historical recommendation tracking.
- Real-time recommendation performance snapshots.
- Closed recommendation summary and analysis.
- Easy migration to another computer.

### Out of Scope for V1

- Real broker account integration.
- Reading actual personal holdings.
- Multi-user accounts and permissions.
- Mobile app.
- Strategy editing in UI.
- Automatic strategy retraining.

## 4. Core Product Rules

### 4.1 Universe and Strategy Operation

- The system only needs to push stocks, not manage the user's real holdings.
- Recommendations are tracked internally as system-generated virtual positions.
- The strategy pool uses the overall top 20 retained strategies from prior research.
- The ranked top 20 is partitioned into:
  - a monthly strategy portfolio for `month_trigger` buy strategies,
  - a daily strategy pool for all other strategies inside the same top 20.
- Monthly strategies removed from daily recommendations are not replaced by lower-ranked strategies outside the top 20.
- All strategies run on the same daily market data base.

### 4.2 Final Recommendation Merge

For one stock, multiple strategy signals must be merged into one final recommendation.

Default merge priority:

1. Risk-reduction actions outrank risk-taking actions.
   - `卖出` / `减仓` should override weaker `观察` or `持有` style outputs.
2. If multiple strategies point in the same direction, that stock gets higher priority.
3. If triggered strategy count is equal, rank by merged reason score.
4. Stocks are sorted globally by:
   - triggered strategy count
   - merged score
   - action priority

### 4.3 Push Delivery Rule

- Daily push starts at `08:00`.
- Each Feishu message contains at most 5 stocks.
- If recommended stocks exceed 5, split into multiple messages.
- Messages must keep the global priority order.

### 4.4 Recommendation Lifecycle

The system does not use the user's real holdings. Instead, every pushed recommendation is tracked as an internal lifecycle object.

A recommendation can be closed by:

- later system `减仓` / `卖出` signal logic,
- or fixed observation windows such as `1d / 3d / 5d / 10d / 20d`.

This dual-track rule is accepted as the initial version and should remain extensible.

## 5. Daily Workflow

### 5.1 Pre-run Data Preparation

Time window: before `08:00`

- Run copied market data update script.
- Validate the market database freshness and required tables.
- If update fails:
  - do not send normal recommendation messages,
  - send a Feishu system alert,
  - mark dashboard status as abnormal.

### 5.2 Strategy Scan

- Run the non-monthly daily pool from the retained top 20 over the configured stock universe.
- Store raw per-strategy outputs for each stock:
  - action,
  - score,
  - explanation,
  - chart payload,
  - feature snapshot.
- Run the monthly portfolio separately for visibility and reporting, but do not merge those monthly signals into the daily recommendation ranking or push output.

### 5.3 Merge and Rank

- Merge multi-strategy outputs into one final stock recommendation.
- Produce the ranked list for both dashboard and Feishu.

### 5.4 Push

- Generate detailed Feishu messages.
- Record push batches and push items.

### 5.5 Historical Tracking Update

After recommendation generation:

- open or update internal recommendation position records,
- refresh fixed-window returns,
- refresh max run-up and drawdown,
- when close conditions are met, generate a review summary.

## 6. User-Facing Web Pages

### 6.1 Dashboard Home

Purpose: daily overview

Must show:

- latest data update time,
- run status,
- today's ranked recommendations,
- final action,
- merged score,
- triggered strategy count,
- one-line summary.

### 6.2 Stock Detail Page

Purpose: explain one recommendation clearly

Must include:

- final merged action,
- merged explanation,
- all contributing strategies,
- triggered and non-triggered strategy results,
- score breakdown,
- K-line and signal charts,
- history of prior recommendations for the same stock,
- current lifecycle tracking status.

### 6.3 Recommendation History Page

Purpose: review all past pushes

Must support:

- by date browsing,
- by stock browsing,
- by action filtering,
- recommendation outcome lookup.

### 6.4 Closed Recommendation Review Page

Purpose: post-close analysis

Must show:

- open date,
- close date,
- open action,
- close action,
- close reason,
- return,
- max run-up,
- max drawdown,
- strategy contribution summary,
- final lesson text.

### 6.5 Optional Phase-2 Page

- Strategy performance board.

This is useful but not required for V1.

## 7. Data Architecture

Use two SQLite databases in V1.

### 7.1 `market_data.db`

Copied from the current market database and updated by the copied update script.

Responsibility:

- market quotes,
- daily factors,
- notices,
- research and news data.

### 7.2 `app_state.db`

New business database.

Recommended tables:

- `strategy_registry`
- `daily_strategy_signals`
- `daily_merged_recommendations`
- `push_batches`
- `push_items`
- `recommendation_positions`
- `recommendation_performance_snapshots`
- `recommendation_reviews`

Charts should not be stored as blobs in SQLite in V1.

Instead:

- store chart metadata or payload references in DB,
- store chart outputs under a filesystem path such as `storage/charts/...`.

## 8. Recommended Technical Stack

For easiest deployment and migration:

- Backend: `FastAPI`
- Templating: `Jinja2`
- UI interaction: `HTMX + Alpine.js`
- Charting: `ECharts`
- Scheduler: `APScheduler`
- Databases: `SQLite`
- Server: `Uvicorn`

Reasoning:

- pure Python stack,
- easy local deployment,
- easy to move to another computer,
- avoids unnecessary front-end build complexity,
- enough power for single-user workflow.

## 9. Project Layout

Recommended project structure:

```text
project/
  app/
  engine/
  integrations/
  data/
    market/
    app/
  storage/
    charts/
    reports/
  scripts/
  config/
  docs/
  requirements.txt
  README.md
```

Responsibilities:

- `app/`: routes, templates, page handlers
- `engine/`: strategy orchestration, merge rules, lifecycle tracking, review generation
- `integrations/`: Feishu adapter, database update adapter
- `data/`: copied databases
- `storage/`: generated chart and report artifacts
- `scripts/`: bootstrap, run, maintenance, backfill tasks
- `config/`: strategy weights, schedule, push settings, universe settings

## 10. Feishu Push Content

Each stock item in Feishu should include:

- stock code and name,
- final action,
- priority rank,
- triggered strategy count,
- merged reason score,
- top contributing strategies,
- action explanation,
- risk note,
- dashboard detail link.

Pushes should be detailed by default, not minimalist.

## 11. Error Handling

Must separate failures into four classes:

- data update failure,
- strategy run failure,
- Feishu push failure,
- recommendation tracking/review failure.

Required behavior:

- partial failure must not crash the whole recommendation pipeline,
- failures must be visible on dashboard,
- failures must be logged,
- push failures must be retryable,
- tracking failures must support later repair/backfill.

## 12. Verification Strategy

### Unit Level

- merge rule correctness,
- action priority correctness,
- recommendation lifecycle transitions,
- fixed-window performance calculations.

### Integration Level

- data update -> strategy scan -> merge -> push,
- recommendation creation -> tracking snapshots -> close review.

### Human Acceptance

- daily `08:00` run reliability,
- readability of dashboard home,
- clarity of stock detail explanations,
- Feishu content usefulness.

## 13. V1 Deliverables

Must deliver:

- standalone deployable project,
- copied and adapted database update script,
- copied market database organization,
- top 20 production strategy pool with monthly-portfolio and daily-pool separation,
- daily scheduled run at `08:00`,
- merged final action engine,
- detailed Feishu push,
- dashboard home,
- stock detail page,
- recommendation history page,
- closed review page,
- recommendation snapshot tracking,
- error alerts,
- migration-friendly configuration.

## 14. Accepted Assumptions

- Single-user system.
- No real holding sync in V1.
- Recommendation objects are tracked internally instead.
- Push messages can be split into multiple batches.
- Close rules are extensible and begin with both signal-close and fixed-window tracking.
- Deployment simplicity is prioritized over architectural complexity.

## 15. Implementation Recommendation

Build V1 as one service, one web app, two SQLite databases, one scheduler.

Do not split into multiple services in V1.

The product value is:

- every morning the user gets ranked A-share actions,
- every stock recommendation is explainable,
- every past recommendation can be reviewed,
- every finished recommendation can be summarized.
