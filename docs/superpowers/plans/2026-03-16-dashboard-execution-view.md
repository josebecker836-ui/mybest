# Dashboard Execution View Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the homepage into a decision-first pre-market execution dashboard that tells the operator whether today's output is usable, which stocks to act on first, what action each stock implies, and why those names are prioritized.

**Architecture:** Keep the existing SQLite-backed homepage route and runtime diagnosis layer, but move homepage-specific decision logic into a dedicated presenter builder so the route only loads latest recommendation rows, same-day strategy signals, and runtime summary. The dashboard template then renders one unified `dashboard_view` with `hero_summary`, `top_actions`, `action_groups`, `runtime_digest`, and `quick_links`, while `/ops` remains the detailed runtime console.

**Tech Stack:** Python 3.11, FastAPI, Jinja2, SQLite, pytest

---

## File Map

- Create: `tests/test_web_presenters.py`
  - Pure coverage for homepage state mapping, action grouping, ranking explanation text, and hidden sections on blocked/no-data days.
- Modify: `app/web/presenters.py`
  - Add `build_dashboard_execution_view()` and focused helpers for top-level status mapping, hero summary generation, top-action cards, grouped actions, runtime digest summary, quick links, and human-readable ranking reasons.
- Modify: `app/web/routes.py`
  - Replace the homepage's `trade_date + recommendations` contract with a richer latest-day loader that also fetches same-day strategy signals and passes one `dashboard_view` into `dashboard.html`.
- Modify: `app/templates/dashboard.html`
  - Replace the runtime-first layout with the five-block execution dashboard defined in the spec.
- Modify: `app/static/css/app.css`
  - Add dashboard execution layout, action color styling, grouped list treatments, runtime digest cards, and responsive behavior for desktop/mobile.
- Modify: `tests/test_web_routes.py`
  - Cover ready, push-pending, blocked, and empty homepage states through rendered HTML assertions.

## Dependency Flow

```mermaid
flowchart TD
    A["daily_merged_recommendations"] --> B["app/web/routes.py"]
    C["daily_strategy_signals"] --> B
    D["build_dashboard_runtime_summary()"] --> B
    E["strategy_catalog"] --> F["build_dashboard_execution_view()"]
    B --> F
    F --> G["dashboard_view"]
    G --> H["app/templates/dashboard.html"]
    I["app/static/css/app.css"] --> H
    D --> J["/ops keeps detailed runtime console"]
```

## Chunk 1: Homepage View Model

### Task 1: Lock the top-level dashboard contract with pure presenter tests

**Files:**
- Create: `tests/test_web_presenters.py`
- Modify: `app/web/presenters.py`
- Test: `tests/test_web_presenters.py`

- [ ] **Step 1: Write failing presenter tests for status mapping and hero summary**

```python
from app.web.presenters import build_dashboard_execution_view


def _runtime_summary(*, severity="success", push_status="pushed") -> dict[str, object]:
    return {
        "latest_trade_date": "20260313",
        "latest_run_date": "20260316",
        "today_recommendation_count": 3,
        "today_push_batch_count": 2,
        "recent_error": "",
        "diagnosis": {
            "severity_class": severity,
            "severity_label": "可用" if severity == "success" else "阻断",
            "diagnosis_label": "今日结果可用" if severity == "success" else "数据陈旧，今日推荐已阻断",
            "recommended_action": "先看今日优先股票" if severity == "success" else "先查看运行控制台",
            "blocking_stage_label": "无" if severity == "success" else "行情更新",
            "freshness_confidence_label": "high",
            "expected_trade_date": "20260316",
            "market_latest_trade_date": "20260316" if severity == "success" else "20260313",
        },
        "cards": [
            {
                "job_name": "daily_recommendation_push",
                "label": "已推送到飞书" if push_status == "pushed" else "已生成待推送结果",
                "status": push_status,
                "status_class": "success" if push_status == "pushed" else "warning",
            }
        ],
    }


def test_dashboard_view_marks_ready_when_diagnosis_is_usable():
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "买入",
                "total_score": 88.5,
                "merge_reason": "20日突破并放量确认",
                "risk_level": "medium",
                "priority_rank": 1,
                "triggered_strategy_count": 2,
            }
        ],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert view["hero_summary"]["page_title"] == "今日盘前执行台"
    assert view["hero_summary"]["status_label"] == "正常可执行"
    assert view["hero_summary"]["recommendation_count"] == 1
    assert view["hero_summary"]["buy_like_count"] == 1
    assert view["hero_summary"]["sell_like_count"] == 0
    assert view["hero_summary"]["headline"].startswith("正常可执行")


def test_dashboard_view_marks_push_pending_when_results_exist_but_push_is_partial():
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "买入",
                "total_score": 88.5,
                "merge_reason": "20日突破并放量确认",
                "risk_level": "medium",
                "priority_rank": 1,
                "triggered_strategy_count": 2,
            }
        ],
        signal_rows=[],
        runtime_summary=_runtime_summary(push_status="partial"),
        strategy_catalog=[],
    )
    assert view["hero_summary"]["status_label"] == "结果已生成，推送未完成"


def test_dashboard_view_marks_blocked_when_runtime_is_error():
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[{"stock_code": "000001.SZ", "priority_rank": 1}],
        signal_rows=[],
        runtime_summary=_runtime_summary(severity="error"),
        strategy_catalog=[],
    )
    assert view["hero_summary"]["status_label"] == "数据异常，今日阻断"
    assert view["top_actions"] == []
    assert view["action_groups"] == []
```

