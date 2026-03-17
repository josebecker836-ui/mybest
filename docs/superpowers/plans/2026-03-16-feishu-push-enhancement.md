# Feishu Push Enhancement Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the daily Feishu push into a decision-first `overview + detail batches` flow that reuses one recommendation snapshot across Feishu and Web, records batch kinds correctly, and handles ready, empty, blocked, and partial-delivery days without misleading the operator.

**Architecture:** Add a shared recommendation snapshot builder above the existing merged recommendations so all presentation layers consume one prepared explanation payload instead of recomputing copy independently. Feishu formatting and delivery then consume that snapshot to build an overview message plus detail batches, while the daily job persists `message_kind`-aware push audit rows and runtime diagnosis counts only detail batches.

**Tech Stack:** Python 3.11, FastAPI, SQLite, pytest

---

## File Map

- Create: `engine/recommendation_snapshot.py`
  - Build one shared snapshot contract for ranked recommendation items, overview aggregates, explanation text, and stable absolute links.
- Create: `tests/test_recommendation_snapshot.py`
  - Lock the snapshot contract, ranking explanation, action distribution, and empty/blocked output rules with pure tests.
- Modify: `app/web/presenters.py`
  - Reuse the shared snapshot instead of rebuilding homepage/detail explanation fields locally.
- Modify: `app/web/routes.py`
  - Pass `app_base_url`-aware snapshot inputs into the presenter path so Web and Feishu stay on one truth source.
- Modify: `config/settings.py`
  - Add `app_base_url` so Feishu overview/detail/ops links can render absolute URLs across machines.
- Modify: `integrations/feishu/formatter.py`
  - Replace simple text batching with a structured push plan that renders overview and detail messages from the snapshot.
- Modify: `integrations/feishu/client.py`
  - Return per-message delivery results instead of only a success count.
- Modify: `app/db/models.py`
  - Add `message_kind` to `PushBatch` so overview and detail audit rows remain distinguishable.
- Modify: `app/db/init_db.py`
  - Extend the SQLite schema initialization/migration path for `push_batches.message_kind`.
- Modify: `scripts/run_daily_job.py`
  - Orchestrate snapshot generation, overview/detail push sequencing, audit persistence, and scenario-specific status handling.
- Modify: `engine/runtime_diagnosis.py`
  - Count only `detail` rows for actual push batch diagnostics and surface partial-delivery facts cleanly.
- Modify: `tests/test_feishu_formatter.py`
  - Cover overview text, detail batching, no-recommendation text, blocked-day text, and absolute links.
- Create: `tests/test_feishu_client.py`
  - Cover per-message delivery result objects, mixed success/failure batches, and send ordering.
- Modify: `tests/test_daily_job.py`
  - Cover ready, empty, blocked, and partial-delivery daily job behavior end to end.
- Modify: `tests/test_runtime_diagnosis.py`
  - Lock the new `detail`-only push batch counting behavior.
- Modify: `tests/test_web_presenters.py`
  - Assert homepage output consumes the shared snapshot fields instead of divergent local copy.

## Dependency Flow

```mermaid
flowchart TD
    A["daily_merged_recommendations"] --> B["engine/recommendation_snapshot.py"]
    C["daily_strategy_signals"] --> B
    D["config/settings.py APP_BASE_URL"] --> B
    B --> E["integrations/feishu/formatter.py"]
    B --> F["app/web/presenters.py"]
    E --> G["integrations/feishu/client.py"]
    B --> H["scripts/run_daily_job.py"]
    G --> H
    I["app/db/models.py PushBatch.message_kind"] --> H
    H --> J["push_batches"]
    J --> K["engine/runtime_diagnosis.py"]
    K --> L["dashboard / ops runtime summary"]
```

## Chunk 1: Shared Recommendation Snapshot

### Task 1: Lock the shared snapshot contract with pure tests

**Files:**
- Create: `tests/test_recommendation_snapshot.py`
- Create: `engine/recommendation_snapshot.py`
- Test: `tests/test_recommendation_snapshot.py`

- [ ] **Step 1: Write failing tests for ranked snapshot items and overview aggregates**

