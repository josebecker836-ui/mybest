# Runtime Diagnosis And Data Freshness Blocking Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a reusable runtime diagnosis layer that tells the operator whether today's pipeline is usable, and block scan/push when market data is provably stale.

**Architecture:** Keep the current `07:40 -> 07:50 -> 08:00` workflow and existing SQLite tables, but derive one diagnosis object from `daily_job_states`, `daily_merged_recommendations`, `push_batches`, and market DB facts. Reuse that diagnosis object in the daily job guardrails, API responses, and Jinja views so every surface explains the same state in the same wording.

**Tech Stack:** Python 3.11, FastAPI, Jinja2, SQLite, pytest

---

## File Map

- Create: `engine/runtime_diagnosis.py`
  - Load runtime facts from app DB + market DB, resolve expected trade date, compute freshness confidence, and emit one diagnosis object.
- Create: `tests/test_runtime_diagnosis.py`
  - Pure rule coverage for `waiting_update`, `update_failed`, `market_data_stale`, `scan_failed`, `no_signal_normal`, `ready_to_push`, `push_failed`, and `ready`.
- Modify: `scripts/run_daily_job.py`
  - Call the diagnosis/freshness guard before scan and push, and persist partial push metadata (`expected_push_batches`, `actual_push_batches`).
- Modify: `tests/test_daily_job.py`
  - Lock in stale-data blocking, push partial failure, and skip/guard behavior.
- Modify: `app/web/presenters.py`
  - Attach diagnosis summary and operator actions to dashboard and `/ops` view models.
- Modify: `app/api/routes.py`
  - Extend `/api/health` with diagnosis summary fields and `/api/ops/runtime` with the full diagnosis object.
- Modify: `app/web/routes.py`
  - Ensure dashboard and `/ops` routes pass the enriched view models through unchanged.
- Modify: `app/templates/dashboard.html`
  - Render the one-line diagnosis card above the existing runtime overview.
- Modify: `app/templates/ops.html`
  - Render the full diagnosis panel with expected/latest trade dates, batch counts, and recommended action.
- Modify: `app/static/css/app.css`
  - Add diagnosis severity, blocking-stage, and freshness hint styling that matches the existing site language.
- Modify: `tests/test_api_routes.py`
  - Assert the new `/api/health` and `/api/ops/runtime` fields.
- Modify: `tests/test_web_routes.py`
  - Assert dashboard and `/ops` show the diagnosis label and recommended action.
- Optional Modify: `README.md`
  - If the new operator semantics need clarification, add a short “how stale-data blocking works” note instead of inventing a new runbook.

## Chunk 1: Diagnosis Core

### Task 1: Create the pure diagnosis engine

**Files:**
- Create: `engine/runtime_diagnosis.py`
- Create: `tests/test_runtime_diagnosis.py`
- Test: `tests/test_runtime_diagnosis.py`

- [ ] **Step 1: Write the failing diagnosis-state tests**

```python
from engine.runtime_diagnosis import build_runtime_diagnosis


def test_market_data_stale_blocks_pipeline():
    diagnosis = build_runtime_diagnosis(
        facts={
            "run_date": "20260316",
            "market_update_status": "updated",
            "scan_status": "",
            "push_status": "",
            "expected_trade_date": "20260316",
            "market_latest_trade_date": "20260313",
            "prepared_trade_date": "",
            "pushed_trade_date": "",
            "recommendation_count": 0,
            "expected_push_batches": 0,
            "actual_push_batches": 0,
            "recent_error": "",
        }
    )
    assert diagnosis["diagnosis_code"] == "market_data_stale"
    assert diagnosis["blocking_stage"] == "market_update"
    assert diagnosis["can_retry_scan"] is False


def test_no_signal_normal_is_not_treated_as_failure():
    diagnosis = build_runtime_diagnosis(
        facts={
            "run_date": "20260316",
            "market_update_status": "updated",
            "scan_status": "prepared",
            "push_status": "skipped",
            "expected_trade_date": "20260316",
            "market_latest_trade_date": "20260316",
            "prepared_trade_date": "20260316",
            "pushed_trade_date": "",
            "recommendation_count": 0,
            "expected_push_batches": 0,
            "actual_push_batches": 0,
            "recent_error": "",
        }
    )
    assert diagnosis["diagnosis_code"] == "no_signal_normal"
    assert diagnosis["severity"] == "info"
```