- [ ] **Step 2: Run the presenter tests and confirm they fail**

Run: `python -m pytest tests/test_web_presenters.py -q`
Expected: FAIL with `ModuleNotFoundError`, missing `build_dashboard_execution_view`, or missing view keys.

- [ ] **Step 3: Add a minimal homepage presenter builder**

```python
def build_dashboard_execution_view(
    *,
    trade_date: str | None,
    recommendation_rows: list[dict[str, Any]],
    signal_rows: list[Any],
    runtime_summary: dict[str, Any],
    strategy_catalog: list[dict[str, Any]],
) -> dict[str, Any]:
    status = _resolve_dashboard_status(
        trade_date=trade_date,
        recommendation_rows=recommendation_rows,
        runtime_summary=runtime_summary,
    )
    return {
        "trade_date": trade_date or "",
        "hero_summary": _build_dashboard_hero_summary(
            status=status,
            trade_date=trade_date,
            recommendation_rows=recommendation_rows,
        ),
        "top_actions": [],
        "action_groups": [],
        "runtime_digest": _build_dashboard_runtime_digest(status=status, runtime_summary=runtime_summary),
        "quick_links": _build_dashboard_quick_links(),
    }
```

- [ ] **Step 4: Add the explicit top-level status resolver**

```python
def _resolve_dashboard_status(
    *,
    trade_date: str | None,
    recommendation_rows: list[dict[str, Any]],
    runtime_summary: dict[str, Any],
) -> dict[str, str]:
    diagnosis = runtime_summary.get("diagnosis") or {}
    severity = str(diagnosis.get("severity_class") or "").lower()
    push_statuses = {
        str(item.get("status") or "").lower()
        for item in runtime_summary.get("cards") or []
        if str(item.get("job_name") or "") == "daily_recommendation_push"
    }
    if severity == "error":
        return {"code": "blocked", "label": "数据异常，今日阻断"}
    if not recommendation_rows:
        return {"code": "empty", "label": "暂无数据"}
    if recommendation_rows and push_statuses.intersection({"prepared", "partial"}):
        return {"code": "push_pending", "label": "结果已生成，推送未完成"}
    return {"code": "ready", "label": "正常可执行"}
```

- [ ] **Step 5: Re-run the presenter tests**

Run: `python -m pytest tests/test_web_presenters.py -q`
Expected: PASS for the ready, push-pending, blocked, and empty top-level contract.

- [ ] **Step 6: Commit the top-level dashboard contract**

```bash
git add tests/test_web_presenters.py app/web/presenters.py
git commit -m "test: lock dashboard execution status contract"
```

### Task 2: Add ranking explanation, action grouping, and empty-state behavior

**Files:**
- Modify: `tests/test_web_presenters.py`
- Modify: `app/web/presenters.py`
- Test: `tests/test_web_presenters.py`

- [ ] **Step 1: Extend the presenter tests with action-card and grouping expectations**

