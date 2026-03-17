# Recommendation Quality Gating Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a rule-based recommendation-quality layer between the daily merged signals and the final push or Web output so the system can classify each candidate as `pass`, `watch`, or `blocked`, explain why, and rank the remaining actions by `execution_score`.

**Architecture:** Keep the existing Top10 strategy scan unchanged, then enrich each merged stock-level signal with a pure quality evaluation result before persistence and downstream formatting. Persist both the enriched daily recommendation fields and per-rule audit details in the app DB, then make `recommendation_snapshot`, Feishu formatting, dashboard/detail/history/review pages, and lightweight API outputs all read the enriched data instead of recomputing it ad hoc.

**Tech Stack:** FastAPI, Jinja2 templates, SQLite via SQLAlchemy models plus raw `sqlite3`, existing daily-job and presenter patterns, pytest

---

## File Map

- Create: `engine/signal_quality_evaluator.py`
  - Pure rule engine that turns one merged candidate plus derived market features into `quality_status`, `execution_score`, `quality_reasons`, `risk_flags`, and score components.
- Create: `engine/recommendation_quality_enricher.py`
  - Batch orchestrator that evaluates all merged candidates for one trade date, assigns new priority order, splits `pass/watch/blocked`, and prepares audit payloads.
- Create: `engine/quality_audit_store.py`
  - Persistence helpers for recommendation-quality audits and per-rule outcomes, plus read helpers for dashboard/detail/history/review pages.
- Create: `tests/test_signal_quality_evaluator.py`
  - Unit tests for rule evaluation, status transitions, failure fallback, and score math.
- Create: `tests/test_recommendation_quality_enricher.py`
  - Unit tests for batch enrichment, ordering, and bucket splitting.
- Create: `tests/test_quality_audit_store.py`
  - Persistence tests for audit writes, outcome writes, and read helpers.
- Modify: `app/db/models.py`
  - Add quality audit tables and extend daily merged recommendation rows with stored quality fields.
- Modify: `app/db/init_db.py`
  - Add backward-compatible upgrade hooks for the new quality columns and audit tables.
- Modify: `config/settings.py`
  - Add first-pass quality threshold settings and keep sane defaults for cross-machine deployment.
- Modify: `scripts/run_daily_job.py`
  - Insert the quality-enrichment step between `_merge_for_day` and downstream snapshot or push flows; persist audits and enriched daily rows.
- Modify: `engine/recommendation_snapshot.py`
  - Expose `quality_status`, `execution_score`, `quality_reasons`, `risk_flags`, and `pass/watch/blocked` summary counts in the canonical snapshot payload.
- Modify: `integrations/feishu/formatter.py`
  - Render overview, formal recommendation batches, watch-list batches, and blocked summaries in human-readable order.
- Modify: `engine/analytics.py`
  - Add quality-aware history and review aggregations so users can compare收益/胜率/回撤 by `quality_status` and score bands.
- Modify: `app/web/presenters.py`
  - Build decision-first quality summaries for dashboard, stock detail, history, review, and optional API payload helpers.
- Modify: `app/web/routes.py`
  - Load enriched recommendation rows and audit details for dashboard/detail/history/review pages.
- Modify: `app/api/routes.py`
  - Add a latest-recommendation snapshot API and expose quality summary data for operators and future clients.
- Modify: `app/templates/dashboard.html`
  - Show `正式推荐 / 观察池 / 被拦截摘要`, quality badges, execution score, and human-readable reasons.
- Modify: `app/templates/stock_detail.html`
  - Show quality verdict, rule hits, risk flags, and why the stock was passed/watched/blocked.
- Modify: `app/templates/history.html`
  - Show historical quality fields and quality-based performance slices.
- Modify: `app/templates/reviews.html`
  - Show opening-day quality snapshot and post-close quality-vs-outcome comparison.
- Modify: `app/static/css/app.css`
  - Add quality badge, score, and section styling without breaking the existing app look.
- Modify: `tests/test_bootstrap_project.py`
  - Verify new tables and columns exist on fresh DB bootstrap.
- Modify: `tests/test_daily_job.py`
  - Verify scan-time enrichment, persisted quality fields, and final ordering rules.
- Modify: `tests/test_recommendation_snapshot.py`
  - Verify the canonical snapshot includes quality sections and counts.
- Modify: `tests/test_feishu_formatter.py`
  - Verify Feishu overview and detail batches distinguish formal recommendations from watch items and blocked summaries.
- Modify: `tests/test_analytics.py`
  - Verify quality-based analytics rollups and review metrics.