- [ ] **Step 2: Run the new diagnosis tests and confirm they fail**

Run: `python -m pytest tests/test_runtime_diagnosis.py -q`
Expected: FAIL with `ModuleNotFoundError`, missing helper, or incorrect diagnosis output.

- [ ] **Step 3: Write the minimal diagnosis implementation**

```python
def build_runtime_diagnosis(*, facts: dict[str, object]) -> dict[str, object]:
    if facts["market_update_status"] == "failed":
        return {
            "diagnosis_code": "update_failed",
            "diagnosis_label": "行情更新失败，今日流程已阻断",
            "severity": "error",
            "blocking_stage": "market_update",
            "recommended_action": "检查更新脚本、Token、网络后重新更新",
            "can_retry_update": True,
            "can_retry_scan": False,
            "can_retry_push": False,
            **facts,
        }

    if (
        facts["market_update_status"] == "updated"
        and facts["expected_trade_date"]
        and facts["market_latest_trade_date"] < facts["expected_trade_date"]
    ):
        return {
            "diagnosis_code": "market_data_stale",
            "diagnosis_label": "数据陈旧，今日推荐已阻断",
            "severity": "error",
            "blocking_stage": "market_update",
            "recommended_action": "先修复更新问题并重跑行情更新",
            "can_retry_update": True,
            "can_retry_scan": False,
            "can_retry_push": False,
            **facts,
        }

    # Continue with waiting_update / scan_failed / no_signal_normal /
    # ready_to_push / push_failed / ready in the same function.
```

- [ ] **Step 4: Add the remaining state cases in the same test file**

```python
@pytest.mark.parametrize(
    ("facts", "expected_code"),
    [
        (waiting_update_facts(), "waiting_update"),
        (update_failed_facts(), "update_failed"),
        (scan_failed_facts(), "scan_failed"),
        (ready_to_push_facts(), "ready_to_push"),
        (push_failed_facts(), "push_failed"),
        (ready_facts(), "ready"),
    ],
)
def test_runtime_diagnosis_codes(facts, expected_code):
    assert build_runtime_diagnosis(facts=facts)["diagnosis_code"] == expected_code
```

- [ ] **Step 5: Run the diagnosis tests until they pass**

Run: `python -m pytest tests/test_runtime_diagnosis.py -q`
Expected: PASS for all diagnosis permutations.

- [ ] **Step 6: Commit the diagnosis engine**

```bash
git add engine/runtime_diagnosis.py tests/test_runtime_diagnosis.py
git commit -m "feat: add runtime diagnosis engine"
```

### Task 2: Resolve trade-date freshness with confidence levels

**Files:**
- Modify: `engine/runtime_diagnosis.py`
- Modify: `tests/test_runtime_diagnosis.py`
- Test: `tests/test_runtime_diagnosis.py`

- [ ] **Step 1: Add failing tests for freshness confidence**

```python
def test_low_confidence_when_expected_trade_date_cannot_be_resolved(tmp_path):
    diagnosis = build_runtime_diagnosis(
        facts={
            "run_date": "20260316",
            "market_update_status": "updated",
            "scan_status": "",
            "push_status": "",
            "expected_trade_date": "",
            "market_latest_trade_date": "20260313",
            "prepared_trade_date": "",
            "pushed_trade_date": "",
            "recommendation_count": 0,
            "expected_push_batches": 0,
            "actual_push_batches": 0,
            "recent_error": "",
            "freshness_confidence": "low",
        }
    )
    assert diagnosis["freshness_confidence"] == "low"
    assert diagnosis["diagnosis_code"] != "market_data_stale"
```

- [ ] **Step 2: Run the focused tests and confirm failure**

Run: `python -m pytest tests/test_runtime_diagnosis.py -q`
Expected: FAIL because freshness confidence is missing or stale is over-reported.