```python
def test_dashboard_view_limits_top_actions_to_first_six_by_priority():
    rows = [
        {
            "stock_code": f"00000{i}.SZ",
            "stock_name": f"测试{i}",
            "final_action": "买入",
            "total_score": 90 - i,
            "merge_reason": "多策略共振",
            "risk_level": "medium",
            "priority_rank": i,
            "triggered_strategy_count": 2,
        }
        for i in range(1, 8)
    ]
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=rows,
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert len(view["top_actions"]) == 6
    assert [item["priority_rank"] for item in view["top_actions"]] == [1, 2, 3, 4, 5, 6]


def test_dashboard_view_groups_actions_without_reordering():
    rows = [
        {"stock_code": "000001.SZ", "stock_name": "平安银行", "final_action": "卖出", "total_score": 76.0, "merge_reason": "跌破均线", "risk_level": "high", "priority_rank": 1, "triggered_strategy_count": 1},
        {"stock_code": "000002.SZ", "stock_name": "万科A", "final_action": "买入", "total_score": 81.0, "merge_reason": "放量突破", "risk_level": "medium", "priority_rank": 2, "triggered_strategy_count": 2},
    ]
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=rows,
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    groups = {item["action_label"]: item for item in view["action_groups"]}
    assert [item["priority_rank"] for item in groups["卖出"]["items"]] == [1]
    assert [item["priority_rank"] for item in groups["买入"]["items"]] == [2]


def test_dashboard_reason_prefers_multi_strategy_wording():
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "买入",
                "total_score": 88.5,
                "merge_reason": "20日突破并放量确认",
                "risk_level": "medium",
                "priority_rank": 1,
                "triggered_strategy_count": 3,
            }
        ],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert "同时命中 3 条策略" in view["top_actions"][0]["summary_reason"]


def test_dashboard_reason_prioritizes_sell_signal_copy():
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "卖出",
                "total_score": 71.2,
                "merge_reason": "跌破20日均线",
                "risk_level": "high",
                "priority_rank": 1,
                "triggered_strategy_count": 1,
            }
        ],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert "动作明确，应优先处理" in view["top_actions"][0]["summary_reason"]


def test_dashboard_reason_calls_out_high_risk():
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[
            {
                "stock_code": "000001.SZ",
                "stock_name": "平安银行",
                "final_action": "观察",
                "total_score": 63.0,
                "merge_reason": "波动放大",
                "risk_level": "high",
                "priority_rank": 1,
                "triggered_strategy_count": 1,
            }
        ],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert "风险偏高" in view["top_actions"][0]["summary_reason"]


def test_dashboard_view_marks_empty_when_runtime_exists_but_no_recommendations():
    view = build_dashboard_execution_view(
        trade_date="20260313",
        recommendation_rows=[],
        signal_rows=[],
        runtime_summary=_runtime_summary(),
        strategy_catalog=[],
    )
    assert view["hero_summary"]["status_label"] == "暂无数据"
    assert view["top_actions"] == []
    assert view["action_groups"] == []
```

- [ ] **Step 2: Run the expanded presenter tests and confirm failure**

Run: `python -m pytest tests/test_web_presenters.py -q`
Expected: FAIL because `top_actions`, `action_groups`, empty-state handling, or ranking-reason copy are still incomplete.

- [ ] **Step 3: Add strategy-tag resolution and human-readable reason helpers**

```python
def _build_strategy_name_map(strategy_catalog: list[dict[str, Any]]) -> dict[str, str]:
    return {
        str(item.get("strategy_id") or ""): str(item.get("strategy_name") or item.get("strategy_id") or "-")
        for item in strategy_catalog
    }


def _summarize_dashboard_reason(row: dict[str, Any]) -> str:
    action = str(row.get("final_action") or "")
    strategy_count = int(row.get("triggered_strategy_count") or 0)
    total_score = float(row.get("total_score") or 0.0)
    risk_level = str(row.get("risk_level") or "-")
    merge_reason = str(row.get("merge_reason") or "")
    if action in {"卖出", "减仓"}:
        return f"动作明确，应优先处理，当前综合分 {total_score:.1f}。{merge_reason}".strip()
    if strategy_count >= 2:
        return f"同时命中 {strategy_count} 条策略，综合分 {total_score:.1f}，优先级更高。"
    if risk_level == "high":
        return f"信号已出现，但风险偏高，需要谨慎确认。{merge_reason}".strip()
    return merge_reason or f"综合分 {total_score:.1f}，可纳入今日重点观察。"
```

