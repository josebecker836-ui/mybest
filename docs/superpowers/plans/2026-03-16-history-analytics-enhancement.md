# History Analytics Enhancement Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the existing history, stock-detail, and review pages so recommendation tracking, lifecycle performance, and closeout summaries are readable at a glance without changing the current daily pipeline.

**Architecture:** Keep the existing SQLite tables and page routes, but introduce a focused `engine/analytics.py` layer that computes stable recommendation-instance summaries from merged recommendations, positions, snapshots, and reviews. Route handlers will load the raw rows, the analytics layer will own matching and aggregation, and `app/web/presenters.py` plus the Jinja templates will only handle human-readable presentation.

**Tech Stack:** Python 3.11, FastAPI, Jinja2, SQLite, pytest

---

## File Map

- Create: `engine/analytics.py`
  - Centralize recommendation-instance matching, history overview metrics, stock lifecycle summaries, and review overview aggregation.
- Create: `tests/test_analytics.py`
  - Cover same-stock multi-recommendation matching, missing snapshot/review fallbacks, and overview metric math.
- Modify: `app/web/routes.py`
  - Load the extra rows needed for analytics and pass analytics-backed view models into `/history`, `/stocks/{code}`, and `/reviews`.
- Modify: `app/web/presenters.py`
  - Convert analytics output into human-readable status labels, metric cards, and fallback summary text.
- Modify: `app/templates/history.html`
  - Add overview cards, window metric blocks, and richer per-row lifecycle columns.
- Modify: `app/templates/stock_detail.html`
  - Add lifecycle summary, snapshot performance, and same-stock recommendation history.
- Modify: `app/templates/reviews.html`
  - Add review overview cards and richer conclusion-first review cards.
- Modify: `app/static/css/app.css`
  - Style the new analytics cards, status pills, and compact metric grids while preserving the existing visual language.
- Modify: `tests/test_web_routes.py`
  - Lock in the new history, stock-detail, and review-page behavior.
- Optional Modify: `README.md`
  - Only if the new page meanings need one short explanation; skip if the UI is self-explanatory.

## Chunk 1: Analytics Core

### Task 1: Create recommendation-instance matching helpers

**Files:**
- Create: `engine/analytics.py`
- Create: `tests/test_analytics.py`
- Test: `tests/test_analytics.py`

- [ ] **Step 1: Write the failing matching tests**

```python
from engine.analytics import match_recommendation_positions


def test_match_recommendation_positions_prefers_effective_position_over_stock_only():
    merged_rows = [
        {"trade_date": "20260310", "stock_code": "000001.SZ", "final_action": "买入"},
        {"trade_date": "20260318", "stock_code": "000001.SZ", "final_action": "观察"},
    ]
    position_rows = [
        {"id": 1, "stock_code": "000001.SZ", "open_trade_date": "20260310", "close_trade_date": "20260314", "is_closed": 1},
        {"id": 2, "stock_code": "000001.SZ", "open_trade_date": "20260318", "close_trade_date": "", "is_closed": 0},
    ]

    matched = match_recommendation_positions(merged_rows, position_rows)

    assert matched[("20260310", "000001.SZ")]["id"] == 1
    assert matched[("20260318", "000001.SZ")]["id"] == 2


def test_match_recommendation_positions_returns_none_when_no_valid_instance_exists():
    matched = match_recommendation_positions(
        merged_rows=[{"trade_date": "20260318", "stock_code": "000002.SZ", "final_action": "观察"}],
        position_rows=[],
    )

    assert matched[("20260318", "000002.SZ")] is None
```

- [ ] **Step 2: Run the focused analytics tests and confirm failure**

Run: `python -m pytest tests/test_analytics.py -q`
Expected: FAIL with `ModuleNotFoundError`, missing helpers, or incorrect matching behavior.

- [ ] **Step 3: Add the minimal matching implementation**

```python
def match_recommendation_positions(
    merged_rows: list[dict[str, object]],
    position_rows: list[dict[str, object]],
) -> dict[tuple[str, str], dict[str, object] | None]:
    positions_by_stock: dict[str, list[dict[str, object]]] = {}
    for row in position_rows:
        positions_by_stock.setdefault(str(row["stock_code"]), []).append(row)

    matched: dict[tuple[str, str], dict[str, object] | None] = {}
    for merged in merged_rows:
        trade_date = str(merged["trade_date"])
        stock_code = str(merged["stock_code"])
        matched[(trade_date, stock_code)] = _pick_effective_position(
            positions_by_stock.get(stock_code, []),
            trade_date=trade_date,
        )
    return matched
```

