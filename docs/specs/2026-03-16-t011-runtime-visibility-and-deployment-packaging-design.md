# T-011 Runtime Visibility And Deployment Packaging Design

## Goal

Make the standalone A-share recommendation app easier to operate day to day by exposing the daily runtime state directly in the web UI and by packaging the most common personal deployment tasks into project-local Windows scripts.

## Scope

This design adds operator-facing visibility and lightweight deployment helpers on top of the existing pipeline:

1. Keep the current daily runtime sequence unchanged:
   - `07:40` update the local market SQLite database from `Tushare API`
   - `07:50` scan the local market database and write recommendation results into the app SQLite database
   - `08:00` push only same-day prepared results from the app SQLite database to Feishu
2. Add a homepage runtime summary so the operator can see whether today's update, scan, and push steps completed successfully.
3. Add a dedicated operations page that shows richer runtime status, recent failures, and manual job triggers.
4. Add project-local Windows helper scripts for bootstrap, startup, health checks, and deployment-bundle export.

This design does not change the top-10 strategy catalog, signal scoring rules, lifecycle logic, ranking rules, or Feishu message content itself.

## Decisions

### Homepage Summary First, Detailed Operations Second

The homepage remains the main entry point for daily use, so it gains a compact "today runtime summary" block above the recommendation cards.

The summary focuses on the operator questions that matter every morning:

- did `07:40` market update succeed
- did `07:50` strategy scan produce today's recommendation set
- did `08:00` Feishu push run successfully
- what is the latest trade date
- how many recommendations were generated today
- whether any recent runtime error needs attention

Detailed diagnostic fields stay out of the homepage and move to a dedicated operations page so the main dashboard stays readable.

### Dedicated Operations Page With Lightweight Actions

The app adds a separate operations page intended for personal single-user operation on a local machine or a personal host.

This page contains four sections:

1. Runtime overview
   - service health
   - schedule times
   - next planned execution times
   - data mode
   - data-source description
2. Today's job states
   - `market_data_update`
   - `daily_strategy_scan`
   - `daily_recommendation_push`
   - each row shows `status`, `run_date`, `trade_date`, `message`, and `updated_at`
3. Data and output snapshot
   - market DB path and existence
   - app DB path and existence
   - latest trade date
   - today's recommendation count
   - today's push batch count
   - latest review-backfill status when available
4. Manual operator actions
   - market update
   - strategy scan
   - push today's prepared results
   - backfill reviews

The operations page is intentionally a "lightweight control console" instead of a full admin system. It supports the most common repair flow without introducing configuration editing, multi-user auth, or remote cluster concerns.

### Human-Readable Runtime Status Mapping

Internal job states should remain machine-friendly in storage and APIs, but the web layer must render them in plain language.

Suggested mappings:

- `updated` -> `已更新`
- `prepared` -> `已生成待推送结果`
- `pushed` -> `已推送到飞书`
- `failed` -> `失败`
- `skipped` -> `已跳过`
- unknown or missing -> `暂无记录`

Messages shown on the homepage should be short and action-oriented. Detailed raw messages remain available on the operations page.

### Reuse Existing Job Entrypoints

Manual actions must not fork new business logic. The app should reuse the existing callable entrypoints:

- `run_market_update_job()`
- `run_strategy_scan_job()`
- `run_push_job()`
- `backfill_reviews()`

This keeps daily scheduled runs and manual runs aligned and reduces drift between CLI, scheduler, and web behavior.

### Add A Focused Runtime View-Model Layer

The current web routes already perform SQLite reads inline for dashboard, history, and review pages. T-011 should avoid pushing more SQL formatting directly into templates or route handlers.

Add a focused presenter or service layer for runtime visibility that:

- reads the latest rows from `daily_job_states`
- computes today's aggregate output counts
- translates raw statuses into human-readable labels
- packages data for both the homepage summary and the operations page

This keeps route files small and makes API plus HTML responses easier to test.

### Add A Dedicated Runtime Operations API

The current `/api/health` route already exposes base settings, schedule, and data-source information. T-011 extends the API layer in two ways:

1. Enrich `/api/health` with a compact summary payload used by health checks and simple external diagnostics.
2. Add a dedicated runtime operations API such as `/api/ops/runtime` that returns:
   - runtime overview
   - today's job states
   - output counts
   - recent error summary
   - database paths and existence flags

Manual actions should also receive dedicated endpoints instead of one catch-all route:

- `POST /api/jobs/market-update`
- `POST /api/jobs/strategy-scan`
- `POST /api/jobs/push`
- `POST /api/jobs/backfill-reviews`

Each endpoint should return a clear success or failure payload describing what was attempted and what happened.

### Lightweight Packaging Stays Project-Local

