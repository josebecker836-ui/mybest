# T-006 Accuracy And Duplicate Protection Design

## Goal

Improve the reliability of recommendation history so repeated daily runs do not create same-day duplicates, performance snapshots represent real 1d/3d/5d/10d/20d trading windows, and closed-position reviews carry structured fields for downstream analysis and UI rendering.

## Scope

This design covers three linked improvements inside the existing standalone A-share daily recommendation app:

1. Same-day reruns overwrite the previous recommendation batch for that trade date instead of appending duplicates.
2. Performance snapshots are computed from the recommendation open date to real future trading-day windows, only for windows that are actually available.
3. Review records preserve structured attribution fields while keeping the human-readable summary text.

This design does not change the top-10 strategy catalog, signal scoring rules, push formatting rules, or dashboard layout.

## Decisions

### Same-Day Rerun Policy

- Policy: keep only the latest recommendation result for a trade date.
- On a rerun for the same `trade_date`, the app clears that date's prior rows from:
  - `daily_strategy_signals`
  - `daily_merged_recommendations`
  - `push_batches`
  - `push_items`
- Existing `recommendation_positions`, performance snapshots, and reviews remain lifecycle-driven data and are not blanket-deleted.

This matches the operator workflow where the 08:00 run may be re-executed manually after a data fix and the user wants one canonical recommendation set for that day.

### Real Performance Windows

- Window basis: use the recommendation or open date as day 0.
- Window targets: `1d`, `3d`, `5d`, `10d`, `20d`.
- Window data source: `stock_daily` in the local market SQLite database.
- Calculation rule:
  - locate the position open date in the stock's trading-day series
  - resolve the close price for the Nth future trading day
  - compute `return_pct`, `max_runup_pct`, `max_drawdown_pct`, `holding_days`, and `snapshot_date` up to that window
- Availability rule:
  - only write a window snapshot when enough future trading days exist
  - do not fabricate incomplete future windows with copied values

This keeps the historical tracking aligned with how the user evaluates actual recommendation outcomes.

### Structured Review Records

`recommendation_reviews` keeps `summary_text` and gains these structured fields:

- `open_trade_date`
- `close_trade_date`
- `holding_days`
- `return_pct`
- `open_action`
- `close_action`
- `strategy_bundle`
- `close_reason`
- `max_drawdown_pct`
- `max_runup_pct`

These fields are enough for ranking, filtering, and later UI enrichment without forcing a full manual-review workflow right now.

### Existing Database Upgrade

Because SQLite `create_all` does not alter existing tables, the app adds a lightweight schema-upgrade helper for `recommendation_reviews` so already-bootstrapped local databases gain the new columns automatically.

The upgrade stays intentionally small:

- inspect table columns with `PRAGMA table_info`
- `ALTER TABLE ... ADD COLUMN` only for missing review fields
- run the upgrade from normal database initialization paths

## File Impact

### Core Runtime

- `scripts/run_daily_job.py`
  - clear same-day recommendation and push rows before persisting new results
  - continue using existing lifecycle updates
- `engine/performance.py`
  - replace placeholder window writes with real trading-window computation helpers
- `engine/review_writer.py`
  - support structured review inserts
- `scripts/backfill_reviews.py`
  - backfill real windows and structured review data

### Persistence

- `app/db/models.py`
  - extend `RecommendationReview` fields
- `app/db/init_db.py`
  - add a small schema-upgrade path for legacy SQLite files

### Tests

- `tests/test_daily_job.py`
  - same-day rerun should not duplicate signals, merged rows, or push rows
- `tests/test_backfill_reviews.py`
  - real windows should only write available window tags with correct metrics
  - structured review fields should be persisted
- optionally add or update focused DB-init coverage if schema upgrade needs direct regression protection

## Risks And Mitigations

### Risk: wiping the wrong day on rerun

Mitigation:

- delete rows by exact `trade_date`
- only delete recommendation-output tables, not position lifecycle tables
- cover with a rerun regression test

### Risk: market data gaps or short history

Mitigation:

- skip unavailable windows instead of copying the latest known value
- compute drawdown and runup only from available rows inside the window slice

### Risk: old local app databases missing new review columns

Mitigation:

- add an idempotent schema-upgrade helper invoked during app DB initialization

## Testing Strategy

1. Add failing rerun test for duplicate protection in `tests/test_daily_job.py`.
2. Add failing backfill test for real window tags and structured review fields in `tests/test_backfill_reviews.py`.
3. Implement minimal production changes until both tests pass.
4. Run the full `python -m pytest -q` suite.

## Expected Outcome

After T-006:

- a same-day rerun leaves one canonical recommendation set for that date
- performance history reflects actual trading windows instead of repeated placeholders
- review pages and later analytics can use structured closeout data directly