- [ ] **Step 4: Add `_pick_effective_position` and cover fallback ordering**

```python
def _pick_effective_position(
    position_rows: list[dict[str, object]],
    *,
    trade_date: str,
) -> dict[str, object] | None:
    candidates = []
    for row in position_rows:
        open_trade_date = str(row.get("open_trade_date") or "")
        close_trade_date = str(row.get("close_trade_date") or "")
        if open_trade_date and open_trade_date > trade_date:
            continue
        if close_trade_date and close_trade_date < trade_date:
            continue
        candidates.append(row)
    candidates.sort(key=lambda item: (str(item.get("open_trade_date") or ""), int(item.get("id") or 0)), reverse=True)
    return candidates[0] if candidates else None
```

- [ ] **Step 5: Re-run the analytics tests**

Run: `python -m pytest tests/test_analytics.py -q`
Expected: PASS for the matching-focused cases.

- [ ] **Step 6: Commit the matching helpers**

```bash
git add engine/analytics.py tests/test_analytics.py
git commit -m "feat: add recommendation analytics matching"
```

### Task 2: Add overview metric and lifecycle summary builders

**Files:**
- Modify: `engine/analytics.py`
- Modify: `tests/test_analytics.py`
- Test: `tests/test_analytics.py`

- [ ] **Step 1: Add failing tests for history overview metrics**

```python
from engine.analytics import build_history_overview_metrics


def test_build_history_overview_metrics_counts_valid_window_samples_only():
    metrics = build_history_overview_metrics(
        history_items=[
            {"current_status": "跟踪中", "has_review": False, "snapshot_map": {"1d": {"return_pct": 0.02, "max_drawdown_pct": -0.01}}},
            {"current_status": "已平仓", "has_review": True, "snapshot_map": {"1d": {"return_pct": -0.03, "max_drawdown_pct": -0.05}}},
            {"current_status": "待补算", "has_review": False, "snapshot_map": {}},
        ]
    )

    one_day = metrics["window_metrics"]["1d"]
    assert metrics["status_counts"]["tracking"] == 1
    assert metrics["status_counts"]["closed"] == 1
    assert metrics["status_counts"]["pending_snapshot"] == 1
    assert one_day["sample_count"] == 2
    assert one_day["win_rate"] == 0.5
```

- [ ] **Step 2: Add failing tests for stock lifecycle summaries**

```python
from engine.analytics import build_stock_lifecycle_summary


def test_build_stock_lifecycle_summary_uses_review_when_position_is_closed():
    summary = build_stock_lifecycle_summary(
        latest_position={"current_status": "减仓", "is_closed": 1, "close_trade_date": "20260320"},
        latest_review={"return_pct": 0.1236, "max_runup_pct": 0.138, "max_drawdown_pct": -0.042, "holding_days": 7, "outcome_label": "positive"},
        snapshot_map={"1d": {"return_pct": 0.021}},
    )

    assert summary["current_status_code"] == "closed"
    assert summary["holding_days"] == 7
    assert summary["current_or_final_return_pct"] == 0.1236
    assert summary["review_outcome_label"] == "positive"
```

- [ ] **Step 3: Run the focused analytics tests and confirm failure**

Run: `python -m pytest tests/test_analytics.py -q`
Expected: FAIL because the overview/lifecycle builders do not yet exist.

- [ ] **Step 4: Add the metric builders**

```python
WINDOWS = ("1d", "3d", "5d", "10d", "20d")


def build_history_overview_metrics(history_items: list[dict[str, object]]) -> dict[str, object]:
    status_counts = {
        "tracking": 0,
        "closed": 0,
        "pending_snapshot": 0,
        "pending_review": 0,
    }
    window_metrics = {tag: {"sample_count": 0, "win_rate": 0.0, "average_return_pct": 0.0, "average_max_drawdown_pct": 0.0} for tag in WINDOWS}
    ...
    return {"status_counts": status_counts, "window_metrics": window_metrics}
```

- [ ] **Step 5: Add the lifecycle and review-summary builders**

