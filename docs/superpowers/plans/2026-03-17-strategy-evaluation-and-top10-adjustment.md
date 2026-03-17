# Strategy Evaluation And Top10 Adjustment Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a weekly strategy-evaluation and Top10-adjustment workflow that scores the candidate pool on the latest 180-day window, proposes a new Top10 with human-readable reasons, and only changes the daily recommendation strategy set after manual confirmation.

**Architecture:** Keep the current daily recommendation chain intact and layer a separate strategy-management flow on top of it. Persist weekly evaluation runs, per-strategy metrics, candidate Top10 snapshots, and manual decisions in the app DB; resolve the daily effective strategy set from the latest confirmed decision with a safe fallback to the existing static catalog; expose the whole review-confirm-history loop through dedicated Web and API surfaces.

**Tech Stack:** FastAPI, Jinja2 templates, APScheduler, SQLite via SQLAlchemy models plus raw `sqlite3`, existing `engine.analytics` and `engine.recommendation_snapshot` patterns, pytest

---

## File Map

- Create: `config/strategy_candidate_pool.json`
  - Candidate strategy pool used by weekly evaluation; initial content can mirror the current enabled catalog and expand later.
- Create: `engine/strategy_evaluation.py`
  - Pure scoring logic for 180-day metrics, confidence adjustment, sample guardrails, and normalized composite scores.
- Create: `engine/strategy_top10_selection.py`
  - Ranking, Top10 generation, keep/add/drop diffing, rank-delta calculation, and human-readable summary assembly.
- Create: `engine/strategy_evaluation_store.py`
  - Persistence helpers for evaluation runs, per-strategy results, candidate snapshots, decisions, and effective Top10 lookup.
- Create: `engine/strategy_decision_review.py`
  - Post-decision 1w / 4w / 8w follow-up rollups for the adjustment history page.
- Create: `scripts/run_weekly_strategy_evaluation.py`
  - Weekly job entry point that validates market freshness, evaluates the candidate pool, stores the snapshot, and returns a JSON result.
- Create: `app/templates/strategy_evaluations.html`
  - Weekly evaluation overview page.
- Create: `app/templates/strategy_evaluation_detail.html`
  - Single-strategy detail page with rules, metrics, ranking context, and recent hit summary.
- Create: `app/templates/strategy_top10_decision.html`
  - Manual confirmation page for keep / add / drop decisions.
- Create: `app/templates/strategy_top10_history.html`
  - Historical adjustment page with confirmation status and follow-up performance.
- Create: `tests/test_strategy_evaluation.py`
  - Unit tests for scoring, confidence, guardrails, and composite-score math.
- Create: `tests/test_strategy_top10_selection.py`
  - Unit tests for ranking, ranking deltas, candidate Top10 generation, and diff summaries.
- Create: `tests/test_strategy_evaluation_store.py`
  - Persistence tests for runs, results, snapshots, decisions, and effective Top10 resolution.
- Create: `tests/test_strategy_decision_review.py`
  - Tests for 1w / 4w / 8w follow-up calculations.
- Create: `tests/test_weekly_strategy_evaluation.py`
  - Integration tests for the weekly evaluation runner.
- Modify: `engine/strategy_registry.py`
  - Add candidate-pool loading and active-catalog resolution helpers while preserving the current lightweight registry pattern.
- Modify: `app/db/models.py`
  - Add the four strategy-evaluation tables.
- Modify: `app/db/init_db.py`
  - Ensure new tables and backward-compatible schema upgrades exist on old app DBs.
- Modify: `config/settings.py`
  - Add weekly evaluation schedule settings.
- Modify: `scripts/run_daily_job.py`
  - Switch daily scanning to the confirmed effective Top10 resolver instead of always reading the static file.
- Modify: `app/web/presenters.py`
  - Add overview/detail/decision/history presenters and helper formatters for strategy management.
- Modify: `app/web/routes.py`
  - Add Web routes for strategy evaluation overview, detail, decision, and history pages.
- Modify: `app/api/routes.py`
  - Add JSON endpoints to trigger a weekly evaluation run and confirm a candidate Top10 snapshot.
- Modify: `app/main.py`
  - Register the weekly APScheduler job.