- [ ] **Step 4: Build the actual top-actions and grouped-action sections**

```python
ACTION_ORDER = ["买入", "加仓", "持有", "减仓", "卖出", "观察"]


def _build_top_actions(... ) -> list[dict[str, Any]]:
    if status["code"] in {"blocked", "empty"}:
        return []
    ranked_rows = sorted(recommendation_rows, key=lambda row: int(row.get("priority_rank") or 9999))
    return [_present_dashboard_row(row, strategy_names_by_code) for row in ranked_rows[:6]]


def _build_action_groups(... ) -> list[dict[str, Any]]:
    if status["code"] in {"blocked", "empty"}:
        return []
    grouped: dict[str, list[dict[str, Any]]] = {label: [] for label in ACTION_ORDER}
    for row in sorted(recommendation_rows, key=lambda row: int(row.get("priority_rank") or 9999)):
        grouped[str(row.get("final_action") or "观察")].append(_present_dashboard_row(row, strategy_names_by_code))
    return [
        {
            "action_code": action_label,
            "action_label": action_label,
            "count": len(items),
            "group_summary": f"今日 {action_label} 信号 {len(items)} 只。",
            "items": items,
        }
        for action_label, items in grouped.items()
        if items
    ]
```

- [ ] **Step 5: Thread those helpers into `build_dashboard_execution_view()`**

```python
strategy_names_by_code = _collect_dashboard_strategy_tags(
    trade_date=trade_date,
    signal_rows=signal_rows,
    strategy_catalog=strategy_catalog,
)
top_actions = _build_top_actions(
    status=status,
    recommendation_rows=recommendation_rows,
    strategy_names_by_code=strategy_names_by_code,
)
action_groups = _build_action_groups(
    status=status,
    recommendation_rows=recommendation_rows,
    strategy_names_by_code=strategy_names_by_code,
)
```

- [ ] **Step 6: Re-run the presenter tests**

Run: `python -m pytest tests/test_web_presenters.py -q`
Expected: PASS with ranking, grouping, and no-data rules covered.

- [ ] **Step 7: Commit the homepage view-model logic**

```bash
git add tests/test_web_presenters.py app/web/presenters.py
git commit -m "feat: build dashboard execution view model"
```

## Chunk 2: Route And HTML Integration

### Task 3: Drive the new homepage through HTML route tests

**Files:**
- Modify: `tests/test_web_routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Add failing homepage route tests for ready, push-pending, blocked, and empty states**

```python
def test_dashboard_page_renders_execution_hero_and_top_actions(tmp_path, monkeypatch):
    db_path = _prepare_dashboard_app(tmp_path, monkeypatch)
    response = get(create_app(), "/")
    assert response.status_code == 200
    assert "今日盘前执行台" in response.text
    assert "跳到今日先处理" in response.text
    assert "今日先处理" in response.text
    assert "平安银行" in response.text
    assert "同时命中 2 条策略" in response.text


def test_dashboard_page_keeps_recommendations_when_push_is_pending(tmp_path, monkeypatch):
    db_path = _prepare_dashboard_app(tmp_path, monkeypatch, push_status="partial")
    response = get(create_app(), "/")
    assert "结果已生成，推送未完成" in response.text
    assert "今日先处理" in response.text
    assert "平安银行" in response.text


def test_dashboard_page_hides_recommendation_cards_when_blocked(tmp_path, monkeypatch):
    db_path = _prepare_dashboard_app(tmp_path, monkeypatch, stale_market=True)
    response = get(create_app(), "/")
    assert "数据异常，今日阻断" in response.text
    assert "今日先处理" not in response.text


def test_dashboard_page_shows_empty_state_when_no_recommendations_exist(tmp_path, monkeypatch):
    db_path = _prepare_dashboard_app(tmp_path, monkeypatch, seed_recommendations=False)
    response = get(create_app(), "/")
    assert "暂无数据" in response.text
    assert "查看运行控制台" in response.text
