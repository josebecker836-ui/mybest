# Top 20 Monthly And Daily Strategy Pools Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement top-20 strategy selection that splits monthly fixed-day buy strategies into a separate monthly portfolio while keeping daily recommendations limited to the non-monthly subset inside the same top 20.

**Architecture:** Make the registry layer the source of truth for deterministic top-20 selection and pool partitioning. Then have the signal runner consume explicit `daily_pool` and `monthly_portfolio` views, keep daily persistence limited to the daily pool, and expose monthly pool metadata without mixing it into daily recommendation ranking.

**Tech Stack:** Python 3.11, pytest, SQLite, FastAPI support code, JSON strategy catalog

---

## Chunk 1: Strategy Pool Definition

### Task 1: Add deterministic top-20 split behavior to the registry

**Files:**
- Modify: `config/settings.py`
- Modify: `engine/strategy_registry.py`
- Modify: `tests/test_strategy_registry.py`

- [ ] **Step 1: Write the failing tests**

```python
from pathlib import Path
import json


def test_strategy_registry_sorts_truncates_and_splits_top_twenty(tmp_path: Path):
    from engine.strategy_registry import StrategyRegistry

    payload = []
    for index in range(25):
        payload.append(
            {
                "strategy_id": f"strategy_{index:02d}",
                "strategy_name": f"Strategy {index:02d}",
                "buy_rule_text": "rule",
                "sell_rule_text": "rule",
                "enabled": True,
                "priority_weight": float(100 - index),
                "buy_kind": "month_trigger" if index % 4 == 0 else "two_day",
                "sell_kind": "double_ma",
                "params": {},
            }
        )

    catalog = tmp_path / "strategy_catalog.json"
    catalog.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    registry = StrategyRegistry.load_from_file(catalog)

    top_twenty = registry.top_ranked(limit=20)
    monthly = registry.monthly_portfolio(limit=20)
    daily = registry.daily_pool(limit=20)

    assert len(top_twenty) == 20
    assert all(item.enabled for item in top_twenty)
    assert [item.strategy_id for item in top_twenty[:3]] == ["strategy_00", "strategy_01", "strategy_02"]
    assert all(item.buy_kind == "month_trigger" for item in monthly)
    assert all(item.buy_kind != "month_trigger" for item in daily)
    assert len(monthly) + len(daily) == 20
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_strategy_registry.py -v`

Expected: FAIL because `StrategyRegistry` does not yet expose deterministic `top_ranked`, `monthly_portfolio`, or `daily_pool` helpers.

- [ ] **Step 3: Write the minimal implementation**

Implement:

- `AppSettings.strategy_top_n` with default `20`
- optional monthly-buy-kind parsing in `config/settings.py`
- deterministic ranking in `StrategyRegistry`
- explicit `top_ranked(limit)`, `monthly_portfolio(limit)`, and `daily_pool(limit)` methods
- stable tie-breaking by `priority_weight` then `strategy_id`

- [ ] **Step 4: Run the test to verify it passes**

Run: `pytest tests/test_strategy_registry.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config/settings.py engine/strategy_registry.py tests/test_strategy_registry.py
git commit -m "feat: split ranked strategies into daily and monthly pools"
```

### Task 2: Expand the production catalog from 10 to 20 ranked strategies

**Files:**
- Modify: `config/strategy_catalog.json`
- Modify: `tests/test_strategy_registry.py`

- [ ] **Step 1: Write the failing production-catalog assertion**

```python
def test_production_strategy_catalog_builds_top_twenty_with_monthly_split():
    from pathlib import Path
    from engine.strategy_registry import StrategyRegistry

    registry = StrategyRegistry.load_from_file(Path("config") / "strategy_catalog.json")

    top_twenty = registry.top_ranked(limit=20)
    monthly = registry.monthly_portfolio(limit=20)
    daily = registry.daily_pool(limit=20)

    assert len(top_twenty) == 20
    assert len(monthly) == 6
    assert len(daily) == 14
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_strategy_registry.py -v`

Expected: FAIL because the checked-in catalog currently contains only 10 strategies.

- [ ] **Step 3: Update the production catalog**

Add the missing top-20 strategies from the approved ranking report:

- `buy_week_month_default__sell_break_20`
- `buy_week_month_default__sell_break_xdbk_20`
- `buy_sd_break_20__sell_double_ma_5_60`
- `buy_week_month_default__sell_atr_stop`
- `buy_two_day__sell_break_20`
- `buy_two_day__sell_break_xdbk_20`
- `buy_sd_break_20__sell_close_atr`
- `buy_two_day__sell_pre_atr`
- `buy_break_20__sell_break_20`
- `buy_break_20__sell_break_xdbk_20`