- Modify: `tests/test_web_presenters.py`
  - Verify new presenter payloads for dashboard/detail/history/review quality explanations.
- Modify: `tests/test_web_routes.py`
  - Verify all affected pages render quality information.
- Modify: `tests/test_api_routes.py`
  - Verify the new latest-recommendation API and updated runtime payloads.
- Modify: `docs/implementation/checklist.md`
  - Settle the new task once implementation completes.

## Chunk 1: Persist Quality Data And Build Pure Rule Components

### Task 1: Add quality schema and upgrade hooks

**Files:**
- Modify: `app/db/models.py`
- Modify: `app/db/init_db.py`
- Modify: `tests/test_bootstrap_project.py`

- [ ] **Step 1: Write the failing bootstrap test**

```python
def test_init_db_creates_quality_tables_and_columns(tmp_path: Path):
    db_path = init_db(tmp_path / "app_state.db")
    names = set(read_table_names(db_path))
    assert {
        "recommendation_quality_audits",
        "quality_rule_outcomes",
    }.issubset(names)

    conn = sqlite3.connect(str(db_path))
    try:
        merged_columns = {
            row[1] for row in conn.execute("pragma table_info(daily_merged_recommendations)")
        }
    finally:
        conn.close()

    assert {
        "quality_status",
        "execution_score",
        "quality_summary",
        "risk_flags_json",
        "is_watch_only",
        "is_blocked",
    }.issubset(merged_columns)
```

- [ ] **Step 2: Run the bootstrap test to confirm the schema gap**

Run: `python -m pytest tests/test_bootstrap_project.py -q`
Expected: FAIL because the quality audit tables and merged-recommendation quality columns do not exist yet.

- [ ] **Step 3: Add the new ORM models and merged-row fields**

```python
class RecommendationQualityAudit(Base):
    __tablename__ = "recommendation_quality_audits"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trade_date: Mapped[str] = mapped_column(String(16), index=True)
    stock_code: Mapped[str] = mapped_column(String(32), index=True)
    final_action: Mapped[str] = mapped_column(String(32))
    quality_status: Mapped[str] = mapped_column(String(16), default="watch")
    execution_score: Mapped[float] = mapped_column(Float, default=0.0)
    quality_reasons_json: Mapped[str] = mapped_column(Text, default="")
    risk_flags_json: Mapped[str] = mapped_column(Text, default="")
```

Extend `DailyMergedRecommendation` with stored quality fields so every downstream reader has a stable source of truth.

- [ ] **Step 4: Add backward-compatible upgrade hooks**

Create `DAILY_MERGED_RECOMMENDATION_QUALITY_COLUMNS` and upgrade helpers in `app/db/init_db.py`, then register them in `init_db()` alongside the existing strategy-evaluation upgrades.

- [ ] **Step 5: Re-run the bootstrap test**

Run: `python -m pytest tests/test_bootstrap_project.py -q`
Expected: PASS

- [ ] **Step 6: Commit the schema slice**

Run: `git add app/db/models.py app/db/init_db.py tests/test_bootstrap_project.py`
Run: `git commit -m "feat_quality_gating_schema"`

### Task 2: Implement the pure signal quality evaluator

**Files:**
- Create: `engine/signal_quality_evaluator.py`
- Create: `tests/test_signal_quality_evaluator.py`
- Modify: `config/settings.py`

- [ ] **Step 1: Write the failing evaluator tests**

```python
def test_quality_evaluator_returns_pass_for_clean_multi_strategy_signal():
    result = evaluate_signal_quality(
        SignalQualityInput(
            stock_code="000001.SZ",
            final_action="买入",
            triggered_strategy_count=3,
            total_score=18.0,
            trend_above_ma20=True,
            trend_above_ma60=True,
            recent_return_3d=0.018,
            volume_ratio=1.35,
            conflicting_action_count=0,
            weak_strategy_count=0,
        ),
        thresholds=DEFAULT_THRESHOLDS,
    )
    assert result.quality_status == "pass"
    assert result.execution_score > 70


def test_quality_evaluator_downgrades_extended_buy_signal_to_watch():
    result = evaluate_signal_quality(...)
    assert result.quality_status == "watch"
    assert "extended_breakout" in result.risk_flags


def test_quality_evaluator_blocks_conflicting_signal():
    result = evaluate_signal_quality(...)
    assert result.quality_status == "blocked"
    assert any(reason["rule_code"] == "strategy_conflict" for reason in result.quality_reasons)
```

