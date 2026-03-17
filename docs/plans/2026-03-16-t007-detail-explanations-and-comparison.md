# T-007 Detail Explanations And Strategy Comparison Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the stock detail, history, and review pages explain recommendation context clearly, including full top-10 strategy comparison, chart summaries in human language, and outcome metrics for later analysis.

**Architecture:** Keep the current `FastAPI + Jinja + SQLite` application shape, but add a small presentation helper module that converts database rows plus strategy catalog metadata into named page view dictionaries. Keep route handlers thin, keep templates server-rendered, and treat chart explanation as conservative server-side summary text rather than a new frontend analysis engine.

**Tech Stack:** Python 3.11, FastAPI, Jinja2, SQLite, ECharts, pytest

---

## File Map

- Create: `app/web/presenters.py`
  - load strategy catalog metadata
  - shape stock detail, history, and review page dictionaries
  - generate conservative chart explanation text
- Modify: `app/web/routes.py`
  - use `sqlite3.Row` for named access
  - delegate page shaping to presenter helpers
  - pass named context objects into templates
- Modify: `app/templates/stock_detail.html`
  - render `决策总览`, `策略对比榜`, `图表解读`, and `关联回顾`
- Modify: `app/templates/history.html`
  - render recommendation ledger rows with status, strategy summary, and return snapshots
- Modify: `app/templates/reviews.html`
  - render structured closeout metrics from `recommendation_reviews`
- Modify: `app/static/css/app.css`
  - style summary cards, strategy state badges, snapshot chips, and review metric blocks while preserving the current light visual language
- Modify: `tests/test_web_routes.py`
  - seed richer stock detail, snapshot, position, and review data
  - assert the new HTML content end to end
- Reference only: `config/strategy_catalog.json`
  - source of strategy display names, buy rules, sell rules, and priority weights

## Chunk 1: Route-Level Tests First

### Task 1: Add Failing Stock Detail Coverage

**Files:**
- Modify: `tests/test_web_routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Expand the test fixture data**

Update the existing seed helper so the temporary app DB includes:

- one latest merged recommendation for `000001.SZ`
- one older merged recommendation for the same stock
- one triggered `daily_strategy_signals` row with a real `chart_payload_path`
- enough chart payload JSON to summarize `MA20`, `MA60`, and price positioning

- [ ] **Step 2: Make strategy catalog input deterministic**

Monkeypatch the strategy-catalog loader used by the web layer so the test always sees:

- one triggered strategy such as `buy_break_20__sell_close_atr`
- one non-triggered strategy such as `buy_two_day__sell_double_ma_5_60`

This keeps the detail-page assertions stable even if the production catalog changes later.

- [ ] **Step 3: Write the failing stock detail assertions**

Add a route test that requests `/stocks/000001.SZ` and asserts the response includes:

- `策略对比榜`
- the triggered strategy Chinese name
- the non-triggered strategy Chinese name
- `今日未出信号`
- the strategy buy and sell rule text
- `图表解读`
- at least one human-readable chart summary line
- `关联回顾`

- [ ] **Step 4: Run the focused test and confirm failure**

Run: `python -m pytest -q tests/test_web_routes.py -k stock_detail`

Expected:

- FAIL because the current detail page only renders triggered rows and a raw chart block

### Task 2: Add Failing History And Review Coverage

**Files:**
- Modify: `tests/test_web_routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Seed lifecycle and outcome records**

Extend the route-test fixture data with:

- one `recommendation_positions` row for the sample stock
- `recommendation_performance_snapshots` rows for `1d`, `3d`, and `5d`
- one `recommendation_reviews` row with `holding_days`, `return_pct`, `max_drawdown_pct`, `max_runup_pct`, `strategy_bundle`, and `close_reason`

- [ ] **Step 2: Write the failing history assertions**

Add assertions that `/history` includes:

- snapshot labels such as `1d` and `3d`
- a recommendation status such as `跟踪中` or `已平仓`
- a triggered-strategy summary field

- [ ] **Step 3: Write the failing review assertions**

Add assertions that `/reviews` includes:

- `持有天数`
- formatted return percentage
- formatted maximum drawdown
- strategy bundle text
- close reason text

- [ ] **Step 4: Run the focused tests and confirm failure**

Run: `python -m pytest -q tests/test_web_routes.py -k "history or reviews"`

Expected:

- FAIL because the current history and review templates only render minimal tuple tables

## Chunk 2: Stock Detail Presentation Path

### Task 3: Add Presentation Helpers And Stock Detail View Data

