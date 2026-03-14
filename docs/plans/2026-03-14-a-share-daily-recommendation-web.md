# A-Share Daily Recommendation Web Tool Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a standalone single-user Web application that runs the retained top 10 A-share strategies every morning at 08:00, merges them into one final action per stock, pushes detailed Feishu recommendations, and tracks recommendation performance and closed-trade reviews.

**Architecture:** Create a new self-contained project under `D:\APP\G\a_share_daily_recommendation_web` using a single FastAPI service. Keep market data in a copied SQLite market database, store product/business state in a separate SQLite app database, and run scheduled jobs inside the same service with APScheduler. Use server-rendered pages plus lightweight HTMX/Alpine.js interactions and ECharts visualizations so deployment stays simple on any replacement machine.

**Tech Stack:** Python 3.11, FastAPI, Jinja2, HTMX, Alpine.js, ECharts, APScheduler, SQLite, SQLAlchemy, pytest, Uvicorn

---

**Reference spec:** `D:\APP\G\docs\superpowers\specs\2026-03-14-a-share-daily-recommendation-web-design.md`

**Project root assumption:** `D:\APP\G\a_share_daily_recommendation_web`

**Notes before implementation:**
- The current `D:\APP\G` workspace is not a git repository. If version control is desired for the new standalone project, initialize git inside the new project root before using commit steps.
- The copied data-update script and copied market database are first-class inputs. Do not keep runtime dependencies on `D:\APP\D\...` after bootstrap is complete.
- Follow TDD for behavior changes and new functionality. Every task below starts with a failing test.

## File Structure Map

**Project root**
- Create: `D:\APP\G\a_share_daily_recommendation_web\pyproject.toml`
  - Python package metadata and dependencies.
- Create: `D:\APP\G\a_share_daily_recommendation_web\README.md`
  - Operator-focused setup and deployment guide.
- Create: `D:\APP\G\a_share_daily_recommendation_web\.env.example`
  - Runtime configuration template.

**Application entrypoints**
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\main.py`
  - FastAPI app factory, router registration, scheduler startup.
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\web\routes.py`
  - HTML pages: dashboard, stock detail, history, closed reviews.
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\api\routes.py`
  - Operational endpoints for health, rerun, and backfill.
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\templates\base.html`
  - Shared page shell.
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\templates\dashboard.html`
  - Daily overview page.
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\templates\stock_detail.html`
  - Per-stock reasoning page.
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\templates\history.html`
  - Historical recommendation page.
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\templates\reviews.html`
  - Closed recommendation review page.
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\static\js\charts.js`
  - ECharts helpers.
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\static\css\app.css`
  - Intentional dashboard styling.

**Configuration**
- Create: `D:\APP\G\a_share_daily_recommendation_web\config\settings.py`
  - App settings model and environment loading.
- Create: `D:\APP\G\a_share_daily_recommendation_web\config\strategy_catalog.json`
  - Top 10 production strategies, descriptions, weights, enable flags.

**Data and persistence**
- Create: `D:\APP\G\a_share_daily_recommendation_web\data\market\local_stock_data.db`
  - Copied market database from `D:\APP\D\local_stock_data.db`.
- Create: `D:\APP\G\a_share_daily_recommendation_web\data\app\app_state.db`
  - Business/application SQLite database.