- Modify: `tests/test_strategy_registry.py`
  - Cover candidate-pool and active-catalog selection helpers.
- Modify: `tests/test_daily_job.py`
  - Verify daily scan uses confirmed Top10 and falls back safely when no decision exists.
- Modify: `tests/test_web_presenters.py`
  - Verify the new strategy-management presenter payloads.
- Modify: `tests/test_web_routes.py`
  - Verify the four new pages render correctly.
- Modify: `tests/test_api_routes.py`
  - Verify evaluation-run and decision-confirm endpoints.
- Modify: `tests/test_scheduler.py`
  - Verify the weekly evaluation schedule is registered alongside the existing daily jobs.
- Modify: `docs/implementation/checklist.md`
  - Mark implementation evidence and final task state after the feature lands.

## Chunk 1: Split Candidate Pool From Effective Top10

### Task 1: Add candidate-pool configuration and registry helpers

**Files:**
- Create: `config/strategy_candidate_pool.json`
- Modify: `engine/strategy_registry.py`
- Modify: `tests/test_strategy_registry.py`

- [ ] **Step 1: Write the failing registry tests**

```python
def test_load_candidate_pool_keeps_rule_texts(tmp_path: Path):
    pool_path = tmp_path / "strategy_candidate_pool.json"
    pool_path.write_text(
        json.dumps(
            [
                {
                    "strategy_id": "s2",
                    "strategy_name": "策略二",
                    "buy_rule_text": "回踩后买入",
                    "sell_rule_text": "破位后卖出",
                    "enabled": True,
                    "priority_weight": 1.0,
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    registry = StrategyRegistry.load_from_file(pool_path)
    active = registry.select_active(["s2"])
    assert [item.strategy_id for item in active] == ["s2"]
    assert active[0].buy_rule_text == "回踩后买入"


def test_select_active_falls_back_to_enabled_order_when_ids_missing():
    registry = StrategyRegistry(
        [
            StrategyDefinition("s1", "策略一", "买", "卖", True, 1.0),
            StrategyDefinition("s2", "策略二", "买", "卖", True, 0.9),
        ]
    )
    active = registry.select_active(["missing"])
    assert [item.strategy_id for item in active] == ["s1", "s2"]
```

- [ ] **Step 2: Run the targeted tests to confirm the new behavior is missing**

Run: `python -m pytest tests/test_strategy_registry.py -q`
Expected: FAIL because `select_active` and the candidate-pool path are not implemented yet.

- [ ] **Step 3: Implement the minimal registry changes**

```python
class StrategyRegistry:
    ...
    def select_active(self, strategy_ids: list[str] | None = None) -> list[StrategyDefinition]:
        enabled = [strategy for strategy in self._strategies if strategy.enabled]
        if not strategy_ids:
            return enabled
        by_id = {strategy.strategy_id: strategy for strategy in enabled}
        ordered = [by_id[item] for item in strategy_ids if item in by_id]
        return ordered or enabled
```

- [ ] **Step 4: Seed the first candidate-pool file**

Copy the current enabled strategy definitions from `config/strategy_catalog.json` into `config/strategy_candidate_pool.json` without changing rule text or ids. Treat the new file as the evaluation input and keep the old file as the fallback active seed.

- [ ] **Step 5: Re-run the registry tests**

Run: `python -m pytest tests/test_strategy_registry.py -q`
Expected: PASS

- [ ] **Step 6: Commit the registry slice**

Run: `git add config/strategy_candidate_pool.json engine/strategy_registry.py tests/test_strategy_registry.py`
Run: `git commit -m "feat_strategy_candidate_pool_registry"`

### Task 2: Add app-DB tables and upgrade hooks for weekly evaluation state

**Files:**
- Modify: `app/db/models.py`
- Modify: `app/db/init_db.py`
- Modify: `tests/test_bootstrap_project.py`

- [ ] **Step 1: Write the failing schema test**

```python
def test_init_db_creates_strategy_evaluation_tables(tmp_path: Path):
    db_path = tmp_path / "app_state.db"
    init_db(db_path)
    names = set(read_table_names(db_path))
    assert {
        "strategy_evaluation_runs",
        "strategy_evaluation_results",
        "strategy_top10_snapshots",
        "strategy_top10_decisions",
    }.issubset(names)
```