```

- [ ] **Step 2: Run the homepage route tests and confirm failure**

Run: `python -m pytest tests/test_web_routes.py -q`
Expected: FAIL because the homepage still renders the old runtime-first layout and old copy.

- [ ] **Step 3: Make the route load one homepage input bundle**

```python
def _latest_dashboard_inputs() -> tuple[str | None, list[dict[str, Any]], list[sqlite3.Row]]:
    conn = _open_app_db()
    try:
        trade_date_row = conn.execute("select max(trade_date) from daily_merged_recommendations").fetchone()
        trade_date = trade_date_row[0] if trade_date_row and trade_date_row[0] else None
        if not trade_date:
            return None, [], []
        recommendation_rows = conn.execute(
            """
            select mr.trade_date, mr.stock_code, coalesce(ds.stock_name, '') as stock_name,
                   mr.final_action, mr.total_score, mr.merge_reason, mr.risk_level,
                   mr.priority_rank, mr.triggered_strategy_count
            from daily_merged_recommendations mr
            left join (
              select trade_date, stock_code, max(stock_name) as stock_name
              from daily_strategy_signals
              group by trade_date, stock_code
            ) ds on ds.trade_date = mr.trade_date and ds.stock_code = mr.stock_code
            where mr.trade_date = ?
            order by mr.priority_rank asc
            """,
            (trade_date,),
        ).fetchall()
        signal_rows = conn.execute(
            """
            select trade_date, stock_code, stock_name, strategy_id, raw_action, reason_score, reason_text
            from daily_strategy_signals
            where trade_date = ?
            order by stock_code asc, reason_score desc
            """,
            (trade_date,),
        ).fetchall()
        return trade_date, [dict(row) for row in recommendation_rows], list(signal_rows)
    finally:
        conn.close()
```

- [ ] **Step 4: Swap the homepage route to use the presenter-built `dashboard_view`**

```python
@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    trade_date, recommendation_rows, signal_rows = _latest_dashboard_inputs()
    settings = load_settings()
    runtime_summary = build_dashboard_runtime_summary(...)
    dashboard_view = build_dashboard_execution_view(
        trade_date=trade_date,
        recommendation_rows=recommendation_rows,
        signal_rows=signal_rows,
        runtime_summary=runtime_summary,
        strategy_catalog=load_strategy_catalog(),
    )
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {"dashboard_view": dashboard_view},
    )
```

- [ ] **Step 5: Re-run the route tests to see the remaining template failures clearly**

Run: `python -m pytest tests/test_web_routes.py -q`
Expected: FAIL on missing new section text such as `今日盘前执行台` or `今日先处理`, confirming the route contract is now correct and only HTML/CSS remains.

- [ ] **Step 6: Commit the route data assembly**

```bash
git add app/web/routes.py tests/test_web_routes.py
git commit -m "feat: route homepage through execution view model"
```

### Task 4: Rewrite `dashboard.html` to the five-block execution dashboard

**Files:**
- Modify: `app/templates/dashboard.html`
- Modify: `tests/test_web_routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Replace the old template structure with the new execution layout**