- Create: `D:\APP\G\a_share_daily_recommendation_web\storage\charts\`
  - Generated chart payloads and chart snapshots.
- Create: `D:\APP\G\a_share_daily_recommendation_web\storage\reports\`
  - Generated daily artifacts and exports.

**Bootstrap and maintenance scripts**
- Create: `D:\APP\G\a_share_daily_recommendation_web\scripts\bootstrap_project.py`
  - Copy update script/database, initialize folders, seed app database.
- Create: `D:\APP\G\a_share_daily_recommendation_web\scripts\run_daily_job.py`
  - One-shot manual daily run entrypoint.
- Create: `D:\APP\G\a_share_daily_recommendation_web\scripts\run_web.py`
  - Local Uvicorn launcher.
- Create: `D:\APP\G\a_share_daily_recommendation_web\scripts\backfill_reviews.py`
  - Recompute lifecycle snapshots and reviews.

**Legacy asset adapters**
- Create: `D:\APP\G\a_share_daily_recommendation_web\integrations\market_data\copied_update_data.py`
  - Copied version of `update_data_60days.py`.
- Create: `D:\APP\G\a_share_daily_recommendation_web\integrations\market_data\update_adapter.py`
  - App-facing wrapper around the copied update script.
- Create: `D:\APP\G\a_share_daily_recommendation_web\integrations\feishu\client.py`
  - Adapted Feishu sender based on `feishu_pusher.py`.
- Create: `D:\APP\G\a_share_daily_recommendation_web\integrations\feishu\formatter.py`
  - Detailed multi-batch message formatter.

**Domain/engine**
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\strategy_registry.py`
  - Load top 10 strategies from config and expose descriptions.
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\signal_runner.py`
  - Execute each strategy daily and persist raw signals.
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\action_merger.py`
  - Merge multi-strategy outputs into one final stock action.
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\priority_ranking.py`
  - Sort merged recommendations for push/display.
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\lifecycle.py`
  - Internal recommendation position state machine.
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\performance.py`
  - 1d/3d/5d/10d/20d snapshots, max run-up, max drawdown.
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\review_writer.py`
  - Closed recommendation summaries.
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\charts.py`
  - Build chart payloads for the UI.

**Database layer**
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\db\base.py`
  - SQLAlchemy base and session helpers.
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\db\models.py`
  - `strategy_registry`, `daily_strategy_signals`, `daily_merged_recommendations`, `push_batches`, `push_items`, `recommendation_positions`, `recommendation_performance_snapshots`, `recommendation_reviews`.
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\db\init_db.py`
  - Schema creation and seed logic.

**Tests**
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\conftest.py`
  - Shared fixtures for temp project root, temp DBs, and fake Feishu sender.
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\test_bootstrap_project.py`
  - Bootstrap asset copy and initialization tests.
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\test_strategy_registry.py`
  - Strategy catalog loading tests.
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\test_action_merger.py`
  - Merge-rule tests.
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\test_lifecycle.py`
  - Internal recommendation position lifecycle tests.
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\test_performance.py`
  - Snapshot return and drawdown tests.
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\test_feishu_formatter.py`
  - 5-item batch splitting and content tests.
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\test_daily_job.py`
  - End-to-end daily run tests with fakes.
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\test_web_routes.py`
  - Dashboard and detail page route tests.

## Chunk 1: Project Bootstrap and Asset Intake

### Task 1: Create the standalone project scaffold

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\pyproject.toml`
- Create: `D:\APP\G\a_share_daily_recommendation_web\README.md`
- Create: `D:\APP\G\a_share_daily_recommendation_web\.env.example`
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\test_bootstrap_project.py`

- [ ] **Step 1: Write the failing bootstrap test**

```python
def test_bootstrap_creates_expected_directories(tmp_path):
    project_root = tmp_path / "a_share_daily_recommendation_web"
    bootstrap_project(project_root=project_root)
    assert (project_root / "data" / "market").exists()
    assert (project_root / "data" / "app").exists()
    assert (project_root / "storage" / "charts").exists()
    assert (project_root / "scripts").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_bootstrap_project.py::test_bootstrap_creates_expected_directories -q`
Expected: FAIL because `bootstrap_project` or the project files do not exist yet.

- [ ] **Step 3: Create the minimal scaffold and dependency manifest**

```toml
[project]
name = "a-share-daily-recommendation-web"
version = "0.1.0"
dependencies = [
  "fastapi",
  "uvicorn",
  "jinja2",
  "sqlalchemy",
  "apscheduler",
  "pydantic",
  "python-dotenv",
  "pandas",
]
```

- [ ] **Step 4: Run the test again**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_bootstrap_project.py::test_bootstrap_creates_expected_directories -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add pyproject.toml README.md .env.example tests\test_bootstrap_project.py`
Expected: Files staged if git is initialized in the new project root.