- [ ] **Step 2: Run the schema test**

Run: `python -m pytest tests/test_bootstrap_project.py -q`
Expected: FAIL because the four strategy-evaluation tables do not exist yet.

- [ ] **Step 3: Add the new ORM models**

```python
class StrategyEvaluationRun(Base):
    __tablename__ = "strategy_evaluation_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_date: Mapped[str] = mapped_column(String(16), index=True)
    window_start: Mapped[str] = mapped_column(String(16))
    window_end: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(32), default="pending")
    summary_text: Mapped[str] = mapped_column(Text, default="")
```

Add companion models for per-strategy results, Top10 snapshots, and decisions using the field set defined in the approved spec.

- [ ] **Step 4: Extend `init_db` for backward-compatible upgrades**

Use the existing upgrade pattern so old app DBs pick up any newly added columns without destructive migration steps.

- [ ] **Step 5: Re-run the schema test**

Run: `python -m pytest tests/test_bootstrap_project.py -q`
Expected: PASS

- [ ] **Step 6: Commit the schema slice**

Run: `git add app/db/models.py app/db/init_db.py tests/test_bootstrap_project.py`
Run: `git commit -m "feat_strategy_evaluation_schema"`

### Task 3: Add persistence helpers for runs, results, snapshots, and decisions

**Files:**
- Create: `engine/strategy_evaluation_store.py`
- Create: `tests/test_strategy_evaluation_store.py`

- [ ] **Step 1: Write the failing persistence tests**

```python
def test_persist_run_results_snapshot_and_confirmed_decision(tmp_path: Path):
    db_path = init_db(tmp_path / "app_state.db")
    store = StrategyEvaluationStore(db_path)
    run_id = store.create_run(run_date="20260317", window_start="20250918", window_end="20260316")
    store.save_results(run_id, [{"strategy_id": "s1", "strategy_name": "策略一", "rank_no": 1}])
    snapshot_id = store.save_snapshot(
        run_id,
        active_top10=["s2"],
        candidate_top10=["s1"],
        keep_list=[],
        add_list=["s1"],
        drop_list=["s2"],
        summary_text="建议换入 s1",
    )
    store.confirm_snapshot(snapshot_id, effective_top10=["s1"], decision_note="人工确认")
    assert store.load_latest_confirmed_top10() == ["s1"]
```

- [ ] **Step 2: Run the persistence tests**

Run: `python -m pytest tests/test_strategy_evaluation_store.py -q`
Expected: FAIL because the store module does not exist yet.

- [ ] **Step 3: Implement the store with focused methods**

```python
class StrategyEvaluationStore:
    def create_run(...): ...
    def save_results(...): ...
    def save_snapshot(...): ...
    def confirm_snapshot(...): ...
    def load_latest_confirmed_top10(...): ...
    def load_latest_snapshot(...): ...
```

Keep read/write responsibilities here so the evaluation engine stays pure.

- [ ] **Step 4: Re-run the persistence tests**

Run: `python -m pytest tests/test_strategy_evaluation_store.py -q`
Expected: PASS

- [ ] **Step 5: Commit the persistence slice**

Run: `git add engine/strategy_evaluation_store.py tests/test_strategy_evaluation_store.py`
Run: `git commit -m "feat_strategy_evaluation_store"`

## Chunk 2: Build The Weekly Evaluation Core

### Task 4: Implement composite scoring, confidence, and guardrail math

**Files:**
- Create: `engine/strategy_evaluation.py`
- Create: `tests/test_strategy_evaluation.py`

- [ ] **Step 1: Write the failing scoring tests**

```python
def test_confidence_score_penalizes_small_samples():
    assert compute_confidence_score(trade_count=2, avg_holding_days=6) < 0.5


def test_guardrail_marks_low_sample_strategy_as_observation_only():
    result = finalize_strategy_score(
        StrategyMetricInput(
            strategy_id="s1",
            strategy_name="样本不足策略",
            return_pct=0.18,
            win_rate=0.7,
            max_drawdown_pct=0.05,
            trade_count=2,
            avg_holding_days=4,
            avg_trade_return_pct=0.04,
        ),
        min_trade_count=5,
    )
    assert result.eligible_for_top10 is False
```