- [ ] **Step 2: Run the evaluator tests**

Run: `python -m pytest tests/test_signal_quality_evaluator.py -q`
Expected: FAIL because the evaluator module does not exist yet.

- [ ] **Step 3: Implement dataclasses, thresholds, and rule evaluation**

```python
@dataclass(frozen=True)
class SignalQualityInput:
    stock_code: str
    final_action: str
    triggered_strategy_count: int
    total_score: float
    trend_above_ma20: bool
    trend_above_ma60: bool
    recent_return_3d: float
    volume_ratio: float
    conflicting_action_count: int
    weak_strategy_count: int


def evaluate_signal_quality(
    payload: SignalQualityInput,
    *,
    thresholds: QualityThresholds,
) -> SignalQualityResult:
    ...
```

Implement the five rule families from the approved spec: trend integrity, chase-risk, volume distortion, strategy conflict, and sample confidence. Keep this module pure: it should never open SQLite or read files directly.

- [ ] **Step 4: Add a failure-fallback test before closing the file**

```python
def test_quality_evaluator_falls_back_to_watch_when_input_is_incomplete():
    result = evaluate_signal_quality(partial_input, thresholds=DEFAULT_THRESHOLDS)
    assert result.quality_status == "watch"
    assert result.risk_flags == ["evaluation_incomplete"]
```

- [ ] **Step 5: Add default threshold settings**

Expose the first-pass thresholds through `config/settings.py` so a future machine can tune them through `.env` without code edits.

- [ ] **Step 6: Re-run the evaluator tests**

Run: `python -m pytest tests/test_signal_quality_evaluator.py -q`
Expected: PASS

- [ ] **Step 7: Commit the evaluator slice**

Run: `git add engine/signal_quality_evaluator.py config/settings.py tests/test_signal_quality_evaluator.py`
Run: `git commit -m "feat_signal_quality_evaluator"`

### Task 3: Add quality audit persistence helpers

**Files:**
- Create: `engine/quality_audit_store.py`
- Create: `tests/test_quality_audit_store.py`

- [ ] **Step 1: Write the failing audit-store tests**

```python
def test_replace_trade_date_audits_persists_rows_and_rule_outcomes(tmp_path: Path):
    db_path = init_db(tmp_path / "app_state.db")
    store = QualityAuditStore(db_path)
    store.replace_trade_date_audits(
        trade_date="20260317",
        audits=[
            {
                "stock_code": "000001.SZ",
                "quality_status": "watch",
                "execution_score": 61.5,
                "quality_reasons": [{"rule_code": "extended_breakout", "message": "涨速偏快"}],
                "risk_flags": ["extended_breakout"],
            }
        ],
    )
    rows = store.load_audits_for_trade_date("20260317")
    assert rows[0]["stock_code"] == "000001.SZ"
    assert rows[0]["rule_outcomes"][0]["rule_code"] == "extended_breakout"
```

- [ ] **Step 2: Run the audit-store tests**

Run: `python -m pytest tests/test_quality_audit_store.py -q`
Expected: FAIL because the store does not exist yet.

- [ ] **Step 3: Implement a focused quality audit store**

```python
class QualityAuditStore:
    def replace_trade_date_audits(self, *, trade_date: str, audits: list[dict[str, Any]]) -> None: ...
    def load_audits_for_trade_date(self, trade_date: str) -> list[dict[str, Any]]: ...
    def load_latest_audit(self, stock_code: str) -> dict[str, Any] | None: ...
    def load_opening_audit_for_position(self, *, stock_code: str, open_trade_date: str) -> dict[str, Any] | None: ...
```

Keep all JSON encoding/decoding in this store so routes and presenters receive normalized Python structures.

- [ ] **Step 4: Re-run the audit-store tests**

Run: `python -m pytest tests/test_quality_audit_store.py -q`
Expected: PASS

- [ ] **Step 5: Commit the audit-store slice**

Run: `git add engine/quality_audit_store.py tests/test_quality_audit_store.py`
Run: `git commit -m "feat_quality_audit_store"`

## Chunk 2: Enrich The Daily Pipeline And Snapshot Outputs

### Task 4: Implement batch enrichment and ordering rules

**Files:**
- Create: `engine/recommendation_quality_enricher.py`
- Create: `tests/test_recommendation_quality_enricher.py`

- [ ] **Step 1: Write the failing enricher tests**