```html
{% extends "base.html" %}

{% block content %}
<section class="execution-hero">
  <div>
    <p class="execution-hero__eyebrow">最新交易日：{{ dashboard_view.trade_date or "暂无数据" }}</p>
    <h2>{{ dashboard_view.hero_summary.page_title }}</h2>
    <p class="execution-hero__headline">{{ dashboard_view.hero_summary.headline }}</p>
    <p class="hero-subtitle">{{ dashboard_view.hero_summary.subheadline }}</p>
    <a class="execution-hero__cta" href="{{ dashboard_view.hero_summary.cta_url }}">
      {{ dashboard_view.hero_summary.cta_label }}
    </a>
  </div>
  <div class="execution-hero__stats">
    <article class="summary-card">
      <span class="summary-label">今日状态</span>
      <strong>{{ dashboard_view.hero_summary.status_label }}</strong>
    </article>
    <article class="summary-card">
      <span class="summary-label">推荐数量</span>
      <strong>{{ dashboard_view.hero_summary.recommendation_count }}</strong>
    </article>
    <article class="summary-card">
      <span class="summary-label">买入/加仓</span>
      <strong>{{ dashboard_view.hero_summary.buy_like_count }}</strong>
    </article>
    <article class="summary-card">
      <span class="summary-label">卖出/减仓</span>
      <strong>{{ dashboard_view.hero_summary.sell_like_count }}</strong>
    </article>
  </div>
</section>

{% if dashboard_view.top_actions %}
<section id="top-actions" class="detail-block">
  <div class="section-heading">
    <div>
      <h3>今日先处理</h3>
      <p class="hero-subtitle">按主流程优先级展示，不在首页二次重排。</p>
    </div>
  </div>
  <div class="execution-top-grid">
    {% for item in dashboard_view.top_actions %}
    <article class="execution-card">
      <div class="card-top">
        <strong>#{{ item.priority_rank }} {{ item.stock_code }} {{ item.stock_name }}</strong>
        <span class="status-pill {{ item.action_class }}">{{ item.final_action }}</span>
      </div>
      <p>{{ item.summary_reason }}</p>
      <p class="action-meta">命中策略：{{ item.triggered_strategy_count }} | 综合分：{{ item.total_score }} | 风险：{{ item.risk_level }}</p>
      <p class="action-meta">策略标签：{{ item.strategy_tags | join(" / ") if item.strategy_tags else "暂无标签" }}</p>
      <a href="{{ item.detail_url }}">查看详情</a>
    </article>
    {% endfor %}
  </div>
</section>
{% endif %}
{% endblock %}
```

- [ ] **Step 2: Add the grouped-action, runtime-digest, and quick-links sections in the same template**

```html
{% if dashboard_view.action_groups %}
<section class="detail-block">
  <div class="section-heading">
    <div>
      <h3>按动作分组</h3>
      <p class="hero-subtitle">帮助你快速判断今天市场更偏向买入、卖出还是观察。</p>
    </div>
  </div>
  <div class="execution-group-list">
    {% for group in dashboard_view.action_groups %}
    <article class="execution-group">
      <div class="card-top">
        <strong>{{ group.action_label }}</strong>
        <span class="badge">{{ group.count }} 只</span>
      </div>
      <p class="detail-note">{{ group.group_summary }}</p>
      {% for item in group.items %}
      <div class="execution-group__item">
        <span>#{{ item.priority_rank }} {{ item.stock_code }} {{ item.stock_name }}</span>
        <span class="status-pill {{ item.action_class }}">{{ item.final_action }}</span>
      </div>
      {% endfor %}
    </article>
    {% endfor %}
  </div>
</section>
{% endif %}

<section class="detail-block execution-runtime-digest">
  <div class="section-heading">
    <div>
      <h3>今日运行摘要</h3>
      <p class="hero-subtitle">{{ dashboard_view.runtime_digest.headline }}</p>
    </div>
    <a href="{{ dashboard_view.runtime_digest.ops_url }}">查看运行控制台</a>
  </div>
  <div class="summary-grid">
    <article class="summary-card"><span class="summary-label">今日诊断</span><strong>{{ dashboard_view.runtime_digest.status_label }}</strong></article>
    <article class="summary-card"><span class="summary-label">阻塞阶段</span><strong>{{ dashboard_view.runtime_digest.blocking_stage_label }}</strong></article>
    <article class="summary-card"><span class="summary-label">最新交易日</span><strong>{{ dashboard_view.runtime_digest.latest_trade_date or "暂无数据" }}</strong></article>
    <article class="summary-card"><span class="summary-label">今日推荐数量</span><strong>{{ dashboard_view.runtime_digest.today_recommendation_count }}</strong></article>
    <article class="summary-card"><span class="summary-label">今日推送批次数</span><strong>{{ dashboard_view.runtime_digest.today_push_batch_count }}</strong></article>
  </div>
  <p class="detail-note">最近异常：{{ dashboard_view.runtime_digest.recent_error or "最近无异常" }}</p>
</section>

<section class="detail-block">
  <div class="section-heading">
    <div>
      <h3>快速入口</h3>
      <p class="hero-subtitle">需要深入看原因、历史或复盘时，从这里继续。</p>
    </div>
  </div>
  <div class="execution-links">
    {% for item in dashboard_view.quick_links %}
    <a class="execution-link-card" href="{{ item.url }}">
      <strong>{{ item.label }}</strong>
      <p>{{ item.description }}</p>
    </a>
    {% endfor %}
  </div>
</section>
```