### Task 2: Copy the market database and update script into the new project

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\scripts\bootstrap_project.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\integrations\market_data\copied_update_data.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\test_bootstrap_project.py`

- [ ] **Step 1: Write the failing asset copy test**

```python
def test_bootstrap_copies_update_script_and_market_db(tmp_path):
    project_root = tmp_path / "a_share_daily_recommendation_web"
    bootstrap_project(project_root=project_root)
    assert (project_root / "integrations" / "market_data" / "copied_update_data.py").exists()
    assert (project_root / "data" / "market" / "local_stock_data.db").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_bootstrap_project.py::test_bootstrap_copies_update_script_and_market_db -q`
Expected: FAIL because the copy logic is not implemented yet.

- [ ] **Step 3: Implement the bootstrap copy logic**

```python
shutil.copy2(r"D:\APP\D\update_data_60days.py", copied_script_path)
shutil.copy2(r"D:\APP\D\local_stock_data.db", copied_db_path)
```

- [ ] **Step 4: Run the test again**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_bootstrap_project.py::test_bootstrap_copies_update_script_and_market_db -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add scripts\bootstrap_project.py integrations\market_data\copied_update_data.py tests\test_bootstrap_project.py`
Expected: Files staged if git is initialized.

## Chunk 2: Configuration and Persistence

### Task 3: Define settings and strategy catalog loading

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\config\settings.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\config\strategy_catalog.json`
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\strategy_registry.py`
- Test: `D:\APP\G\a_share_daily_recommendation_web\tests\test_strategy_registry.py`

- [ ] **Step 1: Write the failing catalog test**

```python
def test_strategy_registry_loads_top_ten_strategies():
    registry = StrategyRegistry.load_from_file("config/strategy_catalog.json")
    assert len(registry.enabled()) == 10
    assert registry.enabled()[0].strategy_id
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_strategy_registry.py::test_strategy_registry_loads_top_ten_strategies -q`
Expected: FAIL because registry/config files do not exist.

- [ ] **Step 3: Add the strategy catalog and settings model**

```json
[
  {
    "strategy_id": "buy_week_month_default__sell_close_atr",
    "strategy_name": "Monthly rhythm + ATR profit protection",
    "enabled": true,
    "priority_weight": 1.0
  }
]
```

- [ ] **Step 4: Run the test again**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_strategy_registry.py::test_strategy_registry_loads_top_ten_strategies -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add config\settings.py config\strategy_catalog.json engine\strategy_registry.py tests\test_strategy_registry.py`
Expected: Files staged if git is initialized.

### Task 4: Create the app database schema

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\db\base.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\db\models.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\db\init_db.py`
- Test: `D:\APP\G\a_share_daily_recommendation_web\tests\test_bootstrap_project.py`

- [ ] **Step 1: Write the failing schema test**

```python
def test_init_db_creates_business_tables(tmp_path):
    db_path = tmp_path / "app_state.db"
    init_db(db_path)
    names = sorted(read_table_names(db_path))
    assert "daily_merged_recommendations" in names
    assert "recommendation_reviews" in names
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_bootstrap_project.py::test_init_db_creates_business_tables -q`
Expected: FAIL because DB initialization is not implemented yet.

- [ ] **Step 3: Implement the schema**

```python
class RecommendationPosition(Base):
    __tablename__ = "recommendation_positions"
    id = mapped_column(Integer, primary_key=True)
    stock_code = mapped_column(String, index=True)
    open_trade_date = mapped_column(String)
    current_status = mapped_column(String)
    is_closed = mapped_column(Boolean, default=False)
```

- [ ] **Step 4: Run the test again**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_bootstrap_project.py::test_init_db_creates_business_tables -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add app\db\base.py app\db\models.py app\db\init_db.py tests\test_bootstrap_project.py`
Expected: Files staged if git is initialized.

## Chunk 3: Strategy Execution, Merge, and Tracking

### Task 5: Implement raw strategy signal execution

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\signal_runner.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\tests\test_daily_job.py`

- [ ] **Step 1: Write the failing signal runner test**

```python
def test_signal_runner_persists_one_row_per_strategy_signal(fake_market_db, fake_app_db):
    rows = run_daily_strategy_scan(trade_date="20260313")
    assert rows
    assert all("strategy_id" in row for row in rows)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_daily_job.py::test_signal_runner_persists_one_row_per_strategy_signal -q`
Expected: FAIL because the runner is not implemented.

- [ ] **Step 3: Implement the runner using the retained top 10 strategies**

```python
for strategy in registry.enabled():
    signal = strategy.execute(stock_code, trade_date, market_conn)
    save_raw_signal(signal)
```