```python
def build_stock_lifecycle_summary(
    *,
    latest_position: dict[str, object] | None,
    latest_review: dict[str, object] | None,
    snapshot_map: dict[str, dict[str, object]],
) -> dict[str, object]:
    if latest_review is not None:
        return {
            "current_status_code": "closed",
            "holding_days": int(latest_review.get("holding_days") or 0),
            "current_or_final_return_pct": float(latest_review.get("return_pct") or 0.0),
            "max_runup_pct": float(latest_review.get("max_runup_pct") or 0.0),
            "max_drawdown_pct": float(latest_review.get("max_drawdown_pct") or 0.0),
            "snapshot_map": snapshot_map,
            "review_outcome_label": str(latest_review.get("outcome_label") or ""),
            "has_review": True,
        }
    ...
```

- [ ] **Step 6: Re-run the analytics tests**

Run: `python -m pytest tests/test_analytics.py -q`
Expected: PASS with matching, overview, and lifecycle coverage.

- [ ] **Step 7: Commit the analytics builders**

```bash
git add engine/analytics.py tests/test_analytics.py
git commit -m "feat: add history analytics builders"
```

## Chunk 2: Presenter And Route Wiring

### Task 3: Feed analytics-backed data into `/history`

**Files:**
- Modify: `app/web/routes.py`
- Modify: `app/web/presenters.py`
- Modify: `tests/test_web_routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Add failing `/history` route assertions**

```python
def test_history_page_shows_overview_cards_and_window_metrics(tmp_path, monkeypatch):
    response = get(create_app(), "/history")

    assert "跟踪中数量" in response.text
    assert "已平仓数量" in response.text
    assert "待补算数量" in response.text
    assert "观察窗表现" in response.text
```

- [ ] **Step 2: Run the focused web-route tests and confirm failure**

Run: `python -m pytest tests/test_web_routes.py -q`
Expected: FAIL because `/history` still renders only the old table.

- [ ] **Step 3: Extend the route query to load reviews for history analytics**

```python
review_rows = conn.execute(
    """
    select rr.position_id, rr.outcome_label, rr.summary_text, rr.return_pct, rr.max_drawdown_pct, rr.max_runup_pct
    from recommendation_reviews rr
    """
).fetchall()
```

- [ ] **Step 4: Add a presenter entry point for the history page**

```python
def build_history_page_view(
    *,
    merged_rows: list[Any],
    signal_rows: list[Any],
    position_rows: list[Any],
    snapshot_rows: list[Any],
    review_rows: list[Any],
    strategy_catalog: list[dict[str, Any]],
) -> dict[str, Any]:
    analytics = build_history_page_analytics(...)
    return {
        "overview_cards": _present_history_overview_cards(analytics["overview"]),
        "window_metrics": _present_window_metrics(analytics["window_metrics"]),
        "history_rows": _present_history_rows(analytics["history_items"], strategy_catalog),
    }
```

- [ ] **Step 5: Update the route to pass the new page view**

```python
@router.get("/history", response_class=HTMLResponse)
def history_page(request: Request):
    page_view = _history_page_view()
    return templates.TemplateResponse(
        request,
        "history.html",
        {"history_view": page_view},
    )
```

- [ ] **Step 6: Re-run the focused web-route tests**

Run: `python -m pytest tests/test_web_routes.py -q`
Expected: `/history` assertions now pass while other existing failures guide the remaining tasks.

- [ ] **Step 7: Commit the `/history` wiring**

```bash
git add app/web/routes.py app/web/presenters.py tests/test_web_routes.py
git commit -m "feat: wire analytics into history page"
```

### Task 4: Feed lifecycle analytics into `/stocks/{code}` and `/reviews`

**Files:**
- Modify: `app/web/routes.py`
- Modify: `app/web/presenters.py`
- Modify: `tests/test_web_routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Add failing stock-detail and review-page assertions**

```python
def test_stock_detail_page_shows_lifecycle_summary(tmp_path, monkeypatch):
    response = get(create_app(), "/stocks/000001.SZ")

    assert "推荐后表现" in response.text
    assert "当前状态" in response.text
    assert "最大回撤" in response.text
    assert "历史同票记录" in response.text


def test_reviews_page_shows_review_overview_cards(tmp_path, monkeypatch):
    response = get(create_app(), "/reviews")

    assert "复盘概览" in response.text
    assert "成功" in response.text
    assert "平均收益" in response.text
```