- [ ] **Step 2: Run the scoring tests**

Run: `python -m pytest tests/test_strategy_evaluation.py -q`
Expected: FAIL because the scoring module does not exist yet.

- [ ] **Step 3: Implement the metric dataclasses and score functions**

```python
@dataclass
class StrategyMetricInput:
    strategy_id: str
    strategy_name: str
    return_pct: float
    win_rate: float
    max_drawdown_pct: float
    trade_count: int
    avg_holding_days: float
    avg_trade_return_pct: float


def finalize_strategy_score(metric: StrategyMetricInput, *, min_trade_count: int) -> StrategyEvaluationResult:
    confidence = compute_confidence_score(...)
    composite = (
        normalize_return(metric.return_pct) * 0.35
        + metric.win_rate * 0.25
        + normalize_drawdown(metric.max_drawdown_pct) * 0.20
        + confidence * 0.20
    )
    ...
```

- [ ] **Step 4: Add an outlier-downweight test before closing the file**

```python
def test_outlier_heavy_strategy_gets_confidence_penalty():
    result = finalize_strategy_score(...)
    assert result.warning_flags == ["outlier_heavy"]
```

- [ ] **Step 5: Re-run the scoring tests**

Run: `python -m pytest tests/test_strategy_evaluation.py -q`
Expected: PASS

- [ ] **Step 6: Commit the scoring slice**

Run: `git add engine/strategy_evaluation.py tests/test_strategy_evaluation.py`
Run: `git commit -m "feat_strategy_composite_scoring"`

### Task 5: Implement candidate Top10 selection and diff generation

**Files:**
- Create: `engine/strategy_top10_selection.py`
- Create: `tests/test_strategy_top10_selection.py`

- [ ] **Step 1: Write the failing selection tests**

```python
def test_build_candidate_top10_returns_keep_add_and_drop_lists():
    current_ids = ["s1", "s2", "s3"]
    ranked = [
        StrategyEvaluationResult(strategy_id="s2", strategy_name="策略二", composite_score=0.93, rank_no=1, eligible_for_top10=True),
        StrategyEvaluationResult(strategy_id="s4", strategy_name="策略四", composite_score=0.91, rank_no=2, eligible_for_top10=True),
        StrategyEvaluationResult(strategy_id="s1", strategy_name="策略一", composite_score=0.88, rank_no=3, eligible_for_top10=True),
    ]
    proposal = build_top10_proposal(ranked, current_ids=current_ids, limit=3)
    assert proposal.keep_list == ["s2", "s1"]
    assert proposal.add_list == ["s4"]
    assert proposal.drop_list == ["s3"]
```

- [ ] **Step 2: Run the selection tests**

Run: `python -m pytest tests/test_strategy_top10_selection.py -q`
Expected: FAIL because the selection module does not exist yet.

- [ ] **Step 3: Implement the proposal builder**

```python
def build_top10_proposal(
    ranked_results: list[StrategyEvaluationResult],
    *,
    current_ids: list[str],
    limit: int = 10,
) -> Top10Proposal:
    eligible = [item for item in ranked_results if item.eligible_for_top10][:limit]
    candidate_ids = [item.strategy_id for item in eligible]
    keep_list = [item for item in candidate_ids if item in current_ids]
    add_list = [item for item in candidate_ids if item not in current_ids]
    drop_list = [item for item in current_ids if item not in candidate_ids]
    return Top10Proposal(...)
```

- [ ] **Step 4: Add tests for rank delta and human-readable summary text**

Check that the proposal can say things like `建议换入 2 条，建议换出 2 条，保留 8 条`.

- [ ] **Step 5: Re-run the selection tests**

Run: `python -m pytest tests/test_strategy_top10_selection.py -q`
Expected: PASS

- [ ] **Step 6: Commit the selection slice**

Run: `git add engine/strategy_top10_selection.py tests/test_strategy_top10_selection.py`
Run: `git commit -m "feat_strategy_top10_selection"`

### Task 6: Add the weekly evaluation runner with freshness blocking

**Files:**
- Create: `scripts/run_weekly_strategy_evaluation.py`
- Create: `tests/test_weekly_strategy_evaluation.py`
- Modify: `config/settings.py`

