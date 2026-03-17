# T-006 Accuracy And Duplicate Protection Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make same-day reruns overwrite prior recommendation outputs, compute real trading-window performance snapshots, and persist structured review fields.

**Architecture:** Keep the current FastAPI plus SQLite structure, but introduce a focused persistence-and-calculation pass around the daily job and review backfill flow. Use small idempotent helpers instead of large refactors so the existing recommendation pipeline stays intact while data quality improves.

**Tech Stack:** Python 3.11, FastAPI, SQLite, SQLAlchemy models, pytest

---

## File Map

- Modify: `app/db/models.py`
  - extend `RecommendationReview` with structured fields
- Modify: `app/db/init_db.py`
  - add an idempotent SQLite schema-upgrade helper for legacy review columns
- Modify: `engine/review_writer.py`
  - accept structured review payload fields
- Modify: `engine/performance.py`
  - compute real 1d/3d/5d/10d/20d window snapshots from market prices
- Modify: `scripts/backfill_reviews.py`
  - use the real-window performance logic and structured review writes
- Modify: `scripts/run_daily_job.py`
  - delete same-day recommendation output rows before persisting rerun results
- Modify: `tests/test_backfill_reviews.py`
  - add failing test for real window computation and structured review persistence
- Modify: `tests/test_daily_job.py`
  - add failing test for same-day rerun deduplication

## Chunk 1: Tests First

### Task 1: Daily Job Same-Day Rerun Dedup

**Files:**
- Modify: `tests/test_daily_job.py`
- Test: `tests/test_daily_job.py`

- [ ] **Step 1: Write the failing test**

Add a test that runs `run_daily_job()` twice for the same `trade_date` and then asserts:

- `daily_strategy_signals` row count matches a single run
- `daily_merged_recommendations` row count matches a single run
- `push_batches` row count matches a single run
- `push_items` row count matches a single run

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest -q tests/test_daily_job.py -k rerun`
Expected: FAIL because current persistence appends same-day rows.

### Task 2: Real Window Snapshots And Structured Review

**Files:**
- Modify: `tests/test_backfill_reviews.py`
- Test: `tests/test_backfill_reviews.py`

- [ ] **Step 1: Write the failing test**

Add assertions that:

- only available window tags are written for the sample price path
- each tag carries the expected `snapshot_date`, `holding_days`, and `return_pct`
- the created review row stores structured fields such as `open_trade_date`, `close_trade_date`, `holding_days`, `return_pct`, `strategy_bundle`, `close_reason`, `max_drawdown_pct`, and `max_runup_pct`

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest -q tests/test_backfill_reviews.py`
Expected: FAIL because snapshots are placeholder copies and review rows only store summary fields.

## Chunk 2: Minimal Production Changes

### Task 3: Add Review Schema Support

**Files:**
- Modify: `app/db/models.py`
- Modify: `app/db/init_db.py`
- Modify: `engine/review_writer.py`
- Test: `tests/test_backfill_reviews.py`

- [ ] **Step 1: Extend the model**

Add the structured review columns to `RecommendationReview`.

- [ ] **Step 2: Add the legacy SQLite upgrade helper**

Create a helper in `app/db/init_db.py` that checks `PRAGMA table_info(recommendation_reviews)` and adds each missing column with `ALTER TABLE`.

- [ ] **Step 3: Wire the helper into normal initialization**

Run the upgrade after `Base.metadata.create_all(engine)` so new and existing app DB files both work.

- [ ] **Step 4: Update review writing**

Change `write_review(...)` to accept and write the structured review fields while keeping `summary_text`.

### Task 4: Implement Real Performance Windows

**Files:**
- Modify: `engine/performance.py`
- Modify: `scripts/backfill_reviews.py`
- Modify: `scripts/run_daily_job.py`
- Test: `tests/test_backfill_reviews.py`

- [ ] **Step 1: Add market-price window helpers**

Implement a helper that loads ordered closes from `stock_daily`, resolves each requested future window, and returns per-window metrics.

- [ ] **Step 2: Update snapshot writing**

Replace placeholder repeated-window inserts with per-window metrics only for available windows.

- [ ] **Step 3: Update backfill path**

Use the same helper for closed positions during review backfill so historical rebuilds match the live path.

- [ ] **Step 4: Update live closeout review payload**

When a position closes in `run_daily_job.py`, build the structured review data from the latest metrics and write it with the updated review writer.

### Task 5: Add Same-Day Rerun Overwrite Behavior

**Files:**
- Modify: `scripts/run_daily_job.py`
- Test: `tests/test_daily_job.py`

- [ ] **Step 1: Add purge helper**

Delete same-day rows from `push_items`, `push_batches`, `daily_strategy_signals`, and `daily_merged_recommendations` before persisting rerun results.

- [ ] **Step 2: Keep deletion order safe**

Delete `push_items` before `push_batches`, then recommendation rows, all filtered by the target `trade_date`.

- [ ] **Step 3: Re-run focused tests**

Run:
- `python -m pytest -q tests/test_daily_job.py -k rerun`
- `python -m pytest -q tests/test_backfill_reviews.py`
Expected: PASS

## Chunk 3: Verification And Context Sync

### Task 6: Full Verification

**Files:**
- Modify: `docs/implementation/progress.md` if milestone text changes
- Modify: `.codex/context/*` via context-governor scripts after code is verified

- [ ] **Step 1: Run full verification**

Run: `python -m pytest -q`
Expected: PASS with the new total test count.

- [ ] **Step 2: Sync progress**

Run the `context-governor` sync helper to mark `T-006` appropriately if tests and evidence are complete.

- [ ] **Step 3: Refresh closeout context**

Run the `context-governor` closeout helper so the next session can resume from the smallest active slice.

- [ ] **Step 4: Commit**

```bash
git add app/db/models.py app/db/init_db.py engine/review_writer.py engine/performance.py scripts/backfill_reviews.py scripts/run_daily_job.py tests/test_backfill_reviews.py tests/test_daily_job.py docs/implementation/progress.md .codex/context
git commit -m "feat: improve recommendation precision and dedup protection"
```