```python
from engine.recommendation_snapshot import build_recommendation_snapshot


def test_snapshot_builds_ranked_items_and_action_counts():
    snapshot = build_recommendation_snapshot(
        trade_date="20260316",
        rows=[
            {
                "stock_code": "600519.SH",
                "stock_name": "贵州茅台",
                "final_action": "买入",
                "total_score": 92.0,
                "merge_reason": "突破后回踩企稳",
                "risk_level": "medium",
                "priority_rank": 1,
                "triggered_strategy_count": 3,
                "triggered_strategy_ids": ["s1", "s2", "s3"],
            },
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "观察",
                "total_score": 63.5,
                "merge_reason": "量能仍需确认",
                "risk_level": "high",
                "priority_rank": 2,
                "triggered_strategy_count": 1,
                "triggered_strategy_ids": ["s4"],
            },
        ],
        strategy_catalog=[
            {"strategy_id": "s1", "strategy_name": "50轮新策略A"},
            {"strategy_id": "s2", "strategy_name": "趋势确认B"},
            {"strategy_id": "s3", "strategy_name": "回踩承接C"},
            {"strategy_id": "s4", "strategy_name": "量价观察D"},
        ],
        app_base_url="http://localhost:8000",
        status="ready",
    )
    assert snapshot["summary"]["recommendation_count"] == 2
    assert snapshot["summary"]["detail_batch_count"] == 1
    assert snapshot["summary"]["action_counts"]["买入"] == 1
    assert snapshot["items"][0]["priority_rank"] == 1
    assert snapshot["items"][0]["action_label"] == "买入"
    assert snapshot["items"][0]["strategy_names"] == ["50轮新策略A", "趋势确认B", "回踩承接C"]
    assert snapshot["items"][0]["detail_url"] == "http://localhost:8000/stocks/600519.SH"
```

- [ ] **Step 2: Add failing tests for empty and blocked snapshot modes**

```python
def test_snapshot_empty_day_has_no_items_but_keeps_overview():
    snapshot = build_recommendation_snapshot(
        trade_date="20260316",
        rows=[],
        strategy_catalog=[],
        app_base_url="http://localhost:8000",
        status="empty",
    )
    assert snapshot["summary"]["recommendation_count"] == 0
    assert snapshot["summary"]["detail_batch_count"] == 0
    assert snapshot["items"] == []
    assert snapshot["status"]["code"] == "empty"


def test_snapshot_blocked_day_surfaces_block_reason():
    snapshot = build_recommendation_snapshot(
        trade_date="20260316",
        rows=[],
        strategy_catalog=[],
        app_base_url="http://localhost:8000",
        status="blocked",
        block_reason="A股日线数据未更新到最近交易日",
    )
    assert snapshot["status"]["code"] == "blocked"
    assert snapshot["status"]["block_reason"] == "A股日线数据未更新到最近交易日"
```

- [ ] **Step 3: Run the snapshot tests and confirm they fail**

Run: `python -m pytest tests/test_recommendation_snapshot.py -q`
Expected: FAIL because `build_recommendation_snapshot()` does not exist yet.

- [ ] **Step 4: Add the minimal snapshot builder and stable helper structure**

```python
def build_recommendation_snapshot(
    *,
    trade_date: str | None,
    rows: list[dict[str, Any]],
    strategy_catalog: list[dict[str, Any]],
    app_base_url: str,
    status: str,
    block_reason: str = "",
) -> dict[str, Any]:
    ranked_rows = sorted(rows, key=lambda row: int(row.get("priority_rank") or 9999))
    strategy_name_map = {
        str(item.get("strategy_id") or ""): str(item.get("strategy_name") or item.get("strategy_id") or "-")
        for item in strategy_catalog
    }
    items = [
        _snapshot_item(row=row, strategy_name_map=strategy_name_map, app_base_url=app_base_url)
        for row in ranked_rows
    ]
    return {
        "trade_date": trade_date or "",
        "status": {"code": status, "block_reason": block_reason},
        "summary": _snapshot_summary(trade_date=trade_date, items=items, status=status),
        "items": items,
    }
```

- [ ] **Step 5: Re-run the snapshot tests**

Run: `python -m pytest tests/test_recommendation_snapshot.py -q`
Expected: PASS with ready, empty, and blocked snapshot behavior covered.

- [ ] **Step 6: Commit the snapshot base contract**

```bash
git add tests/test_recommendation_snapshot.py engine/recommendation_snapshot.py
git commit -m "test: lock recommendation snapshot contract"
```

### Task 2: Reuse the snapshot in Web presenters

**Files:**
- Modify: `tests/test_web_presenters.py`
- Modify: `app/web/presenters.py`
- Test: `tests/test_web_presenters.py`