```python
def test_enrich_recommendations_orders_pass_before_watch_before_blocked():
    result = enrich_recommendations(
        merged_rows=[...],
        signal_rows=[...],
        strategy_quality_lookup={"s1": {"confidence_score": 0.8}},
    )
    assert [row["quality_status"] for row in result.ordered_rows] == [
        "pass",
        "watch",
        "blocked",
    ]


def test_enrich_recommendations_keeps_blocked_rows_out_of_main_list():
    result = enrich_recommendations(...)
    assert [row["stock_code"] for row in result.main_rows] == ["000001.SZ", "000002.SZ"]
    assert [row["stock_code"] for row in result.blocked_rows] == ["000003.SZ"]
```

- [ ] **Step 2: Run the enricher tests**

Run: `python -m pytest tests/test_recommendation_quality_enricher.py -q`
Expected: FAIL because the enricher module does not exist yet.

- [ ] **Step 3: Implement the batch orchestrator**

```python
def enrich_recommendations(
    *,
    merged_rows: list[dict[str, Any]],
    signal_rows: list[Any],
    strategy_quality_lookup: dict[str, dict[str, Any]],
    thresholds: QualityThresholds,
) -> EnrichmentResult:
    ...
```

The enricher should:

- derive per-stock inputs from merged rows and raw signals
- call `evaluate_signal_quality(...)`
- attach `quality_status`, `execution_score`, `quality_summary`, `risk_flags`, and score components
- compute `main_rows`, `watch_rows`, `blocked_rows`, and a new stable priority order

- [ ] **Step 4: Re-run the enricher tests**

Run: `python -m pytest tests/test_recommendation_quality_enricher.py -q`
Expected: PASS

- [ ] **Step 5: Commit the enricher slice**

Run: `git add engine/recommendation_quality_enricher.py tests/test_recommendation_quality_enricher.py`
Run: `git commit -m "feat_recommendation_quality_enricher"`

### Task 5: Thread quality enrichment into the daily job

**Files:**
- Modify: `scripts/run_daily_job.py`
- Modify: `tests/test_daily_job.py`

- [ ] **Step 1: Write the failing daily-job tests**

```python
def test_strategy_scan_job_persists_quality_fields(monkeypatch, tmp_path: Path):
    result = run_strategy_scan_job(run_date="20260317")
    rows = load_merged_rows(tmp_path / "app_state.db")
    assert rows[0]["quality_status"] == "pass"
    assert rows[0]["execution_score"] > 0


def test_prepare_recommendations_renumbers_priority_after_quality_ordering(monkeypatch):
    result = run_strategy_scan_job(run_date="20260317")
    assert extract_priority_order(...) == [
        ("000001.SZ", "pass"),
        ("000002.SZ", "watch"),
        ("000003.SZ", "blocked"),
    ]
```

- [ ] **Step 2: Run the targeted daily-job tests**

Run: `python -m pytest tests/test_daily_job.py -q`
Expected: FAIL because the scan step still persists only raw merged rows.

- [ ] **Step 3: Integrate the new enrichment pipeline**

Wire the flow in `scripts/run_daily_job.py`:

```python
quality_result = enrich_recommendations(
    merged_rows=merged_rows,
    signal_rows=signals,
    strategy_quality_lookup=_load_strategy_quality_lookup(settings.app_db_path),
    thresholds=_load_quality_thresholds(settings),
)
_persist_merged(settings.app_db_path, quality_result.ordered_rows)
QualityAuditStore(settings.app_db_path).replace_trade_date_audits(
    trade_date=trade_date,
    audits=quality_result.audit_rows,
)
```

Also update:

- `_purge_same_day_outputs(...)` to delete same-day quality audits
- `_persist_merged(...)` to write the new quality columns
- `_load_prepared_recommendations(...)` to return the enriched fields

- [ ] **Step 4: Re-run the daily-job tests**

Run: `python -m pytest tests/test_daily_job.py tests/test_recommendation_quality_enricher.py tests/test_quality_audit_store.py -q`
Expected: PASS

- [ ] **Step 5: Commit the daily-job slice**

Run: `git add scripts/run_daily_job.py tests/test_daily_job.py`
Run: `git commit -m "feat_daily_job_quality_enrichment"`

### Task 6: Extend the canonical snapshot and Feishu push output

**Files:**
- Modify: `engine/recommendation_snapshot.py`
- Modify: `integrations/feishu/formatter.py`
- Modify: `tests/test_recommendation_snapshot.py`
- Modify: `tests/test_feishu_formatter.py`

- [ ] **Step 1: Write the failing snapshot and Feishu tests**

