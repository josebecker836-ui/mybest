# T-011 Runtime Visibility And Deployment Packaging Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add homepage runtime visibility, a dedicated operations console, reusable manual runtime actions, and project-local Windows deployment helpers without changing the existing `07:40 -> 07:50 -> 08:00` pipeline.

**Architecture:** Keep the current FastAPI + SQLite + APScheduler architecture intact, and layer T-011 on top through a small runtime presenter/read-model plus thin API and HTML routes. Reuse `run_market_update_job()`, `run_strategy_scan_job()`, `run_push_job()`, and `backfill_reviews()` directly so scheduled and manual execution stay aligned, while Windows packaging stays project-local under `scripts/windows/`.

**Tech Stack:** Python 3.11, FastAPI, Jinja2, SQLite, APScheduler, pytest, Windows batch scripts

---

**Reference spec:** `docs/specs/2026-03-16-t011-runtime-visibility-and-deployment-packaging-design.md`

**Current task anchor:** `docs/implementation/checklist.md#t-011`

**Execution notes:**
- Follow TDD strictly. Every behavior change starts with a failing test.
- Do not change the schedule model or recommendation logic in this task.
- Reuse existing job entrypoints instead of adding parallel runtime paths.
- Prefer presenter helpers over adding more inline SQL formatting to route handlers.

## File Map

- Modify: `app/api/routes.py`
  - extend `/api/health`, add runtime summary endpoint, and add manual job endpoints
- Modify: `app/web/routes.py`
  - load homepage runtime summary and add `/ops`
- Modify: `app/web/presenters.py`
  - add runtime status label mapping, homepage summary builder, operations page builder, and reusable runtime data reads
- Modify: `app/templates/dashboard.html`
  - render compact runtime summary block on the homepage
- Create: `app/templates/ops.html`
  - render operations overview, today's job states, output snapshot, and manual actions
- Modify: `app/static/css/app.css`
  - add runtime cards, status badges, operations tables, and manual-action feedback styling
- Create: `scripts/windows/bootstrap.bat`
  - install dependencies, initialize env, and bootstrap the local project copy
- Create: `scripts/windows/run-web.bat`
  - launch the always-on web process from the project root
- Create: `scripts/windows/install-startup-task.bat`
  - install or refresh the single Windows startup task for `scripts/run_web.py`
- Create: `scripts/windows/health-check.bat`
  - query `/api/health` or `/api/ops/runtime` and print human-readable runtime status
- Create: `scripts/windows/export-deploy-bundle.bat`
  - copy the minimum project assets needed for cross-machine deployment
- Modify: `README.md`
  - document the new operations page, runtime APIs, and Windows helper scripts
- Modify: `docs/runbooks/2026-03-16-cross-machine-deployment-and-operations.md`
  - align the runbook with the new UI visibility and packaging helpers
- Modify: `tests/test_api_routes.py`
  - add failing tests for runtime summary payloads and manual action endpoints
- Modify: `tests/test_web_routes.py`
  - add failing tests for dashboard runtime summary rendering and operations page rendering

## Chunk 1: Runtime Visibility Tests First

### Task 1: Add API tests for runtime health summary

**Files:**
- Modify: `tests/test_api_routes.py`
- Test: `tests/test_api_routes.py`

- [ ] **Step 1: Write the failing health-summary test**

Add a test that seeds both DB files and asserts `GET /api/health` now includes compact runtime summary fields such as:

- `latest_trade_date`
- `today_recommendation_count`
- `today_push_batch_count`
- `recent_error`
- `job_states`

- [ ] **Step 2: Run the focused test to verify it fails**

Run: `python -m pytest -q tests/test_api_routes.py -k health_summary`
Expected: FAIL because the new summary payload is not exposed yet.

### Task 2: Add API tests for dedicated runtime operations endpoint

**Files:**
- Modify: `tests/test_api_routes.py`
- Test: `tests/test_api_routes.py`

- [ ] **Step 1: Write the failing runtime endpoint test**

Add a test that seeds `daily_job_states`, `daily_merged_recommendations`, and `push_batches`, then asserts `GET /api/ops/runtime` returns:

- `overview`
- `today_jobs`
- `outputs`
- `paths`
- `recent_error`

- [ ] **Step 2: Run the focused test to verify it fails**

Run: `python -m pytest -q tests/test_api_routes.py -k ops_runtime`
Expected: FAIL because `/api/ops/runtime` does not exist yet.