- [ ] **Step 1: Add failing presenter assertions for snapshot-driven copy**

```python
def test_dashboard_view_uses_snapshot_reason_and_strategy_names():
    view = build_dashboard_execution_view(
        trade_date="20260316",
        recommendation_rows=[...],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[
            {"strategy_id": "s1", "strategy_name": "50轮新策略A"},
            {"strategy_id": "s2", "strategy_name": "趋势确认B"},
        ],
        app_base_url="http://localhost:8000",
    )
    first = view["top_actions"][0]
    assert first["summary_reason"] == "突破后回踩企稳"
    assert first["strategy_tags"] == ["50轮新策略A", "趋势确认B"]
    assert first["detail_url"] == "http://localhost:8000/stocks/600519.SH"
```

- [ ] **Step 2: Run the presenter tests and confirm failure**

Run: `python -m pytest tests/test_web_presenters.py -q`
Expected: FAIL because the presenter path still builds its own detail URL and explanation fields.

- [ ] **Step 3: Thread `build_recommendation_snapshot()` into the presenter path**

```python
snapshot = build_recommendation_snapshot(
    trade_date=trade_date,
    rows=recommendation_rows,
    strategy_catalog=strategy_catalog,
    app_base_url=app_base_url,
    status=_dashboard_status_to_snapshot_status(status),
    block_reason=_dashboard_block_reason(runtime_summary),
)
top_actions = [_present_dashboard_snapshot_item(item) for item in snapshot["items"][:6]]
```

- [ ] **Step 4: Keep blocked and empty homepage behavior driven by snapshot status**

```python
if snapshot["status"]["code"] in {"blocked", "empty"}:
    top_actions = []
    action_groups = []
```

- [ ] **Step 5: Re-run the presenter tests**

Run: `python -m pytest tests/test_web_presenters.py -q`
Expected: PASS with homepage copy now reusing snapshot fields instead of diverging.

- [ ] **Step 6: Commit the snapshot-backed presenter wiring**

```bash
git add app/web/presenters.py tests/test_web_presenters.py
git commit -m "feat: reuse recommendation snapshot in web presenters"
```

## Chunk 2: Feishu Push Plan And Delivery Results

### Task 3: Add `app_base_url` config and structured Feishu formatter tests

**Files:**
- Modify: `config/settings.py`
- Modify: `tests/test_feishu_formatter.py`
- Modify: `integrations/feishu/formatter.py`
- Test: `tests/test_feishu_formatter.py`

- [ ] **Step 1: Write failing formatter tests for overview plus detail batches**

```python
from integrations.feishu.formatter import build_push_plan


def test_push_plan_renders_overview_and_detail_batches():
    snapshot = _snapshot_fixture()
    plan = build_push_plan(snapshot=snapshot, ops_url="http://localhost:8000/ops")
    assert plan["overview"]["message_kind"] == "overview"
    assert "盘前总览" in plan["overview"]["content"]
    assert "今日可执行" in plan["overview"]["content"]
    assert "执行台：http://localhost:8000/" in plan["overview"]["content"]
    assert len(plan["details"]) == 2
    assert plan["details"][0]["message_kind"] == "detail"
    assert "每日推荐 第 1 批" in plan["details"][0]["content"]
    assert "[买入] #1 600519.SH 贵州茅台" in plan["details"][0]["content"]
```

- [ ] **Step 2: Add failing tests for empty and blocked overview copy**

```python
def test_push_plan_empty_day_only_returns_overview():
    snapshot = _snapshot_fixture(status="empty", items=[])
    plan = build_push_plan(snapshot=snapshot, ops_url="http://localhost:8000/ops")
    assert len(plan["details"]) == 0
    assert "今日无新增可执行标的" in plan["overview"]["content"]


def test_push_plan_blocked_day_only_returns_blocking_overview():
    snapshot = _snapshot_fixture(status="blocked", items=[], block_reason="A股数据未更新")
    plan = build_push_plan(snapshot=snapshot, ops_url="http://localhost:8000/ops")
    assert len(plan["details"]) == 0
    assert "暂不执行" in plan["overview"]["content"]
    assert "A股数据未更新" in plan["overview"]["content"]
```

- [ ] **Step 3: Run the formatter tests and confirm failure**

Run: `python -m pytest tests/test_feishu_formatter.py -q`
Expected: FAIL because the formatter still exposes only simple batch rendering.