```python
def test_recommendation_snapshot_splits_main_watch_and_blocked_counts():
    snapshot = build_recommendation_snapshot(...)
    assert snapshot["summary"]["quality_counts"] == {
        "pass": 2,
        "watch": 1,
        "blocked": 1,
    }
    assert snapshot["blocked_items"][0]["quality_status"] == "blocked"


def test_build_push_plan_shows_watch_pool_separately_and_summarizes_blocked():
    push_plan = build_push_plan(snapshot=snapshot, ops_url="http://localhost:8000/ops")
    assert "观察池" in push_plan["overview"]["content"]
    assert "被拦截" in push_plan["overview"]["content"]
    assert all("暂不买入" not in batch["content"] for batch in push_plan["details"])
```

- [ ] **Step 2: Run the snapshot and Feishu tests**

Run: `python -m pytest tests/test_recommendation_snapshot.py tests/test_feishu_formatter.py -q`
Expected: FAIL because the snapshot only knows action counts and the Feishu formatter only renders one undifferentiated detail list.

- [ ] **Step 3: Extend the snapshot contract**

Add stable fields to each item:

- `quality_status`
- `quality_status_label`
- `execution_score`
- `quality_summary`
- `quality_reasons`
- `risk_flags`
- `action_advice_label`

Also add summary-level fields:

- `quality_counts`
- `formal_recommendation_count`
- `watch_count`
- `blocked_count`

- [ ] **Step 4: Update Feishu rendering**

Keep the same transport shape of one overview plus detail batches, but render them in layers:

- overview: formal/watch/blocked counts and key blocking hints
- detail batches: formal recommendations first, then watch batches if any
- blocked items: overview summary only, not mixed into executable cards

- [ ] **Step 5: Re-run the snapshot and Feishu tests**

Run: `python -m pytest tests/test_recommendation_snapshot.py tests/test_feishu_formatter.py -q`
Expected: PASS

- [ ] **Step 6: Commit the snapshot/push slice**

Run: `git add engine/recommendation_snapshot.py integrations/feishu/formatter.py tests/test_recommendation_snapshot.py tests/test_feishu_formatter.py`
Run: `git commit -m "feat_quality_snapshot_and_feishu"`

## Chunk 3: Expose Quality Through Web, API, And Historical Analysis

### Task 7: Add quality-aware analytics and presenter helpers

**Files:**
- Modify: `engine/analytics.py`
- Modify: `app/web/presenters.py`
- Modify: `tests/test_analytics.py`
- Modify: `tests/test_web_presenters.py`

- [ ] **Step 1: Write the failing analytics and presenter tests**

```python
def test_build_history_page_analytics_returns_quality_breakdown():
    analytics = build_history_page_analytics(
        merged_rows=[
            {"trade_date": "20260317", "stock_code": "000001.SZ", "quality_status": "pass"},
            {"trade_date": "20260317", "stock_code": "000002.SZ", "quality_status": "watch"},
        ],
        ...
    )
    assert analytics["overview"]["quality_counts"]["pass"] == 1


def test_build_stock_detail_view_includes_quality_verdict_and_rule_hits():
    detail = build_stock_detail_view(...)
    assert detail["quality"]["status_label"] == "放行"
    assert detail["quality"]["rule_outcomes"][0]["rule_title"] == "趋势完整度"
```

- [ ] **Step 2: Run the analytics and presenter tests**

Run: `python -m pytest tests/test_analytics.py tests/test_web_presenters.py -q`
Expected: FAIL because history/detail/review payloads do not carry quality data yet.

- [ ] **Step 3: Extend analytics helpers**

Add:

- quality counts in history overview
- quality-based review outcome comparisons
- score-band summaries for later manual tuning

Do not re-read SQLite inside `engine/analytics.py`; consume normalized rows passed from routes.

- [ ] **Step 4: Extend presenter payloads**

Add human-readable helpers such as:

```python
def present_quality_status(status: str) -> dict[str, str]: ...
def build_quality_reason_lines(audit_row: dict[str, Any]) -> list[str]: ...
```

Update dashboard/detail/history/review payload builders so templates can render direct fields instead of branching heavily.

- [ ] **Step 5: Re-run the analytics and presenter tests**

Run: `python -m pytest tests/test_analytics.py tests/test_web_presenters.py -q`
Expected: PASS

- [ ] **Step 6: Commit the analytics/presenter slice**

Run: `git add engine/analytics.py app/web/presenters.py tests/test_analytics.py tests/test_web_presenters.py`
Run: `git commit -m "feat_quality_history_and_presenters"`