### Task 3: Add API tests for manual runtime actions

**Files:**
- Modify: `tests/test_api_routes.py`
- Test: `tests/test_api_routes.py`

- [ ] **Step 1: Write the failing manual-action tests**

Add endpoint tests for:

- `POST /api/jobs/market-update`
- `POST /api/jobs/strategy-scan`
- `POST /api/jobs/push`
- `POST /api/jobs/backfill-reviews`

Assert each route:

- calls the correct underlying function
- returns `action`, `status`, and the original job result payload

- [ ] **Step 2: Run the focused tests to verify they fail**

Run: `python -m pytest -q tests/test_api_routes.py -k "market_update or strategy_scan or push_endpoint or backfill_endpoint"`
Expected: FAIL because the dedicated endpoints and response wrapper do not exist yet.

### Task 4: Add web tests for homepage runtime summary and operations page

**Files:**
- Modify: `tests/test_web_routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Write the failing dashboard runtime-summary test**

Add a test that seeds recommendation rows and job-state rows, then asserts `/` renders:

- `今日运行概览`
- `行情更新`
- `策略扫描`
- `飞书推送`
- today's recommendation count

- [ ] **Step 2: Write the failing operations-page test**

Add a test that asserts `/ops` renders:

- `运行控制台`
- `今日任务状态`
- `数据与产出快照`
- `手动操作`

- [ ] **Step 3: Run the focused web tests to verify they fail**

Run: `python -m pytest -q tests/test_web_routes.py -k "runtime_summary or operations_page"`
Expected: FAIL because the dashboard and operations page do not render these sections yet.

## Chunk 2: Presenter And Route Implementation

### Task 5: Build runtime presenter helpers

**Files:**
- Modify: `app/web/presenters.py`
- Test: `tests/test_api_routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Add runtime status label helpers**

Implement a small mapping helper that turns storage statuses into human-readable labels:

- `updated -> 已更新`
- `prepared -> 已生成待推送结果`
- `pushed -> 已推送到飞书`
- `failed -> 失败`
- `skipped -> 已跳过`
- missing -> `暂无记录`

- [ ] **Step 2: Add runtime read helpers**

Implement read-model helpers that can:

- load the latest `daily_job_states` for today
- load the latest trade date
- count today's merged recommendations
- count today's push batches
- detect the latest recent failure message
- return database paths and existence flags from settings

- [ ] **Step 3: Add homepage summary builder**

Return one compact structure for dashboard use, including:

- `cards`
- `latest_trade_date`
- `today_recommendation_count`
- `recent_error`

- [ ] **Step 4: Add operations view builder**

Return one richer structure for `/ops`, including:

- runtime overview
- today's job rows
- output counts
- database path snapshot
- review-backfill visibility if available

- [ ] **Step 5: Re-run focused API and web tests**

Run:
- `python -m pytest -q tests/test_api_routes.py -k "health_summary or ops_runtime"`
- `python -m pytest -q tests/test_web_routes.py -k "runtime_summary or operations_page"`
Expected: still FAIL, but now closer to green because routes/templates are not wired yet.

### Task 6: Wire the API layer to the runtime presenter and job entrypoints

**Files:**
- Modify: `app/api/routes.py`
- Test: `tests/test_api_routes.py`

- [ ] **Step 1: Extend `/api/health`**

Add the compact runtime summary fields needed by health checks while preserving existing payload keys.

- [ ] **Step 2: Add `GET /api/ops/runtime`**

Return the richer presenter payload for operator diagnostics.

- [ ] **Step 3: Add manual job endpoints**

Implement:

- `POST /api/jobs/market-update`
- `POST /api/jobs/strategy-scan`
- `POST /api/jobs/push`

Each route should call the matching job function directly and return a wrapper such as:

```json
{
  "action": "market_update",
  "status": "ok",
  "result": {
    "status": "updated"
  }
}
```

- [ ] **Step 4: Normalize backfill response shape**

Keep `POST /api/jobs/backfill-reviews`, but wrap its response so manual action responses share one operator-facing structure.

- [ ] **Step 5: Re-run the focused API tests**

Run: `python -m pytest -q tests/test_api_routes.py`
Expected: PASS

### Task 7: Wire the web layer to the runtime presenter

**Files:**
- Modify: `app/web/routes.py`
- Modify: `app/templates/dashboard.html`
- Create: `app/templates/ops.html`
- Modify: `app/static/css/app.css`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Load runtime summary on `/`**