- [ ] **Step 3: Add explicit freshness helpers**

```python
def resolve_expected_trade_date(...) -> tuple[str, str]:
    local_trade_date = _read_local_expected_trade_date(...)
    if local_trade_date:
        return local_trade_date, "high"

    tushare_trade_date = _read_tushare_expected_trade_date(...)
    if tushare_trade_date:
        return tushare_trade_date, "medium"

    return "", "low"
```

- [ ] **Step 4: Thread confidence into the diagnosis object**

```python
diagnosis["freshness_confidence"] = freshness_confidence
diagnosis["expected_trade_date"] = expected_trade_date
diagnosis["market_latest_trade_date"] = market_latest_trade_date
```

- [ ] **Step 5: Re-run diagnosis tests**

Run: `python -m pytest tests/test_runtime_diagnosis.py -q`
Expected: PASS with both stale and low-confidence cases covered.

- [ ] **Step 6: Commit the freshness-resolution work**

```bash
git add engine/runtime_diagnosis.py tests/test_runtime_diagnosis.py
git commit -m "feat: resolve runtime freshness confidence"
```

## Chunk 2: Pipeline Guardrails

### Task 3: Block stale data before scan and distinguish partial push outcomes

**Files:**
- Modify: `scripts/run_daily_job.py`
- Modify: `tests/test_daily_job.py`
- Test: `tests/test_daily_job.py`

- [ ] **Step 1: Add failing daily-job tests**

```python
def test_strategy_scan_stops_when_market_data_is_stale(app_env):
    run_market_update_job(run_date="20260316")

    result = run_strategy_scan_job(run_date="20260316")

    assert result["status"] == "failed"
    assert result["reason"] == "market_data_stale"
    assert result["merged_count"] == 0


def test_push_job_marks_partial_when_some_batches_fail(app_env, monkeypatch):
    monkeypatch.setattr("scripts.run_daily_job.render_text_batches", lambda rows: [["a"], ["b"], ["c"]])
    monkeypatch.setattr("scripts.run_daily_job.FeishuClient.send_batches", lambda self, batches: 1)

    result = run_push_job(run_date="20260316")

    assert result["status"] == "partial"
    assert result["expected_push_batches"] == 3
    assert result["actual_push_batches"] == 1
```

- [ ] **Step 2: Run the targeted job tests and confirm failure**

Run: `python -m pytest tests/test_daily_job.py -q`
Expected: FAIL because stale data still proceeds and push status still reports `pushed`.

- [ ] **Step 3: Add a reusable precondition guard in `scripts/run_daily_job.py`**

```python
def _guard_market_freshness(settings, *, run_date: str) -> dict[str, object] | None:
    diagnosis = load_runtime_diagnosis(
        app_db_path=settings.app_db_path,
        market_db_path=settings.market_db_path,
        run_date=run_date,
    )
    if diagnosis["diagnosis_code"] != "market_data_stale":
        return None
    return {
        "status": "failed",
        "run_date": run_date,
        "trade_date": diagnosis["market_latest_trade_date"],
        "raw_signal_count": 0,
        "merged_count": 0,
        "push_batches": 0,
        "reason": "market_data_stale",
        "message": diagnosis["diagnosis_label"],
        "expected_trade_date": diagnosis["expected_trade_date"],
        "actual_push_batches": 0,
        "expected_push_batches": 0,
        "data_mode": DATA_MODE,
    }
```

- [ ] **Step 4: Use that guard in both `run_strategy_scan_job` and `run_push_job`**

```python
guard = _guard_market_freshness(settings, run_date=effective_run_date)
if guard is not None:
    _save_job_state(
        settings.app_db_path,
        run_date=effective_run_date,
        job_name=JOB_STRATEGY_SCAN,
        status="failed",
        trade_date=str(guard.get("trade_date") or ""),
        message=str(guard["message"]),
        payload=guard,
    )
    return guard
```

- [ ] **Step 5: Record expected versus actual push batches**