- [ ] **Step 4: Add `app_base_url` to settings with environment override support**

```python
@dataclass(slots=True)
class Settings:
    ...
    app_base_url: str = "http://localhost:8000"


def load_settings() -> Settings:
    return Settings(
        ...
        app_base_url=os.getenv("APP_BASE_URL", "http://localhost:8000").rstrip("/"),
    )
```

- [ ] **Step 5: Replace `render_text_batches()` with a structured push-plan builder**

```python
def build_push_plan(*, snapshot: dict[str, Any], ops_url: str) -> dict[str, Any]:
    overview = _render_overview(snapshot=snapshot, ops_url=ops_url)
    details = _render_detail_batches(snapshot=snapshot)
    return {"overview": overview, "details": details}
```

- [ ] **Step 6: Re-run the formatter tests**

Run: `python -m pytest tests/test_feishu_formatter.py -q`
Expected: PASS with overview/detail, empty-day, blocked-day, and absolute-link behavior covered.

- [ ] **Step 7: Commit the formatter contract**

```bash
git add config/settings.py integrations/feishu/formatter.py tests/test_feishu_formatter.py
git commit -m "test: lock feishu push plan formatter"
```

### Task 4: Return per-message Feishu delivery results

**Files:**
- Create: `tests/test_feishu_client.py`
- Modify: `integrations/feishu/client.py`
- Test: `tests/test_feishu_client.py`

- [ ] **Step 1: Write failing client tests for mixed delivery results**

```python
from integrations.feishu.client import send_batches


def test_send_batches_returns_result_per_message(requests_mock):
    requests_mock.post("https://example.test/hook", [
        {"json": {"StatusCode": 0}, "status_code": 200},
        {"json": {"StatusCode": 99991663}, "status_code": 200},
    ])
    results = send_batches(
        webhook_url="https://example.test/hook",
        messages=[
            {"message_kind": "overview", "content": "overview text"},
            {"message_kind": "detail", "content": "detail text"},
        ],
    )
    assert [item["message_kind"] for item in results] == ["overview", "detail"]
    assert results[0]["success"] is True
    assert results[1]["success"] is False
    assert results[1]["error_message"]
```

- [ ] **Step 2: Run the client tests and confirm failure**

Run: `python -m pytest tests/test_feishu_client.py -q`
Expected: FAIL because `send_batches()` still returns only aggregate success counts.

- [ ] **Step 3: Update `send_batches()` to emit ordered delivery result rows**

```python
def send_batches(*, webhook_url: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for index, message in enumerate(messages, start=1):
        try:
            response = _post_message(webhook_url=webhook_url, content=message["content"])
            results.append(
                {
                    "sequence_no": index,
                    "message_kind": message.get("message_kind", "detail"),
                    "batch_no": message.get("batch_no", index),
                    "success": response["success"],
                    "error_message": response.get("error_message", ""),
                }
            )
        except Exception as exc:
            results.append(
                {
                    "sequence_no": index,
                    "message_kind": message.get("message_kind", "detail"),
                    "batch_no": message.get("batch_no", index),
                    "success": False,
                    "error_message": str(exc),
                }
            )
    return results
```

- [ ] **Step 4: Re-run the client tests**

Run: `python -m pytest tests/test_feishu_client.py -q`
Expected: PASS with ordered per-message results available for persistence and diagnostics.

- [ ] **Step 5: Commit the client delivery-result contract**

```bash
git add integrations/feishu/client.py tests/test_feishu_client.py
git commit -m "feat: return feishu delivery results per message"
```

## Chunk 3: Persistence, Daily Job, And Runtime Diagnosis

### Task 5: Add `message_kind` to push batch persistence

**Files:**
- Modify: `app/db/models.py`
- Modify: `app/db/init_db.py`
- Modify: `tests/test_daily_job.py`
- Test: `tests/test_daily_job.py`

- [ ] **Step 1: Add a failing daily-job assertion for overview vs detail audit rows**

```python
def test_daily_job_persists_overview_and_detail_message_kinds(tmp_path, monkeypatch):
    result = run_daily_job(...)
    conn = sqlite3.connect(result["db_path"])
    rows = conn.execute(
        "select batch_no, message_kind, status from push_batches order by id asc"
    ).fetchall()
    assert rows[0] == (0, "overview", "success")
    assert rows[1][1] == "detail"
```

- [ ] **Step 2: Run the daily-job tests and confirm failure**