- [ ] **Step 4: Run the test again**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_daily_job.py::test_signal_runner_persists_one_row_per_strategy_signal -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add engine\signal_runner.py tests\test_daily_job.py`
Expected: Files staged if git is initialized.

### Task 6: Implement merge rules for final action selection

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\action_merger.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\priority_ranking.py`
- Test: `D:\APP\G\a_share_daily_recommendation_web\tests\test_action_merger.py`

- [ ] **Step 1: Write the failing merge-rule test**

```python
def test_merge_prefers_risk_reduction_and_higher_trigger_count():
    signals = [
        RawSignal(stock_code="600000", strategy_id="s1", raw_action="buy", reason_score=80),
        RawSignal(stock_code="600000", strategy_id="s2", raw_action="sell", reason_score=65),
    ]
    merged = merge_signals(signals)
    assert merged.final_action == "卖出"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_action_merger.py::test_merge_prefers_risk_reduction_and_higher_trigger_count -q`
Expected: FAIL because merge logic is not implemented.

- [ ] **Step 3: Implement the merge rule engine**

```python
ACTION_PRIORITY = {"卖出": 6, "减仓": 5, "加仓": 4, "买入": 3, "持有": 2, "观察": 1}
```

- [ ] **Step 4: Run the test again**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_action_merger.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add engine\action_merger.py engine\priority_ranking.py tests\test_action_merger.py`
Expected: Files staged if git is initialized.

### Task 7: Implement internal recommendation lifecycle and performance snapshots

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\lifecycle.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\performance.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\review_writer.py`
- Test: `D:\APP\G\a_share_daily_recommendation_web\tests\test_lifecycle.py`
- Test: `D:\APP\G\a_share_daily_recommendation_web\tests\test_performance.py`

- [ ] **Step 1: Write the failing lifecycle test**

```python
def test_recommendation_position_closes_on_sell_signal():
    position = open_position(stock_code="600000", open_action="买入", open_price=10.0)
    close_position_on_signal(position, action="卖出", close_price=11.0)
    assert position.is_closed is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_lifecycle.py::test_recommendation_position_closes_on_sell_signal -q`
Expected: FAIL because lifecycle handling does not exist yet.

- [ ] **Step 3: Implement lifecycle and snapshot rules**

```python
WINDOWS = [1, 3, 5, 10, 20]
```

- [ ] **Step 4: Run the lifecycle and performance tests**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_lifecycle.py D:\APP\G\a_share_daily_recommendation_web\tests\test_performance.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add engine\lifecycle.py engine\performance.py engine\review_writer.py tests\test_lifecycle.py tests\test_performance.py`
Expected: Files staged if git is initialized.

## Chunk 4: Push Delivery and Scheduled Execution

### Task 8: Implement Feishu formatting and 5-item batch push

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\integrations\feishu\client.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\integrations\feishu\formatter.py`
- Test: `D:\APP\G\a_share_daily_recommendation_web\tests\test_feishu_formatter.py`

- [ ] **Step 1: Write the failing formatter test**

```python
def test_formatter_splits_recommendations_into_batches_of_five():
    messages = build_push_messages(make_recommendations(12))
    assert len(messages) == 3
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_feishu_formatter.py::test_formatter_splits_recommendations_into_batches_of_five -q`
Expected: FAIL because batching/formatting logic is not implemented.

- [ ] **Step 3: Implement the Feishu formatter and sender adapter**

```python
for group in batched(recommendations, 5):
    payloads.append(render_feishu_payload(group))
```

- [ ] **Step 4: Run the formatter test again**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_feishu_formatter.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add integrations\feishu\client.py integrations\feishu\formatter.py tests\test_feishu_formatter.py`
Expected: Files staged if git is initialized.

### Task 9: Implement the 08:00 daily job and failure handling

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\scripts\run_daily_job.py`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\app\main.py`
- Test: `D:\APP\G\a_share_daily_recommendation_web\tests\test_daily_job.py`

- [ ] **Step 1: Write the failing daily job test**

```python
def test_daily_job_updates_data_runs_strategies_and_pushes(fake_environment):
    result = run_daily_job()
    assert result.push_batches == 1
    assert result.merged_count > 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_daily_job.py::test_daily_job_updates_data_runs_strategies_and_pushes -q`
Expected: FAIL because the daily job orchestration is not implemented.

- [ ] **Step 3: Implement orchestration with guarded failure states**

```python
try:
    update_market_data()