```python
expected_push_batches = len(batches)
actual_push_batches = FeishuClient(...).send_batches(batches)
status = (
    "pushed"
    if actual_push_batches == expected_push_batches
    else "failed"
    if actual_push_batches == 0
    else "partial"
)
```

- [ ] **Step 6: Persist the partial/failed batch counts**

```python
result = {
    "status": status,
    "expected_push_batches": expected_push_batches,
    "actual_push_batches": actual_push_batches,
    ...
}
_save_job_state(..., status=status, payload=result)
```

- [ ] **Step 7: Re-run the focused daily-job tests**

Run: `python -m pytest tests/test_daily_job.py -q`
Expected: PASS with stale-data blocking and partial-push coverage.

- [ ] **Step 8: Commit the pipeline guardrails**

```bash
git add scripts/run_daily_job.py tests/test_daily_job.py
git commit -m "feat: block stale scans and track partial pushes"
```

## Chunk 3: API And Operator UI

### Task 4: Expose the diagnosis through presenters and API routes

**Files:**
- Modify: `app/web/presenters.py`
- Modify: `app/api/routes.py`
- Modify: `app/web/routes.py`
- Modify: `tests/test_api_routes.py`
- Test: `tests/test_api_routes.py`

- [ ] **Step 1: Add failing API tests for diagnosis fields**

```python
def test_health_exposes_diagnosis_summary(client):
    response = client.get("/api/health")
    data = response.json()

    assert "diagnosis_summary" in data
    assert "blocking_stage" in data
    assert "freshness_confidence" in data


def test_runtime_ops_returns_full_diagnosis(client):
    response = client.get("/api/ops/runtime")
    data = response.json()

    assert "diagnosis" in data
    assert data["diagnosis"]["diagnosis_code"]
```

- [ ] **Step 2: Run the API tests and confirm they fail**

Run: `python -m pytest tests/test_api_routes.py -q`
Expected: FAIL because the routes still return only the old runtime snapshot.

- [ ] **Step 3: Add diagnosis loading to the presenter layer**

```python
from engine.runtime_diagnosis import load_runtime_diagnosis


def build_runtime_snapshot(...):
    ...
    diagnosis = load_runtime_diagnosis(
        app_db_path=app_db_path,
        market_db_path=market_db_path,
        market_update_time=market_update_time,
        strategy_scan_time=strategy_scan_time,
        daily_push_time=daily_push_time,
    )
    snapshot["diagnosis"] = diagnosis
    return snapshot
```

- [ ] **Step 4: Extend `/api/health` with the summary fields**

```python
return {
    ...,
    "diagnosis_summary": runtime_snapshot["diagnosis"]["diagnosis_label"],
    "freshness_confidence": runtime_snapshot["diagnosis"]["freshness_confidence"],
    "expected_trade_date": runtime_snapshot["diagnosis"]["expected_trade_date"],
    "market_latest_trade_date": runtime_snapshot["diagnosis"]["market_latest_trade_date"],
    "blocking_stage": runtime_snapshot["diagnosis"]["blocking_stage"],
}
```

- [ ] **Step 5: Ensure `/api/ops/runtime` returns the full diagnosis object**

```python
def runtime_ops() -> dict[str, object]:
    return _build_runtime_snapshot(include_actions=True)
```

Expected result: payload includes `diagnosis`, `manual_actions`, and the old runtime facts together.

- [ ] **Step 6: Re-run the API tests**

Run: `python -m pytest tests/test_api_routes.py -q`
Expected: PASS with diagnosis fields present.

- [ ] **Step 7: Commit the API/presenter changes**

```bash
git add app/web/presenters.py app/api/routes.py app/web/routes.py tests/test_api_routes.py
git commit -m "feat: expose runtime diagnosis in api"
```

### Task 5: Render diagnosis cards in dashboard and `/ops`

**Files:**
- Modify: `app/templates/dashboard.html`
- Modify: `app/templates/ops.html`
- Modify: `app/static/css/app.css`
- Modify: `tests/test_web_routes.py`
- Optional Modify: `README.md`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Add failing web-route assertions**