Because the user wants easy cross-machine deployment for personal use, the project should not add Docker, Windows services, or external packaging systems in this task.

Instead, T-011 adds project-local Windows helper scripts under a dedicated folder such as `scripts/windows/`:

- `bootstrap.bat`
- `run-web.bat`
- `install-startup-task.bat`
- `health-check.bat`
- `export-deploy-bundle.bat`

The target workflow stays intentionally simple:

1. migrate the project or export a deployment bundle
2. configure `.env`
3. run bootstrap
4. install startup task
5. verify via homepage and operations page

### Single Always-On Process Remains The Deployment Model

This task keeps the recommended deployment shape introduced in T-009 and T-010:

- one always-on `python scripts/run_web.py` process
- internal `APScheduler` handles `07:40 -> 07:50 -> 08:00`
- manual catch-up remains `python scripts/run_daily_job.py`
- review backfill remains `python scripts/backfill_reviews.py`

The new packaging work is therefore documentation-plus-script convenience, not a runtime architecture change.

## File Impact

### Web And API

- `app/web/routes.py`
  - add homepage runtime-summary data loading
  - add operations page route
- `app/api/routes.py`
  - extend `/api/health`
  - add runtime summary endpoint
  - add separate manual action endpoints
- `app/web/presenters.py`
  - add runtime-summary and operations-page view builders
- `app/templates/dashboard.html`
  - render the new runtime summary block
- `app/templates/ops.html`
  - new operations page template
- `app/static/css/app.css`
  - add styling for runtime status panels, badges, and operations layout

### Runtime And Persistence Reads

- `app/db/models.py`
  - reuse `daily_job_states`; no schema change is required unless missing fields are discovered during implementation
- optionally add a small runtime read helper if presenter logic needs a cleaner SQLite boundary

### Scripts And Packaging

- `scripts/windows/bootstrap.bat`
  - install dependencies and initialize the project environment
- `scripts/windows/run-web.bat`
  - start the web app from the correct project root
- `scripts/windows/install-startup-task.bat`
  - install or refresh one startup task that runs `scripts/run_web.py`
- `scripts/windows/health-check.bat`
  - call the local health endpoint or a small Python helper to print runtime state
- `scripts/windows/export-deploy-bundle.bat`
  - copy required files into a deployment bundle directory with optional database inclusion
- `README.md`
  - document the new scripts and operations page
- `docs/runbooks/2026-03-16-cross-machine-deployment-and-operations.md`
  - align operational guidance with the new scripts and UI

### Tests

- `tests/test_api_routes.py`
  - cover new health payload fields
  - cover the runtime operations endpoint
  - cover manual action endpoints
- `tests/test_web_routes.py`
  - cover dashboard runtime summary rendering
  - cover operations page rendering
- `tests/test_bootstrap_project.py`
  - extend coverage only if helper scripts depend on generated files or paths
- add focused script tests if script rendering or export logic is implemented via Python helpers

## Risks And Mitigations

### Risk: homepage becomes cluttered

Mitigation:

- keep the homepage summary compact
- place only morning-critical signals on the homepage
- move raw diagnostics and manual actions to the operations page

### Risk: manual push duplicates or sends stale data

Mitigation:

- continue reusing `run_push_job()`
- preserve the existing same-day prepared-result guard
- expose the returned message clearly when the push is skipped

### Risk: route files grow too large

Mitigation:

- move runtime formatting and aggregation into presenters or small helpers
- avoid embedding new SQL transformation logic directly in templates

### Risk: Windows helper scripts drift from Python settings

Mitigation:

- keep scripts thin and project-local
- delegate actual runtime behavior to existing Python entrypoints
- document the scripts in README and runbook together

### Risk: local operations endpoints are triggered accidentally

Mitigation:

- keep the app targeted at personal deployment and local or private-host usage
- use explicit POST endpoints for actions
- return confirmation-style messages in the UI after each action

## Testing Strategy

1. Add failing API tests for the runtime summary payload and new manual action endpoints.
2. Add failing web-route tests for the homepage runtime summary and operations page rendering.
3. Implement the minimum presenter, route, template, and helper changes to pass those tests.
4. Verify manual action endpoints reuse the same underlying job functions already used by the scheduler and CLI flow.
5. Run the full `python -m pytest -q` suite.

## Expected Outcome

After T-011:

- the operator can open the homepage and immediately know whether today's update, scan, and push succeeded
- a dedicated operations page shows recent runtime state, errors, paths, and outputs without manually querying SQLite
- common recovery tasks can be triggered from the UI
- cross-machine setup is easier because the project ships with a small set of ready-to-use Windows scripts
- the underlying recommendation pipeline, data source split, and single-process scheduling model remain unchanged