- [ ] **Step 1: Write the failing weekly-run tests**

```python
def test_weekly_evaluation_persists_results_and_snapshot(tmp_path: Path):
    result = run_weekly_strategy_evaluation(run_date="20260317")
    assert result["status"] == "ready"
    assert result["candidate_top10_count"] == 10


def test_weekly_evaluation_blocks_when_market_data_is_stale(monkeypatch):
    monkeypatch.setattr(module_under_test, "load_runtime_diagnosis", lambda **_: {"diagnosis_code": "market_data_stale"})
    result = run_weekly_strategy_evaluation(run_date="20260317")
    assert result["status"] == "blocked"
```

- [ ] **Step 2: Run the weekly-run tests**

Run: `python -m pytest tests/test_weekly_strategy_evaluation.py -q`
Expected: FAIL because the runner does not exist yet.

- [ ] **Step 3: Implement the runner in thin orchestration style**

```python
def run_weekly_strategy_evaluation(run_date: str | None = None) -> dict[str, object]:
    settings = load_settings()
    diagnosis = load_runtime_diagnosis(...)
    if diagnosis["diagnosis_code"] == "market_data_stale":
        return {"status": "blocked", ...}
    registry = StrategyRegistry.load_from_file(PROJECT_ROOT / "config" / "strategy_candidate_pool.json")
    active_ids = StrategyEvaluationStore(settings.app_db_path).load_latest_confirmed_top10()
    results = evaluate_candidate_pool(...)
    proposal = build_top10_proposal(results, current_ids=active_ids or fallback_ids)
    ...
```

- [ ] **Step 4: Re-run the weekly-run tests**

Run: `python -m pytest tests/test_weekly_strategy_evaluation.py -q`
Expected: PASS

- [ ] **Step 5: Commit the weekly-run slice**

Run: `git add scripts/run_weekly_strategy_evaluation.py config/settings.py tests/test_weekly_strategy_evaluation.py`
Run: `git commit -m "feat_weekly_strategy_evaluation_runner"`

## Chunk 3: Wire The Flow Into Daily Runtime, Web, And API Surfaces

### Task 7: Make the daily recommendation pipeline read only confirmed active Top10

**Files:**
- Modify: `engine/strategy_registry.py`
- Modify: `scripts/run_daily_job.py`
- Modify: `tests/test_daily_job.py`

- [ ] **Step 1: Write the failing daily-pipeline tests**

```python
def test_prepare_recommendations_uses_latest_confirmed_top10(monkeypatch, tmp_path: Path):
    ...
    assert captured_catalog_ids == ["s9", "s7", "s3"]


def test_prepare_recommendations_falls_back_to_static_catalog_without_decision(monkeypatch):
    ...
    assert captured_catalog_ids == ["s1", "s2", "s3"]
```

- [ ] **Step 2: Run the targeted daily-job tests**

Run: `python -m pytest tests/test_daily_job.py -q`
Expected: FAIL because the daily job always reads `config/strategy_catalog.json`.

- [ ] **Step 3: Implement the active-catalog resolver**

```python
def resolve_effective_catalog(project_root: Path, app_db_path: str | Path) -> list[dict[str, Any]]:
    candidate_registry = StrategyRegistry.load_from_file(project_root / "config" / "strategy_candidate_pool.json")
    active_ids = StrategyEvaluationStore(app_db_path).load_latest_confirmed_top10()
    if not active_ids:
        return json.loads((project_root / "config" / "strategy_catalog.json").read_text(encoding="utf-8"))
    return [item.to_dict() for item in candidate_registry.select_active(active_ids)]
```

- [ ] **Step 4: Route all daily-catalog reads through the new resolver**

Replace `_load_strategy_catalog` inside `scripts/run_daily_job.py` so scan, push snapshot, and stock detail strategy-name resolution all align with the confirmed effective Top10.

- [ ] **Step 5: Re-run the daily-job tests**

Run: `python -m pytest tests/test_daily_job.py tests/test_strategy_registry.py -q`
Expected: PASS

- [ ] **Step 6: Commit the daily-pipeline slice**