```python
def test_dashboard_shows_runtime_diagnosis(client):
    response = client.get("/")
    assert "今日结果可用" in response.text or "数据陈旧，今日推荐已阻断" in response.text


def test_ops_page_shows_recommended_action(client):
    response = client.get("/ops")
    assert "建议动作" in response.text
    assert "阻塞阶段" in response.text
```

- [ ] **Step 2: Run the web-route tests and confirm they fail**

Run: `python -m pytest tests/test_web_routes.py -q`
Expected: FAIL because the templates do not yet render diagnosis content.

- [ ] **Step 3: Add the dashboard diagnosis card**

```html
<section class="diagnosis-card diagnosis-card--{{ runtime_summary.diagnosis.severity }}">
  <p class="diagnosis-card__eyebrow">今日诊断</p>
  <h2>{{ runtime_summary.diagnosis.diagnosis_label }}</h2>
  <p>{{ runtime_summary.diagnosis.recommended_action }}</p>
</section>
```

- [ ] **Step 4: Add the full `/ops` diagnosis panel**

```html
<section class="ops-diagnosis-panel">
  <dl>
    <div><dt>阻塞阶段</dt><dd>{{ runtime_snapshot.diagnosis.blocking_stage }}</dd></div>
    <div><dt>应有交易日</dt><dd>{{ runtime_snapshot.diagnosis.expected_trade_date or "-" }}</dd></div>
    <div><dt>行情库最新交易日</dt><dd>{{ runtime_snapshot.diagnosis.market_latest_trade_date or "-" }}</dd></div>
    <div><dt>应发 / 实发批次</dt><dd>{{ runtime_snapshot.diagnosis.expected_push_batches }} / {{ runtime_snapshot.diagnosis.actual_push_batches }}</dd></div>
  </dl>
</section>
```

- [ ] **Step 5: Add CSS for severity and freshness hints**

```css
.diagnosis-card--error {
  border-color: #d92d20;
  background: #fff1f0;
}

.diagnosis-card--warning {
  border-color: #dc6803;
  background: #fff7ed;
}
```

- [ ] **Step 6: If needed, add one short README note**

Add a short section explaining:
- stale market data blocks scan/push
- low-confidence freshness does not falsely claim “fresh”
- `/api/health` is the fastest machine-readable check

- [ ] **Step 7: Re-run the web-route tests**

Run: `python -m pytest tests/test_web_routes.py -q`
Expected: PASS with diagnosis content visible.

- [ ] **Step 8: Commit the operator UI changes**

```bash
git add app/templates/dashboard.html app/templates/ops.html app/static/css/app.css tests/test_web_routes.py README.md
git commit -m "feat: render runtime diagnosis in operator ui"
```

## Chunk 4: Regression And Closeout

### Task 6: Run full verification and sync planning artifacts

**Files:**
- Modify: `docs/implementation/checklist.md`
- Modify: `.codex/context/*` via settlement helpers
- Test: `tests/test_runtime_diagnosis.py`
- Test: `tests/test_daily_job.py`
- Test: `tests/test_api_routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Run the focused regression bundle**

Run: `python -m pytest tests/test_runtime_diagnosis.py tests/test_daily_job.py tests/test_api_routes.py tests/test_web_routes.py -q`
Expected: PASS for the feature slice.

- [ ] **Step 2: Run the full suite**

Run: `python -m pytest -q`
Expected: PASS with no new warnings or broken operator pages.

- [ ] **Step 3: Mark T-012 progress in the checklist with evidence**

Add the exact passing command output and the finished files to `docs/implementation/checklist.md` only after the code is verified.

- [ ] **Step 4: Refresh the project context snapshot**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py --root .`

Expected: refreshed `.codex/context/latest-snapshot.json` and rendered checklist/graph stay in sync.

- [ ] **Step 5: Refresh the active resume pack**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\resume_context_governor.py --root .`

Expected: `.codex/context/active-context.md` now points at the next task after T-012.

- [ ] **Step 6: Commit the verified feature**

```bash
git add .
git commit -m "feat: add runtime diagnosis and freshness blocking"
```