**Files:**
- Create: `app/web/presenters.py`
- Modify: `app/web/routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Create the presentation helper module**

Add focused helpers in `app/web/presenters.py` for:

- loading the strategy catalog metadata
- building the stock summary dictionary
- building full strategy-comparison rows from catalog plus triggered signals
- generating conservative chart explanation lines
- shaping related-history rows for one stock

Keep the helpers narrow and return plain dictionaries and lists, not ORM models.

- [ ] **Step 2: Update stock-detail data access to use named rows**

In `app/web/routes.py`:

- switch stock-detail queries to `sqlite3.Row`
- load the latest merged row and raw signal rows for one stock
- call the presenter helper instead of passing raw tuples into the template

- [ ] **Step 3: Guarantee safe empty states**

Ensure the presenter returns explicit empty-state values when:

- no chart payload file exists
- no prior recommendation history exists
- no strategy signal is present for a catalog item

Use display-ready values such as `[]`, `-`, or `今日未出信号`, not `None` that templates must guess about.

- [ ] **Step 4: Run the focused stock-detail test**

Run: `python -m pytest -q tests/test_web_routes.py -k stock_detail`

Expected:

- still FAIL on HTML assertions until the template is updated, but route context assembly should no longer crash

### Task 4: Render The Four-Block Stock Detail Page

**Files:**
- Modify: `app/templates/stock_detail.html`
- Modify: `app/static/css/app.css`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Replace tuple-index rendering with named fields**

Update `app/templates/stock_detail.html` to render:

- `决策总览`
- `策略对比榜`
- `图表解读`
- `关联回顾`

Use the named dictionaries from the presenter instead of `merged[0]` or `row[3]` access.

- [ ] **Step 2: Split triggered and non-triggered strategies visually**

Render separate sections or clearly marked rows for:

- triggered strategies
- non-triggered strategies

Each row should show the strategy name, buy rule, sell rule, priority weight, current status, and reason content when available.

- [ ] **Step 3: Add lightweight supporting styles**

Extend `app/static/css/app.css` with:

- summary cards
- status badges
- strategy comparison blocks
- chart explanation list styling
- related-history table styling

Keep the palette and spacing aligned with the current light UI.

- [ ] **Step 4: Re-run the focused stock-detail test and make it pass**

Run: `python -m pytest -q tests/test_web_routes.py -k stock_detail`

Expected:

- PASS

- [ ] **Step 5: Commit the stock detail slice**

```bash
git add app/web/presenters.py app/web/routes.py app/templates/stock_detail.html app/static/css/app.css tests/test_web_routes.py
git commit -m "feat: enrich stock detail explanations"
```

## Chunk 3: History And Review Outcome Views

### Task 5: Aggregate History And Review Page Data

**Files:**
- Modify: `app/web/presenters.py`
- Modify: `app/web/routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Add history-row shaping helpers**

In `app/web/presenters.py`, add helpers that:

- join merged recommendations with stock names
- attach current recommendation status from `recommendation_positions`
- collapse `recommendation_performance_snapshots` into `1d / 3d / 5d / 10d / 20d` display fields
- produce a short triggered-strategy summary

- [ ] **Step 2: Add review-row shaping helpers**

Build review dictionaries that expose:

- stock code and stock name
- open and close dates
- holding days
- open and close action
- return percentage
- maximum run-up
- maximum drawdown
- strategy bundle
- close reason
- outcome label
- summary text

- [ ] **Step 3: Wire history and reviews routes to the helpers**

Update `app/web/routes.py` so `/history` and `/reviews` pass named row dictionaries instead of tuple lists.

- [ ] **Step 4: Run the focused history and review tests**

Run: `python -m pytest -q tests/test_web_routes.py -k "history or reviews"`

Expected:

- still FAIL on HTML content until the templates are updated, but route context assembly should succeed

### Task 6: Render History Ledger And Structured Review Tables

**Files:**
- Modify: `app/templates/history.html`
- Modify: `app/templates/reviews.html`
- Modify: `app/static/css/app.css`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Expand the history template**

Update `app/templates/history.html` so each row shows:

- trade date
- stock code and name
- final action
- merged score
- priority rank
- triggered strategy count
- strategy summary
- recommendation status
- `1d / 3d / 5d / 10d / 20d` snapshots

- [ ] **Step 2: Expand the review template**

Update `app/templates/reviews.html` so each row shows:

- stock identity
- open and close dates
- holding days
- open and close action
- return
- max run-up
- max drawdown
- strategy bundle
- close reason
- summary text

- [ ] **Step 3: Extend CSS for dense but readable outcome rows**

Add compact styles for:

- snapshot chips
- status pills
- metric columns
- long strategy bundle and close-reason text blocks

- [ ] **Step 4: Re-run the focused history and review tests and make them pass**

Run: `python -m pytest -q tests/test_web_routes.py -k "history or reviews"`

Expected:

- PASS

- [ ] **Step 5: Commit the history and review slice**

```bash
git add app/web/presenters.py app/web/routes.py app/templates/history.html app/templates/reviews.html app/static/css/app.css tests/test_web_routes.py
git commit -m "feat: expand history and review analysis views"
```

## Chunk 4: Verification And Progress Sync

### Task 7: Run Full Verification

**Files:**
- Modify: `.codex/context/*` via context-governor helpers after verification
- Modify: `docs/implementation/checklist.md` only if the sync helper refreshes settled outputs

- [ ] **Step 1: Run the full test suite**

Run: `python -m pytest -q`

Expected:

- PASS with the updated total test count

- [ ] **Step 2: Run a quick manual UI smoke check**

Run the app locally and confirm:

- one stock detail page shows all four blocks
- history shows snapshot columns
- reviews show structured metrics

Suggested command: `python -m uvicorn app.main:app --reload`

- [ ] **Step 3: Sync T-007 progress into context-governor state**

Run:

```bash
python scripts/sync_progress_context_governor.py --root . --task T-007 --status done --evidence T007_detail_history_review_pytest_passed
```

Expected:

- `T-007` is marked done in the settled plan state

- [ ] **Step 4: Refresh closeout context for the next session**

Run:

```bash
python scripts/closeout_context_governor.py --root .
```

Expected:

- `.codex/context/active-context.md` advances to the next task or closeout state

- [ ] **Step 5: Commit the verified implementation**

```bash
git add app/web/presenters.py app/web/routes.py app/templates/stock_detail.html app/templates/history.html app/templates/reviews.html app/static/css/app.css tests/test_web_routes.py docs/implementation/checklist.md .codex/context
git commit -m "feat: deepen recommendation explanation views"
```