- [ ] **Step 2: Run the focused web-route tests and confirm failure**

Run: `python -m pytest tests/test_web_routes.py -q`
Expected: FAIL because the stock-detail and review templates do not yet render analytics sections.

- [ ] **Step 3: Load position, snapshot, and review rows for stock detail**

```python
position_rows = conn.execute(
    """
    select id, stock_code, stock_name, strategy_bundle, open_trade_date, current_status,
           close_trade_date, close_action, close_reason, is_closed
    from recommendation_positions
    where stock_code = ?
    order by open_trade_date desc, id desc
    """,
    (stock_code,),
).fetchall()
```

- [ ] **Step 4: Add stock-detail and review presenter builders**

```python
def build_stock_detail_view(...):
    analytics = build_stock_detail_analytics(...)
    return {
        ...existing_blocks,
        "lifecycle_summary": _present_lifecycle_summary(analytics["lifecycle_summary"]),
        "recommendation_history": _present_same_stock_history(analytics["recommendation_history"]),
    }


def build_reviews_page_view(review_rows: list[Any]) -> dict[str, Any]:
    overview = build_review_overview_metrics(review_rows)
    return {
        "overview_cards": _present_review_overview_cards(overview),
        "review_rows": build_review_rows(review_rows),
    }
```

- [ ] **Step 5: Update `/reviews` to pass a page view instead of only rows**

```python
@router.get("/reviews", response_class=HTMLResponse)
def reviews_page(request: Request):
    return templates.TemplateResponse(
        request,
        "reviews.html",
        {"review_view": _review_page_view()},
    )
```

- [ ] **Step 6: Re-run the focused web-route tests**

Run: `python -m pytest tests/test_web_routes.py -q`
Expected: PASS for the new route-level expectations.

- [ ] **Step 7: Commit the stock-detail and review wiring**

```bash
git add app/web/routes.py app/web/presenters.py tests/test_web_routes.py
git commit -m "feat: wire lifecycle analytics into detail and review pages"
```

## Chunk 3: Template And Styling Delivery

### Task 5: Render the new history analytics blocks

**Files:**
- Modify: `app/templates/history.html`
- Modify: `app/static/css/app.css`
- Modify: `tests/test_web_routes.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Add failing markup assertions if they are still missing**

```python
assert "跟踪中数量" in response.text
assert "观察窗表现" in response.text
assert "待复盘" in response.text
```

- [ ] **Step 2: Run the focused web-route test slice**

Run: `python -m pytest tests/test_web_routes.py::test_history_page_shows_overview_cards_and_window_metrics -q`
Expected: FAIL until the template renders the new sections.

- [ ] **Step 3: Add overview cards and window-metric sections to `history.html`**

```html
<section class="analytics-overview-grid">
  {% for card in history_view.overview_cards %}
  <article class="analytics-card">
    <p class="analytics-card__label">{{ card.label }}</p>
    <strong class="analytics-card__value">{{ card.value }}</strong>
    <p class="analytics-card__hint">{{ card.hint }}</p>
  </article>
  {% endfor %}
</section>

<section class="window-metrics-panel">
  <h2>观察窗表现</h2>
  ...
</section>
```

- [ ] **Step 4: Add matching CSS**

```css
.analytics-overview-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 16px;
}

.window-metrics-panel {
  margin-top: 24px;
  padding: 20px;
  border-radius: 18px;
  background: #f6f8fb;
}
```

- [ ] **Step 5: Re-run the focused history test**

Run: `python -m pytest tests/test_web_routes.py::test_history_page_shows_overview_cards_and_window_metrics -q`
Expected: PASS with the new overview content visible.

- [ ] **Step 6: Commit the history template changes**

```bash
git add app/templates/history.html app/static/css/app.css tests/test_web_routes.py
git commit -m "feat: render history analytics overview"
```

### Task 6: Render lifecycle and review summaries

**Files:**
- Modify: `app/templates/stock_detail.html`
- Modify: `app/templates/reviews.html`
- Modify: `app/static/css/app.css`
- Modify: `tests/test_web_routes.py`
- Optional Modify: `README.md`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Run the focused stock-detail and reviews tests**

Run: `python -m pytest tests/test_web_routes.py::test_stock_detail_page_shows_lifecycle_summary tests/test_web_routes.py::test_reviews_page_shows_review_overview_cards -q`
Expected: FAIL until the templates render the new analytics blocks.

- [ ] **Step 2: Add the lifecycle summary block to `stock_detail.html`**

```html
<section class="detail-lifecycle-panel">
  <h2>推荐后表现</h2>
  <dl class="metric-pairs">
    <div><dt>当前状态</dt><dd>{{ detail.lifecycle_summary.status_label }}</dd></div>
    <div><dt>当前/最终收益</dt><dd>{{ detail.lifecycle_summary.return_pct }}</dd></div>
    <div><dt>最大回撤</dt><dd>{{ detail.lifecycle_summary.max_drawdown_pct }}</dd></div>
  </dl>