Run: `python -m pytest tests/test_daily_job.py -q`
Expected: FAIL because `push_batches` has no `message_kind` column yet.

- [ ] **Step 3: Extend `PushBatch` and schema init/migration for `message_kind`**

```python
@dataclass(slots=True)
class PushBatch:
    ...
    batch_no: int
    message_kind: str = "detail"
```

```python
conn.execute(
    """
    alter table push_batches add column message_kind text not null default 'detail'
    """
)
```

- [ ] **Step 4: Use `batch_no=0` for overview rows and keep detail batch numbering stable**

```python
overview_record = {"batch_no": 0, "message_kind": "overview", ...}
detail_record = {"batch_no": batch_no, "message_kind": "detail", ...}
```

- [ ] **Step 5: Re-run the daily-job tests**

Run: `python -m pytest tests/test_daily_job.py -q`
Expected: FAIL moves forward to orchestration logic instead of schema mismatch.

- [ ] **Step 6: Commit the schema change**

```bash
git add app/db/models.py app/db/init_db.py tests/test_daily_job.py
git commit -m "feat: persist push batch message kinds"
```

### Task 6: Make `run_daily_job.py` handle ready, empty, blocked, and partial delivery

**Files:**
- Modify: `scripts/run_daily_job.py`
- Modify: `tests/test_daily_job.py`
- Test: `tests/test_daily_job.py`

- [ ] **Step 1: Expand daily-job tests to cover all four push scenarios**

```python
def test_daily_job_empty_day_sends_overview_only(...):
    result = run_daily_job(...)
    assert result["status"] == "empty"
    assert result["push"]["overview_sent"] is True
    assert result["push"]["detail_sent_count"] == 0


def test_daily_job_blocked_day_sends_only_blocking_overview(...):
    result = run_daily_job(...)
    assert result["status"] == "blocked"
    assert result["push"]["detail_sent_count"] == 0
    assert "暂不执行" in result["push"]["overview_content"]


def test_daily_job_partial_delivery_reports_failures(...):
    result = run_daily_job(...)
    assert result["status"] == "partial"
    assert result["push"]["detail_sent_count"] == 1
    assert result["push"]["detail_failed_count"] == 1
```

- [ ] **Step 2: Run the daily-job tests and confirm failure**

Run: `python -m pytest tests/test_daily_job.py -q`
Expected: FAIL because the job still treats no-recommendation as skipped and cannot represent partial delivery.

- [ ] **Step 3: Build the snapshot once and feed both push formatting and web-compatible persistence**

```python
snapshot = build_recommendation_snapshot(
    trade_date=trade_date,
    rows=recommendation_rows,
    strategy_catalog=strategy_catalog,
    app_base_url=settings.app_base_url,
    status=status_code,
    block_reason=block_reason,
)
push_plan = build_push_plan(snapshot=snapshot, ops_url=f"{settings.app_base_url}/ops")
messages = [push_plan["overview"], *push_plan["details"]]
delivery_results = send_batches(webhook_url=settings.feishu_webhook_url, messages=messages)
```

- [ ] **Step 4: Persist delivery rows and derive final push status from actual results**

```python
overview_result = next(item for item in delivery_results if item["message_kind"] == "overview")
detail_results = [item for item in delivery_results if item["message_kind"] == "detail"]
detail_sent_count = sum(1 for item in detail_results if item["success"])
detail_failed_count = sum(1 for item in detail_results if not item["success"])
if snapshot["status"]["code"] == "blocked":
    final_status = "blocked"
elif snapshot["summary"]["recommendation_count"] == 0:
    final_status = "empty"
elif detail_failed_count:
    final_status = "partial"
else:
    final_status = "ready"
```

- [ ] **Step 5: Re-run the daily-job tests**

Run: `python -m pytest tests/test_daily_job.py -q`
Expected: PASS with all four scenario rules and audit writes covered.

- [ ] **Step 6: Commit the daily job orchestration**

```bash
git add scripts/run_daily_job.py tests/test_daily_job.py
git commit -m "feat: handle feishu overview and partial delivery in daily job"
```

### Task 7: Keep runtime diagnosis counting only detail batches

**Files:**
- Modify: `engine/runtime_diagnosis.py`
- Modify: `tests/test_runtime_diagnosis.py`
- Test: `tests/test_runtime_diagnosis.py`

- [ ] **Step 1: Add a failing runtime diagnosis test for detail-only push counts**