Run: `git add engine/strategy_registry.py scripts/run_daily_job.py tests/test_daily_job.py tests/test_strategy_registry.py`
Run: `git commit -m "feat_daily_pipeline_effective_top10"`

### Task 8: Add presenters for overview, detail, decision, and follow-up history

**Files:**
- Create: `engine/strategy_decision_review.py`
- Create: `tests/test_strategy_decision_review.py`
- Modify: `app/web/presenters.py`
- Modify: `tests/test_web_presenters.py`

- [ ] **Step 1: Write the failing presenter and follow-up tests**

```python
def test_build_strategy_evaluation_overview_view_returns_human_summary():
    view = build_strategy_evaluation_overview_view(...)
    assert view["headline"] == "本周建议调整 2 条策略"
    assert view["candidate_top10"][0]["strategy_name"] == "策略一"


def test_build_decision_followups_returns_1w_4w_8w_windows():
    followups = build_decision_followups(...)
    assert [item["window_label"] for item in followups] == ["1周", "4周", "8周"]
```

- [ ] **Step 2: Run the presenter-focused tests**

Run: `python -m pytest tests/test_strategy_decision_review.py tests/test_web_presenters.py -q`
Expected: FAIL because the strategy-management presenters do not exist yet.

- [ ] **Step 3: Implement follow-up rollups and human-readable presenter payloads**

```python
def build_strategy_evaluation_overview_view(...):
    return {
        "headline": f"本周建议调整 {len(add_list)} 条策略",
        "summary_text": summary_text,
        "active_top10": [...],
        "candidate_top10": [...],
        "risk_alerts": [...],
    }
```

Keep the presenter layer responsible for phrasing like `建议保留 8 条，换入 2 条，换出 2 条`, not the template.

- [ ] **Step 4: Re-run the presenter-focused tests**

Run: `python -m pytest tests/test_strategy_decision_review.py tests/test_web_presenters.py -q`
Expected: PASS

- [ ] **Step 5: Commit the presenter slice**

Run: `git add engine/strategy_decision_review.py app/web/presenters.py tests/test_strategy_decision_review.py tests/test_web_presenters.py`
Run: `git commit -m "feat_strategy_management_presenters"`

### Task 9: Add Web pages and JSON endpoints for evaluation and confirmation

**Files:**
- Modify: `app/web/routes.py`
- Modify: `app/api/routes.py`
- Create: `app/templates/strategy_evaluations.html`
- Create: `app/templates/strategy_evaluation_detail.html`
- Create: `app/templates/strategy_top10_decision.html`
- Create: `app/templates/strategy_top10_history.html`
- Modify: `tests/test_web_routes.py`
- Modify: `tests/test_api_routes.py`

- [ ] **Step 1: Write the failing route tests**

```python
def test_strategy_evaluations_page_renders(client):
    response = client.get("/strategy-evaluations")
    assert response.status_code == 200
    assert "本周候选 Top10" in response.text


def test_confirm_strategy_top10_snapshot(client):
    response = client.post("/api/strategy-top10/decisions/1/confirm", json={"decision_note": "同意"})
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
```

- [ ] **Step 2: Run the route tests**

Run: `python -m pytest tests/test_web_routes.py tests/test_api_routes.py -q`
Expected: FAIL because the routes and templates do not exist yet.

- [ ] **Step 3: Implement the Web routes**

Add:

- `GET /strategy-evaluations`
- `GET /strategy-evaluations/{run_id}`
- `GET /strategy-top10/decisions/{snapshot_id}`
- `GET /strategy-top10/history`

Load data from `StrategyEvaluationStore`, join it with the candidate pool, and present it through the new presenter helpers.

- [ ] **Step 4: Implement the JSON endpoints**

Add:

- `POST /api/strategy-evaluations/run`
- `POST /api/strategy-top10/decisions/{snapshot_id}/confirm`

Return explicit JSON with `status`, `run_id` or `snapshot_id`, and the effective Top10 after confirmation.

- [ ] **Step 5: Build the four focused templates**

Keep the pages decision-first:

- overview page: active Top10 vs candidate Top10 vs diff
- detail page: strategy rules, metrics, rank trend, recent hit summary
- decision page: keep / add / drop tables plus confirm CTA
- history page: confirmed vs unconfirmed decisions with 1w / 4w / 8w follow-up blocks