</section>
```

- [ ] **Step 3: Add same-stock history and review overview blocks**

```html
<section class="same-stock-history">
  <h2>历史同票记录</h2>
  ...
</section>

<section class="analytics-overview-grid">
  {% for card in review_view.overview_cards %}
  <article class="analytics-card">
    <p class="analytics-card__label">{{ card.label }}</p>
    <strong class="analytics-card__value">{{ card.value }}</strong>
  </article>
  {% endfor %}
</section>
```

- [ ] **Step 4: Add CSS for status pills and compact review cards**

```css
.status-pill--tracking { background: #e8f3ff; color: #0b62d6; }
.status-pill--closed { background: #eaf7ec; color: #16794f; }
.status-pill--pending { background: #fff4e8; color: #b54708; }
```

- [ ] **Step 5: If needed, add one short README note**

Add one short note only if necessary:
- `/history` now shows portfolio-style recommendation tracking
- `/reviews` is the place for already closed recommendations

- [ ] **Step 6: Re-run the focused stock-detail/reviews tests**

Run: `python -m pytest tests/test_web_routes.py::test_stock_detail_page_shows_lifecycle_summary tests/test_web_routes.py::test_reviews_page_shows_review_overview_cards -q`
Expected: PASS with the new lifecycle and review blocks visible.

- [ ] **Step 7: Commit the lifecycle/review template changes**

```bash
git add app/templates/stock_detail.html app/templates/reviews.html app/static/css/app.css tests/test_web_routes.py README.md
git commit -m "feat: render lifecycle and review analytics"
```

## Chunk 4: Verification And Handoff

### Task 7: Run full verification for the analytics slice

**Files:**
- Test: `tests/test_analytics.py`
- Test: `tests/test_web_routes.py`
- Optional Test: `tests/test_backfill_reviews.py`

- [ ] **Step 1: Run the analytics unit tests**

Run: `python -m pytest tests/test_analytics.py -q`
Expected: PASS for matching, overview, lifecycle, and fallback coverage.

- [ ] **Step 2: Run the page-level regression tests**

Run: `python -m pytest tests/test_web_routes.py -q`
Expected: PASS for dashboard, history, stock-detail, reviews, and ops pages.

- [ ] **Step 3: Run any impacted lifecycle/backfill tests**

Run: `python -m pytest tests/test_backfill_reviews.py -q`
Expected: PASS if analytics wiring reused or touched review summary assumptions.

- [ ] **Step 4: Commit any last test fixes**

```bash
git add tests/test_analytics.py tests/test_web_routes.py tests/test_backfill_reviews.py
git commit -m "test: finalize history analytics coverage"
```

### Task 8: Run full suite and refresh project state

**Files:**
- Modify: `docs/implementation/checklist.md`
- Modify: `.codex/context/*` via context-governor helpers

- [ ] **Step 1: Run the full test suite**

Run: `python -m pytest -q`
Expected: PASS with no new regressions.

- [ ] **Step 2: Update the implementation checklist only after verification**

Add evidence for the new history analytics task(s) in `docs/implementation/checklist.md` after the implementation work is fully green.

- [ ] **Step 3: Settle the updated checklist and snapshots**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py --root .`
Expected: refreshed `docs/implementation/checklist.md` and `.codex/context/latest-snapshot.json`.

- [ ] **Step 4: Refresh the resume pack**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\resume_context_governor.py --root .`
Expected: `.codex/context/active-context.md` points at the next unresolved task.

- [ ] **Step 5: Commit the verified feature slice**

```bash
git add .
git commit -m "feat: add history analytics enhancement"
```