### Task 8: Wire routes, templates, CSS, and latest snapshot API

**Files:**
- Modify: `app/web/routes.py`
- Modify: `app/api/routes.py`
- Modify: `app/templates/dashboard.html`
- Modify: `app/templates/stock_detail.html`
- Modify: `app/templates/history.html`
- Modify: `app/templates/reviews.html`
- Modify: `app/static/css/app.css`
- Modify: `tests/test_web_routes.py`
- Modify: `tests/test_api_routes.py`

- [ ] **Step 1: Write the failing route tests**

```python
def test_dashboard_renders_formal_recommendations_and_watch_pool(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "今日正式推荐" in response.text
    assert "观察池" in response.text


def test_latest_recommendations_api_returns_quality_snapshot(client):
    response = client.get("/api/recommendations/latest")
    assert response.status_code == 200
    payload = response.json()
    assert payload["snapshot"]["summary"]["quality_counts"]["pass"] >= 0
```

- [ ] **Step 2: Run the route tests**

Run: `python -m pytest tests/test_web_routes.py tests/test_api_routes.py -q`
Expected: FAIL because the routes and templates do not load or render the new quality sections.

- [ ] **Step 3: Update Web route loaders**

In `app/web/routes.py`:

- include quality columns when reading `daily_merged_recommendations`
- load audit rows and rule outcomes via `QualityAuditStore`
- pass opening-day quality audit data into history and review views

- [ ] **Step 4: Add the latest snapshot API**

Add `GET /api/recommendations/latest` that returns the most recent enriched snapshot built from app DB data. Keep it read-only and reuse the same snapshot contract as Feishu/Web.

- [ ] **Step 5: Update templates and styling**

Render:

- dashboard sections: `正式推荐`, `观察池`, `被拦截摘要`
- stock detail quality card with reasons and risk badges
- history quality status and execution score columns
- review quality-vs-outcome summary blocks

Use CSS utility classes for `quality-pass`, `quality-watch`, and `quality-blocked` badges so the templates stay simple.

- [ ] **Step 6: Re-run the route tests**

Run: `python -m pytest tests/test_web_routes.py tests/test_api_routes.py -q`
Expected: PASS

- [ ] **Step 7: Commit the route/template slice**

Run: `git add app/web/routes.py app/api/routes.py app/templates/dashboard.html app/templates/stock_detail.html app/templates/history.html app/templates/reviews.html app/static/css/app.css tests/test_web_routes.py tests/test_api_routes.py`
Run: `git commit -m "feat_quality_gating_web_and_api"`

## Chunk 4: Verify, Settle, And Prepare Execution Handoff

### Task 9: Run verification and settle project state

**Files:**
- Modify: `docs/implementation/checklist.md`
- Test: `python -m pytest -q`
- Test: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py --root .`
- Test: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\resume_context_governor.py --root .`

- [ ] **Step 1: Run the Phase 2A focused tests**

Run: `python -m pytest tests/test_bootstrap_project.py tests/test_signal_quality_evaluator.py tests/test_recommendation_quality_enricher.py tests/test_quality_audit_store.py tests/test_daily_job.py tests/test_recommendation_snapshot.py tests/test_feishu_formatter.py tests/test_analytics.py tests/test_web_presenters.py tests/test_web_routes.py tests/test_api_routes.py -q`
Expected: PASS

- [ ] **Step 2: Run the full suite**

Run: `python -m pytest -q`
Expected: PASS at a new baseline above the current `108 passed` floor.

- [ ] **Step 3: Update the implementation checklist**

Add a new settled task entry for Phase 2A with evidence pointing to:

- `docs/superpowers/specs/2026-03-17-recommendation-quality-gating-design.md`
- `docs/superpowers/plans/2026-03-17-recommendation-quality-gating.md`
- the new engine/store files
- the updated daily job, snapshot, Feishu, analytics, route, template, and test files
- the full pytest result

- [ ] **Step 4: Refresh resume context**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py --root .`
Expected: PASS and regenerated `.codex/context` artifacts without duplicate IDs

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\resume_context_governor.py --root .`
Expected: `active-context.md` advances to the next pending task after Phase 2A

- [ ] **Step 5: Inspect the final worktree**

Run: `git status --short`
Expected: only intended Phase 2A files and refreshed context artifacts remain changed.

- [ ] **Step 6: Commit the completed feature**

Run: `git add .`
Run: `git commit -m "feat_recommendation_quality_gating"`