- [ ] **Step 6: Re-run the route tests**

Run: `python -m pytest tests/test_web_routes.py tests/test_api_routes.py -q`
Expected: PASS

- [ ] **Step 7: Commit the route-and-template slice**

Run: `git add app/web/routes.py app/api/routes.py app/templates/strategy_evaluations.html app/templates/strategy_evaluation_detail.html app/templates/strategy_top10_decision.html app/templates/strategy_top10_history.html tests/test_web_routes.py tests/test_api_routes.py`
Run: `git commit -m "feat_strategy_management_ui_and_api"`

## Chunk 4: Schedule, Verify, And Settle Project State

### Task 10: Register the weekly evaluation schedule

**Files:**
- Modify: `config/settings.py`
- Modify: `app/main.py`
- Modify: `tests/test_scheduler.py`

- [ ] **Step 1: Write the failing scheduler test**

```python
def test_ensure_scheduler_registers_weekly_strategy_evaluation_job(monkeypatch):
    monkeypatch.setattr(
        main_module,
        "load_settings",
        lambda: SimpleNamespace(
            market_update_time="07:40",
            strategy_scan_time="07:50",
            daily_push_time="08:00",
            strategy_evaluation_day="sun",
            strategy_evaluation_time="18:00",
        ),
    )
    ...
    assert ("weekly_strategy_evaluation", "sun 18:00", "run_weekly_strategy_evaluation") in added_jobs
```

- [ ] **Step 2: Run the scheduler test**

Run: `python -m pytest tests/test_scheduler.py -q`
Expected: FAIL because the weekly job is not registered yet.

- [ ] **Step 3: Add weekly schedule settings and registration**

Use a small helper that parses `strategy_evaluation_time` into hour/minute and registers a `CronTrigger(day_of_week=..., hour=..., minute=...)` job id such as `weekly_strategy_evaluation`.

- [ ] **Step 4: Re-run the scheduler test**

Run: `python -m pytest tests/test_scheduler.py -q`
Expected: PASS

- [ ] **Step 5: Commit the scheduler slice**

Run: `git add config/settings.py app/main.py tests/test_scheduler.py`
Run: `git commit -m "feat_weekly_strategy_scheduler"`

### Task 11: Run full verification, then settle checklist and resume state

**Files:**
- Modify: `docs/implementation/checklist.md`
- Test: `python -m pytest -q`
- Test: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py --root .`
- Test: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\resume_context_governor.py --root .`

- [ ] **Step 1: Run the feature-focused test set before the full suite**

Run: `python -m pytest tests/test_strategy_registry.py tests/test_strategy_evaluation.py tests/test_strategy_top10_selection.py tests/test_strategy_evaluation_store.py tests/test_strategy_decision_review.py tests/test_weekly_strategy_evaluation.py tests/test_daily_job.py tests/test_web_presenters.py tests/test_web_routes.py tests/test_api_routes.py tests/test_scheduler.py -q`
Expected: PASS

- [ ] **Step 2: Run the full suite**

Run: `python -m pytest -q`
Expected: PASS at the new full-suite baseline with no regression below the existing `79 passed` floor.

- [ ] **Step 3: Update the implementation checklist evidence**

Add the final evidence for T-017, including:

- `docs/superpowers/specs/2026-03-17-strategy-evaluation-and-top10-adjustment-design.md`
- `docs/superpowers/plans/2026-03-17-strategy-evaluation-and-top10-adjustment.md`
- new engine, script, route, template, and test files
- `python -m pytest -q -> ... passed`

- [ ] **Step 4: Settle the checklist and refresh resume context**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py --root .`
Expected: PASS and regenerated `.codex/context` artifacts with no duplicate task IDs or dependency cycles

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\resume_context_governor.py --root .`
Expected: `active-context.md` advances to the next task after T-017

- [ ] **Step 5: Inspect the worktree**

Run: `git status --short`
Expected: only the intended Phase 2 feature files and context artifacts remain changed

- [ ] **Step 6: Commit the final feature slice**

Run: `git add .`
Run: `git commit -m "feat_strategy_evaluation_and_top10_adjustment"`