Use `buy_kind == "month_trigger"` for the six monthly strategies so the split remains metadata-driven.

- [ ] **Step 4: Run the test to verify it passes**

Run: `pytest tests/test_strategy_registry.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config/strategy_catalog.json tests/test_strategy_registry.py
git commit -m "feat: promote production catalog to ranked top 20"
```

## Chunk 2: Execution Path Separation

### Task 3: Make signal scans consume explicit daily and monthly pools

**Files:**
- Modify: `engine/signal_runner.py`
- Create: `tests/test_signal_runner.py`

- [ ] **Step 1: Write the failing scan tests**

```python
def test_run_daily_strategy_scan_excludes_monthly_buy_strategies(tmp_path: Path):
    signals = run_daily_strategy_scan(
        market_db_path=market_db,
        strategy_catalog_path=catalog_path,
        trade_date="20260331",
        strategy_top_n=20,
    )
    assert signals
    assert all(signal.strategy_id != "monthly_only" for signal in signals)


def test_run_monthly_strategy_scan_returns_only_monthly_portfolio(tmp_path: Path):
    signals = run_monthly_strategy_scan(
        market_db_path=market_db,
        strategy_catalog_path=catalog_path,
        trade_date="20260331",
        strategy_top_n=20,
    )
    assert signals
    assert all(signal.strategy_id == "monthly_only" for signal in signals)
```

- [ ] **Step 2: Run the new test file and verify it fails**

Run: `pytest tests/test_signal_runner.py -v`

Expected: FAIL because there is no monthly scan entry point and the daily scan still loops over every enabled strategy.

- [ ] **Step 3: Write the minimal implementation**

Implement:

- `run_daily_strategy_scan(..., strategy_top_n=20, monthly_buy_kinds=...)`
- `run_monthly_strategy_scan(..., strategy_top_n=20, monthly_buy_kinds=...)`
- signal-runner usage of `registry.daily_pool(...)` and `registry.monthly_portfolio(...)`
- support for any newly introduced buy kind needed by the added top-20 catalog entries
- optional `strategy_pool` metadata on `StrategySignal` if needed to keep downstream handling explicit

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/test_signal_runner.py tests/test_strategy_registry.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add engine/signal_runner.py tests/test_signal_runner.py tests/test_strategy_registry.py
git commit -m "feat: separate daily and monthly strategy scan paths"
```

### Task 4: Keep daily-job output daily-only while surfacing pool metadata

**Files:**
- Modify: `scripts/run_daily_job.py`
- Modify: `tests/test_daily_job.py`
- Modify: `docs/specs/2026-03-14-a-share-daily-recommendation-web-design.md`

- [ ] **Step 1: Write the failing integration assertions**

```python
def test_daily_job_reports_daily_and_monthly_pool_sizes(tmp_path: Path, monkeypatch):
    result = mod.run_daily_job()
    assert result["daily_pool_size"] == 14
    assert result["monthly_pool_size"] == 6
    assert "monthly_signal_count" in result
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_daily_job.py -v`

Expected: FAIL because `run_daily_job()` does not yet report pool metadata and has no separate monthly scan path.

- [ ] **Step 3: Write the minimal implementation**

Implement:

- daily job loading of `strategy_top_n` and monthly-buy-kind config
- daily scan persistence limited to the daily pool
- separate monthly scan invocation that does not feed daily merge/push logic
- `daily_pool_size`, `monthly_pool_size`, and `monthly_signal_count` fields in the returned job summary
- design-doc wording updates from `top 10` to `top 20`, plus explicit monthly-portfolio versus daily-pool wording

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/test_daily_job.py tests/test_signal_runner.py tests/test_strategy_registry.py -v`

Expected: PASS

- [ ] **Step 5: Run the full regression suite**

Run: `pytest`

Expected: PASS with the existing warning profile unchanged or improved.

- [ ] **Step 6: Commit**

```bash
git add scripts/run_daily_job.py tests/test_daily_job.py docs/specs/2026-03-14-a-share-daily-recommendation-web-design.md
git commit -m "feat: keep daily recommendations within non-monthly top 20"
```

Plan complete and saved to `docs/superpowers/plans/2026-03-25-top20-monthly-daily-strategy-pools.md`. Continue by executing the tasks in order with TDD.