Pass a compact runtime summary object to `dashboard.html` together with latest recommendations.

- [ ] **Step 2: Add `/ops` route**

Render the operations view-model from the presenter into a dedicated template.

- [ ] **Step 3: Update dashboard template**

Add a compact section above the recommendation list for:

- today's runtime cards
- latest trade date
- today's recommendation count
- recent error warning when present

- [ ] **Step 4: Create operations template**

Render:

- runtime overview
- today's job-state table
- data/output snapshot
- manual operation buttons or endpoint references

- [ ] **Step 5: Extend CSS**

Add styling for:

- status badges
- summary cards
- warning panels
- operations layout
- action/result blocks

- [ ] **Step 6: Re-run the focused web tests**

Run: `python -m pytest -q tests/test_web_routes.py`
Expected: PASS

## Chunk 3: Deployment Packaging Helpers

### Task 8: Add project-local Windows helper scripts

**Files:**
- Create: `scripts/windows/bootstrap.bat`
- Create: `scripts/windows/run-web.bat`
- Create: `scripts/windows/install-startup-task.bat`
- Create: `scripts/windows/health-check.bat`
- Create: `scripts/windows/export-deploy-bundle.bat`

- [ ] **Step 1: Create `bootstrap.bat`**

It should:

- switch to the project root
- install the package with `python -m pip install -e .`
- copy `.env.example` to `.env` when missing
- print the next required manual steps

- [ ] **Step 2: Create `run-web.bat`**

It should launch `python scripts\\run_web.py` from the project root.

- [ ] **Step 3: Create `install-startup-task.bat`**

It should register one Windows startup task that runs `scripts\\windows\\run-web.bat`.

- [ ] **Step 4: Create `health-check.bat`**

It should query local runtime health and print key fields in readable form.

- [ ] **Step 5: Create `export-deploy-bundle.bat`**

It should copy:

- project code
- `.env.example`
- optionally `.env`
- `data/market/`
- `data/app/`

into a timestamped deployment bundle directory.

### Task 9: Document the new operator path

**Files:**
- Modify: `README.md`
- Modify: `docs/runbooks/2026-03-16-cross-machine-deployment-and-operations.md`

- [ ] **Step 1: Update README**

Document:

- `/ops`
- new runtime APIs
- Windows helper scripts
- recommended single-process deployment flow

- [ ] **Step 2: Update the runbook**

Replace the handwritten scheduler-only guidance with a clearer operator workflow based on:

- web homepage runtime summary
- `/ops`
- `scripts/windows/*.bat`
- one always-on `run_web.py` process

- [ ] **Step 3: Sanity-check commands**

Make sure every documented command exists in the repo after the new scripts are added.

## Chunk 4: Verification And Context Sync

### Task 10: Run verification and settle project state

**Files:**
- Modify: `.codex/context/*` via context-governor scripts after verification
- Modify: `docs/implementation/checklist.md` only if progress sync updates evidence

- [ ] **Step 1: Run focused verification**

Run:
- `python -m pytest -q tests/test_api_routes.py`
- `python -m pytest -q tests/test_web_routes.py`
Expected: PASS

- [ ] **Step 2: Run full verification**

Run: `python -m pytest -q`
Expected: PASS with the updated total test count.

- [ ] **Step 3: Sync T-011 progress**

Run the context-governor progress helper only after code and tests provide evidence:

`python scripts/sync_progress_context_governor.py --root . --task T-011 --status done --evidence t011-runtime-visibility-packaging`

- [ ] **Step 4: Refresh closeout context**

Run:

- `python scripts/closeout_context_governor.py --root .`
- `python scripts/resume_context_governor.py --root .`

- [ ] **Step 5: Commit**

```bash
git add app/api/routes.py app/web/routes.py app/web/presenters.py app/templates/dashboard.html app/templates/ops.html app/static/css/app.css scripts/windows README.md docs/runbooks/2026-03-16-cross-machine-deployment-and-operations.md tests/test_api_routes.py tests/test_web_routes.py .codex/context docs/implementation/checklist.md
git commit -m "feat: add runtime visibility and deployment packaging"
```

## Execution Handoff

Plan complete and saved to `docs/plans/2026-03-16-t011-runtime-visibility-and-deployment-packaging.md`. Proceed with implementation in the current session using `executing-plans`.