- [ ] **Step 3: Re-run the homepage route tests**

Run: `python -m pytest tests/test_web_routes.py -q`
Expected: PASS for the new homepage sections, blocked-day hiding, and empty-state text.

- [ ] **Step 4: Commit the dashboard template rewrite**

```bash
git add app/templates/dashboard.html tests/test_web_routes.py
git commit -m "feat: render execution-first dashboard homepage"
```

### Task 5: Add execution-dashboard CSS and responsive behavior

**Files:**
- Modify: `app/static/css/app.css`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Add execution-dashboard layout and action-state styles**

```css
.execution-hero,
.execution-links,
.execution-group-list,
.execution-top-grid {
  display: grid;
  gap: 16px;
}

.execution-hero {
  grid-template-columns: minmax(0, 1.4fr) minmax(260px, 0.8fr);
  margin-bottom: 24px;
}

.execution-card,
.execution-group,
.execution-link-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 18px;
  padding: 18px;
  box-shadow: 0 10px 24px rgba(40, 33, 20, 0.05);
}

.status-pill.action-buy,
.status-pill.action-add {
  background: #d7ece5;
  color: #0f5b46;
}

.status-pill.action-sell,
.status-pill.action-reduce {
  background: #f5d9d3;
  color: #9f2b1f;
}
```

- [ ] **Step 2: Add compact grouped-list and runtime-digest styling**

```css
.execution-group__item {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  padding-top: 10px;
  margin-top: 10px;
  border-top: 1px solid #eadfce;
}

.execution-runtime-digest {
  background: #f6f1e8;
}

.execution-link-card {
  text-decoration: none;
  color: inherit;
}
```

- [ ] **Step 3: Add mobile-specific layout adjustments**

```css
@media (max-width: 720px) {
  .execution-hero {
    grid-template-columns: 1fr;
  }

  .execution-group__item {
    flex-direction: column;
    align-items: flex-start;
  }
}
```

- [ ] **Step 4: Re-run the homepage route tests after CSS changes**

Run: `python -m pytest tests/test_web_routes.py -q`
Expected: PASS unchanged, confirming the CSS update did not break Jinja rendering.

- [ ] **Step 5: Commit the dashboard execution styling**

```bash
git add app/static/css/app.css
git commit -m "feat: style dashboard execution homepage"
```

## Chunk 3: Regression And Handoff

### Task 6: Verify the feature slice and full regression suite

**Files:**
- Test: `tests/test_web_presenters.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Run the focused homepage regression bundle**

Run: `python -m pytest tests/test_web_presenters.py tests/test_web_routes.py -q`
Expected: PASS with presenter contract, grouped actions, blocked-day behavior, and empty-state rendering all covered.

- [ ] **Step 2: Run the full suite**

Run: `python -m pytest -q`
Expected: PASS with the rest of the web, API, history, and review pages still green.

- [ ] **Step 3: If the suite exposes copy drift, update the affected homepage assertions before re-running**

```python
assert "今日盘前执行台" in response.text
assert "按主流程优先级展示，不在首页二次重排。" in response.text
```

Expected result: no homepage tests should rely on brittle whitespace or CSS class ordering.

- [ ] **Step 4: Commit the verified feature slice**

```bash
git add app/web/presenters.py app/web/routes.py app/templates/dashboard.html app/static/css/app.css tests/test_web_presenters.py tests/test_web_routes.py
git commit -m "feat: add decision-first dashboard execution view"
```

### Task 7: Refresh project handoff context after the implementation lands

**Files:**
- Optional Modify: `.codex/context/latest-snapshot.json`
- Optional Modify: `.codex/context/active-context.md`

- [ ] **Step 1: Refresh the checklist/context snapshot if this repo is using context-governor**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py --root .`
Expected: updated snapshot artifacts point to the completed dashboard homepage work instead of the old runtime-first homepage.

- [ ] **Step 2: Refresh the resume pack**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\resume_context_governor.py --root .`
Expected: `active-context` names the next task after the homepage execution dashboard.

- [ ] **Step 3: Sanity-check git status before handoff**

Run: `git status --short`
Expected: no accidental untracked files beyond the intended context artifacts and feature changes.