except Exception:
    send_system_alert(...)
    return DailyJobResult(status="failed")
```

- [ ] **Step 4: Run the job tests again**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_daily_job.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add app\main.py scripts\run_daily_job.py tests\test_daily_job.py`
Expected: Files staged if git is initialized.

## Chunk 5: Web UI and Operator Experience

### Task 10: Build the dashboard home page

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\main.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\web\routes.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\templates\base.html`
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\templates\dashboard.html`
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\static\css\app.css`
- Test: `D:\APP\G\a_share_daily_recommendation_web\tests\test_web_routes.py`

- [ ] **Step 1: Write the failing dashboard route test**

```python
def test_dashboard_page_renders_latest_recommendations(client, seeded_app_db):
    response = client.get("/")
    assert response.status_code == 200
    assert "今日推荐" in response.text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_web_routes.py::test_dashboard_page_renders_latest_recommendations -q`
Expected: FAIL because the route/template do not exist.

- [ ] **Step 3: Implement dashboard route and template**

```python
@router.get("/", response_class=HTMLResponse)
def dashboard(...):
    return templates.TemplateResponse("dashboard.html", context)
```

- [ ] **Step 4: Run the dashboard test again**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_web_routes.py::test_dashboard_page_renders_latest_recommendations -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add app\main.py app\web\routes.py app\templates\base.html app\templates\dashboard.html app\static\css\app.css tests\test_web_routes.py`
Expected: Files staged if git is initialized.

### Task 11: Build the stock detail, history, and review pages

**Files:**
- Modify: `D:\APP\G\a_share_daily_recommendation_web\app\web\routes.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\templates\stock_detail.html`
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\templates\history.html`
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\templates\reviews.html`
- Create: `D:\APP\G\a_share_daily_recommendation_web\app\static\js\charts.js`
- Create: `D:\APP\G\a_share_daily_recommendation_web\engine\charts.py`
- Test: `D:\APP\G\a_share_daily_recommendation_web\tests\test_web_routes.py`

- [ ] **Step 1: Write the failing stock detail test**

```python
def test_stock_detail_page_shows_final_action_and_triggered_strategies(client, seeded_app_db):
    response = client.get("/stocks/600000")
    assert response.status_code == 200
    assert "最终动作" in response.text
    assert "触发策略" in response.text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_web_routes.py::test_stock_detail_page_shows_final_action_and_triggered_strategies -q`
Expected: FAIL because the route/template do not exist.

- [ ] **Step 3: Implement the remaining pages and chart payload handling**

```python
@router.get("/stocks/{stock_code}", response_class=HTMLResponse)
def stock_detail(stock_code: str, ...):
    ...
```

- [ ] **Step 4: Run all route tests**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_web_routes.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add app\web\routes.py app\templates\stock_detail.html app\templates\history.html app\templates\reviews.html app\static\js\charts.js engine\charts.py tests\test_web_routes.py`
Expected: Files staged if git is initialized.

## Chunk 6: Deployment and Acceptance

### Task 12: Add operator scripts and deployment instructions

**Files:**
- Create: `D:\APP\G\a_share_daily_recommendation_web\scripts\run_web.py`
- Create: `D:\APP\G\a_share_daily_recommendation_web\scripts\backfill_reviews.py`
- Modify: `D:\APP\G\a_share_daily_recommendation_web\README.md`

- [ ] **Step 1: Write the failing smoke test for operator commands**

```python
def test_run_web_script_exposes_app_factory():
    from scripts.run_web import app
    assert app is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests\test_daily_job.py::test_run_web_script_exposes_app_factory -q`
Expected: FAIL because the launch script does not exist.

- [ ] **Step 3: Implement operator scripts and document deployment**

```bash
python scripts/bootstrap_project.py
python scripts/run_web.py
python scripts/run_daily_job.py
```

- [ ] **Step 4: Run the smoke test and full local suite**

Run: `pytest D:\APP\G\a_share_daily_recommendation_web\tests -q`
Expected: PASS

- [ ] **Step 5: Commit**

Run: `git -C D:\APP\G\a_share_daily_recommendation_web add scripts\run_web.py scripts\backfill_reviews.py README.md`
Expected: Files staged if git is initialized.

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-03-14-a-share-daily-recommendation-web.md`. Ready to execute?