```python
def test_runtime_summary_counts_only_detail_push_batches(tmp_path):
    conn = sqlite3.connect(tmp_path / "app.db")
    conn.execute(
        "insert into push_batches (trade_date, batch_no, message_kind, status) values (?, ?, ?, ?)",
        ("20260316", 0, "overview", "success"),
    )
    conn.execute(
        "insert into push_batches (trade_date, batch_no, message_kind, status) values (?, ?, ?, ?)",
        ("20260316", 1, "detail", "success"),
    )
    summary = build_dashboard_runtime_summary(...)
    assert summary["today_push_batch_count"] == 1
```

- [ ] **Step 2: Run the runtime diagnosis tests and confirm failure**

Run: `python -m pytest tests/test_runtime_diagnosis.py -q`
Expected: FAIL because `_load_push_batch_count()` still counts all rows.

- [ ] **Step 3: Filter detail batches only in the diagnosis query**

```python
def _load_push_batch_count(conn: sqlite3.Connection, trade_date: str) -> int:
    row = conn.execute(
        """
        select count(*)
        from push_batches
        where trade_date = ?
          and message_kind = 'detail'
          and status = 'success'
        """,
        (trade_date,),
    ).fetchone()
    return int(row[0] or 0)
```

- [ ] **Step 4: Re-run the runtime diagnosis tests**

Run: `python -m pytest tests/test_runtime_diagnosis.py -q`
Expected: PASS with the detail-only metric preserved after overview auditing lands.

- [ ] **Step 5: Commit the runtime diagnosis fix**

```bash
git add engine/runtime_diagnosis.py tests/test_runtime_diagnosis.py
git commit -m "fix: count only detail push batches in runtime diagnosis"
```

## Chunk 4: Regression, Documentation, And Resume State

### Task 8: Run focused regression and then the full test suite

**Files:**
- Test: `tests/test_recommendation_snapshot.py`
- Test: `tests/test_feishu_formatter.py`
- Test: `tests/test_feishu_client.py`
- Test: `tests/test_daily_job.py`
- Test: `tests/test_runtime_diagnosis.py`
- Test: `tests/test_web_presenters.py`

- [ ] **Step 1: Run the focused Feishu/shared-snapshot regression bundle**

Run: `python -m pytest tests/test_recommendation_snapshot.py tests/test_feishu_formatter.py tests/test_feishu_client.py tests/test_daily_job.py tests/test_runtime_diagnosis.py tests/test_web_presenters.py -q`
Expected: PASS with snapshot, formatter, client, daily-job, runtime-diagnosis, and homepage reuse all covered.

- [ ] **Step 2: Run the full suite**

Run: `python -m pytest -q`
Expected: PASS with existing dashboard, history, and API behavior still green.

- [ ] **Step 3: If copy drift breaks assertions, update tests to assert stable semantics instead of brittle whole-message blocks**

```python
assert "盘前总览" in content
assert "每日推荐 第 1 批" in content
assert "详情分析：http://localhost:8000/stocks/600519.SH" in content
```

- [ ] **Step 4: Commit the verified feature slice**

```bash
git add engine/recommendation_snapshot.py integrations/feishu/formatter.py integrations/feishu/client.py scripts/run_daily_job.py engine/runtime_diagnosis.py app/web/presenters.py app/web/routes.py config/settings.py app/db/models.py app/db/init_db.py tests/test_recommendation_snapshot.py tests/test_feishu_formatter.py tests/test_feishu_client.py tests/test_daily_job.py tests/test_runtime_diagnosis.py tests/test_web_presenters.py
git commit -m "feat: upgrade daily feishu push to overview and detail flow"
```

### Task 9: Refresh project context after the implementation lands

**Files:**
- Optional Modify: `docs/implementation/checklist.md`
- Optional Modify: `.codex/context/latest-snapshot.json`
- Optional Modify: `.codex/context/active-context.md`

- [ ] **Step 1: Sync the checklist/context state if this repo is tracking the new task**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py --root .`
Expected: settled snapshot includes the Feishu push enhancement work with stable task references.

- [ ] **Step 2: Refresh the resume pack**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\resume_context_governor.py --root .`
Expected: `active-context` points to the next smallest unfinished task after the Feishu enhancement lands.

- [ ] **Step 3: Sanity-check the worktree before handoff**

Run: `git status --short`
Expected: only intended feature changes and context artifacts remain.
