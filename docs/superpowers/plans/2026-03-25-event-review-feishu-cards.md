# Event Review Feishu Cards Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `pre_open` and `post_close` news-radar Feishu summary cards that only send for same-day qualifying `important` or `red` events and remain idempotent per day and summary type.

**Architecture:** Reuse the existing news-radar SQLite pipeline. Add a summary-send log plus repository helpers, query same-day event windows from cluster and push tables, build deterministic event-first summaries with core-stock ranking, then format and send one Feishu interactive card per run through scheduled jobs. Keep the website support lightweight by surfacing summary history inside `/news`.

**Tech Stack:** Python 3.11, FastAPI, APScheduler, SQLite, SQLAlchemy metadata bootstrap, requests/httpx, pytest

---

## File Structure

- Modify: `app/db/models.py` for `news_summary_sends`
- Modify: `app/db/init_db.py` for safe SQLite bootstrap
- Modify: `config/settings.py` and `.env.example` for summary schedule and webhook fallback
- Modify: `engine/news_radar/repository.py` and `engine/news_radar/types.py` for summary persistence and shared dataclasses
- Create: `engine/news_radar/summary_queries.py`
- Create: `engine/news_radar/summary_builder.py`
- Create: `engine/news_radar/summary_service.py`
- Modify: `integrations/feishu/client.py`
- Create: `integrations/feishu/news_summary_cards.py`
- Create: `scripts/run_news_summary_job.py`
- Modify: `app/main.py`, `engine/news_radar/queries.py`, `app/web/routes.py`, `app/templates/news.html`
- Create: `tests/test_news_radar_summary_repository.py`
- Create: `tests/test_news_radar_summary_queries.py`
- Create: `tests/test_news_radar_summary_builder.py`
- Create: `tests/test_news_radar_summary_cards.py`
- Create: `tests/test_news_radar_summary_job.py`
- Modify: `tests/test_news_radar_config.py` and `tests/test_web_routes.py`

## Chunk 1: Data Model And Summary Domain

### Task 1: Add summary-send persistence and config primitives

**Files:**
- Modify: `app/db/models.py`
- Modify: `app/db/init_db.py`
- Modify: `config/settings.py`
- Modify: `.env.example`
- Modify: `engine/news_radar/repository.py`
- Modify: `engine/news_radar/types.py`
- Test: `tests/test_news_radar_summary_repository.py`
- Test: `tests/test_news_radar_config.py`

- [ ] **Step 1: Write the failing repository tests**

```python
def test_summary_send_log_records_sent_status(tmp_path: Path):
    repo = NewsRadarRepository(tmp_path / "app.db")
    repo.record_summary_send(
        summary_type="pre_open",
        summary_date="2026-03-25",
        status="sent",
        event_count=2,
        red_count=1,
        important_count=1,
        payload_snapshot='{"title":"盘前命中摘要"}',
    )
    row = repo.get_summary_send("pre_open", "2026-03-25")
    assert row["status"] == "sent"
    assert row["event_count"] == 2
```

```python
def test_summary_send_log_records_skipped_status(tmp_path: Path):
    repo = NewsRadarRepository(tmp_path / "app.db")
    repo.record_summary_send(
        summary_type="pre_open",
        summary_date="2026-03-25",
        status="skipped",
        event_count=0,
    )
    row = repo.get_summary_send("pre_open", "2026-03-25")
    assert row["status"] == "skipped"
```

```python
def test_summary_send_log_allows_retry_after_failed_run(tmp_path: Path):
    repo = NewsRadarRepository(tmp_path / "app.db")
    repo.record_summary_send(
        summary_type="post_close",
        summary_date="2026-03-25",
        status="failed",
        error_message="timeout",
    )
    assert repo.summary_send_can_retry("post_close", "2026-03-25") is True
```

```python
def test_summary_send_log_enforces_one_row_per_summary_type_and_date(tmp_path: Path):
    repo = NewsRadarRepository(tmp_path / "app.db")
    repo.record_summary_send(summary_type="post_close", summary_date="2026-03-25", status="sent")
    with pytest.raises(sqlite3.IntegrityError):
        repo.record_summary_send(summary_type="post_close", summary_date="2026-03-25", status="sent")
```

- [ ] **Step 2: Run the repository tests to verify RED**

Run: `python -m pytest tests/test_news_radar_summary_repository.py -v`
Expected: FAIL because summary-send helpers do not exist yet.

- [ ] **Step 3: Write the failing settings test**

```python
def test_load_settings_reads_news_summary_schedule_and_webhook(monkeypatch):
    monkeypatch.setenv("FEISHU_WEBHOOK", "https://fallback")
    monkeypatch.setenv("NEWS_SUMMARY_PRE_OPEN_TIME", "08:30")
    monkeypatch.setenv("NEWS_SUMMARY_POST_CLOSE_TIME", "15:30")
    monkeypatch.setenv("NEWS_SUMMARY_FEISHU_WEBHOOK", "")
    settings = load_settings()
    assert settings.news_summary_pre_open_time == "08:30"
    assert settings.news_summary_post_close_time == "15:30"
    assert settings.news_summary_feishu_webhook == "https://fallback"
```

- [ ] **Step 4: Run the settings test to verify RED**

Run: `python -m pytest tests/test_news_radar_config.py -k summary -v`
Expected: FAIL because the new settings fields do not exist yet.

- [ ] **Step 5: Implement the minimal persistence and config changes**

```python
class NewsSummarySend(Base):
    __tablename__ = "news_summary_sends"
    __table_args__ = (UniqueConstraint("summary_type", "summary_date", name="uq_news_summary_send_once"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    summary_type: Mapped[str] = mapped_column(String(32), index=True)
    summary_date: Mapped[str] = mapped_column(String(16), index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    event_count: Mapped[int] = mapped_column(Integer, default=0)
    red_count: Mapped[int] = mapped_column(Integer, default=0)
    important_count: Mapped[int] = mapped_column(Integer, default=0)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payload_snapshot: Mapped[str] = mapped_column(Text, default="")
    error_message: Mapped[str] = mapped_column(Text, default="")
```

```python
news_summary_feishu_webhook = (
    os.getenv("NEWS_SUMMARY_FEISHU_WEBHOOK", "").strip()
    or os.getenv("FEISHU_WEBHOOK", "")
)
```

- [ ] **Step 6: Add repository helpers**

```python
def get_summary_send(self, summary_type: str, summary_date: str) -> dict[str, Any] | None: ...
def record_summary_send(self, *, summary_type: str, summary_date: str, status: str, ...) -> int: ...
def summary_send_can_retry(self, summary_type: str, summary_date: str) -> bool: ...
```

- [ ] **Step 7: Run the focused tests to verify GREEN**

Run: `python -m pytest tests/test_news_radar_summary_repository.py tests/test_news_radar_config.py -v`
Expected: PASS

- [ ] **Step 8: Refactor shared summary dataclasses only after GREEN**

```python
@dataclass(slots=True)
class NewsEventSummary:
    cluster_id: int
    title: str
    severity: str
    summary_text: str
    core_stocks: list[str]
```

- [ ] **Step 9: Re-run the focused tests**

Run: `python -m pytest tests/test_news_radar_summary_repository.py tests/test_news_radar_config.py -v`
Expected: PASS

- [ ] **Step 10: Commit**

```bash
git add app/db/models.py app/db/init_db.py config/settings.py .env.example engine/news_radar/repository.py engine/news_radar/types.py tests/test_news_radar_summary_repository.py tests/test_news_radar_config.py
git commit -m "feat: add news summary persistence primitives"
```

### Task 2: Add same-day summary query windows

**Files:**
- Create: `engine/news_radar/summary_queries.py`
- Modify: `engine/news_radar/repository.py`
- Test: `tests/test_news_radar_summary_queries.py`

- [ ] **Step 1: Write the failing pre-open query test**

```python
def test_pre_open_query_only_returns_same_day_new_or_upgraded_hits(tmp_path: Path):
    summary = load_summary_candidates(
        db_path=tmp_path / "app.db",
        summary_type="pre_open",
        now=datetime(2026, 3, 25, 8, 30, tzinfo=ZoneInfo("Asia/Shanghai")),
    )
    assert [event.title for event in summary.events] == ["监管处罚导致停牌"]
```

- [ ] **Step 2: Run the pre-open query test to verify RED**

Run: `python -m pytest tests/test_news_radar_summary_queries.py -k pre_open -v`
Expected: FAIL because `load_summary_candidates` does not exist yet.

- [ ] **Step 3: Write the failing post-close query test**

```python
def test_post_close_query_returns_single_final_block_for_upgraded_event(tmp_path: Path):
    summary = load_summary_candidates(
        db_path=tmp_path / "app.db",
        summary_type="post_close",
        now=datetime(2026, 3, 25, 15, 30, tzinfo=ZoneInfo("Asia/Shanghai")),
    )
    event = summary.events[0]
    assert event.severity == "red"
    assert "升级" in event.push_recall
```

- [ ] **Step 4: Run the post-close query test to verify RED**

Run: `python -m pytest tests/test_news_radar_summary_queries.py -k post_close -v`
Expected: FAIL because the query layer is missing.

- [ ] **Step 5: Implement the minimal query module**

```python
def load_summary_candidates(db_path: str | Path, *, summary_type: str, now: datetime, timezone_name: str = "Asia/Shanghai") -> SummaryCandidateSet:
    # compute local-day window
    # select clusters that first hit or upgraded into important/red in-window
    # attach push recall, linked stocks, source tiers, and strategy intersections
    ...
```

- [ ] **Step 6: Add stock linkage and strategy overlap fields**

Use same-day `daily_merged_recommendations` and `daily_strategy_signals` to enrich linked stocks for ranking.

- [ ] **Step 7: Run the query tests to verify GREEN**

Run: `python -m pytest tests/test_news_radar_summary_queries.py -v`
Expected: PASS

- [ ] **Step 8: Commit**

```bash
git add engine/news_radar/summary_queries.py engine/news_radar/repository.py tests/test_news_radar_summary_queries.py
git commit -m "feat: add news summary query windows"
```

### Task 3: Build deterministic event conclusions and core-stock ranking

**Files:**
- Create: `engine/news_radar/summary_builder.py`
- Modify: `engine/news_radar/types.py`
- Test: `tests/test_news_radar_summary_builder.py`

- [ ] **Step 1: Write the failing conclusion test**

```python
def test_builder_prefers_official_confirmation_language():
    event = build_event_summary(make_candidate(has_official_confirmation=True, severity="red"))
    assert "官方来源确认" in event.summary_text
    assert "核心影响集中在" in event.summary_text
```

- [ ] **Step 2: Run the conclusion test to verify RED**

Run: `python -m pytest tests/test_news_radar_summary_builder.py -k confirmation -v`
Expected: FAIL because `build_event_summary` does not exist yet.

- [ ] **Step 3: Write the failing core-stock ranking test**

```python
def test_builder_ranks_core_stocks_by_density_strategy_overlap_and_upgrade_role():
    event = build_event_summary(make_candidate())
    assert event.core_stocks == ["000001.SZ 平安银行", "600030.SH 中信证券"]
```

- [ ] **Step 4: Run the ranking test to verify RED**

Run: `python -m pytest tests/test_news_radar_summary_builder.py -k core_stock -v`
Expected: FAIL because ranking logic is not implemented.

- [ ] **Step 5: Implement the minimal builder**

```python
def build_event_summary(candidate: SummaryCandidate) -> NewsEventSummary:
    confirmation = _build_confirmation_phrase(candidate)
    stocks = _pick_core_stocks(candidate.linked_stocks)
    summary_text = f"{confirmation}，核心影响集中在{_join_stock_names(stocks)}。"
    return NewsEventSummary(...)
```

- [ ] **Step 6: Add post-close stock-side recap**

```python
def build_stock_side_summary(events: list[NewsEventSummary]) -> list[StockSideSummary]: ...
```

- [ ] **Step 7: Run the builder tests to verify GREEN**

Run: `python -m pytest tests/test_news_radar_summary_builder.py -v`
Expected: PASS

- [ ] **Step 8: Commit**

```bash
git add engine/news_radar/summary_builder.py engine/news_radar/types.py tests/test_news_radar_summary_builder.py
git commit -m "feat: build event-first news summaries"
```

## Chunk 2: Feishu Delivery, Scheduling, And Visibility

### Task 4: Add Feishu interactive card support for summary runs

**Files:**
- Modify: `integrations/feishu/client.py`
- Create: `integrations/feishu/news_summary_cards.py`
- Test: `tests/test_news_radar_summary_cards.py`

- [ ] **Step 1: Write the failing pre-open card test**

```python
def test_render_pre_open_card_outputs_event_first_card_payload():
    card = render_summary_card(make_pre_open_summary())
    assert card["msg_type"] == "interactive"
    assert "盘前命中摘要" in json.dumps(card, ensure_ascii=False)
    assert "监管处罚导致停牌" in json.dumps(card, ensure_ascii=False)
```

- [ ] **Step 2: Run the pre-open card test to verify RED**

Run: `python -m pytest tests/test_news_radar_summary_cards.py -k pre_open -v`
Expected: FAIL because the card renderer does not exist yet.

- [ ] **Step 3: Write the failing post-close card test**

```python
def test_render_post_close_card_includes_stock_side_summary():
    card = render_summary_card(make_post_close_summary())
    payload = json.dumps(card, ensure_ascii=False)
    assert "盘后事件复盘" in payload
    assert "重点个股回顾" in payload
```

- [ ] **Step 4: Run the post-close card test to verify RED**

Run: `python -m pytest tests/test_news_radar_summary_cards.py -k post_close -v`
Expected: FAIL because the evening card renderer is missing.

- [ ] **Step 5: Implement Feishu interactive card formatting and client support**

```python
def send_card(self, card: dict[str, object]) -> bool:
    if not self.webhook:
        return False
    response = requests.post(
        self.webhook,
        json=card,
        timeout=10,
        headers={"Content-Type": "application/json"},
    )
    if response.status_code != 200:
        return False
    payload = response.json()
    return int(payload.get("code", -1)) == 0
```

```python
def render_summary_card(summary: NewsSummaryPayload) -> dict[str, object]:
    return {
        "msg_type": "interactive",
        "card": {"header": {...}, "elements": [...]},
    }
```

- [ ] **Step 6: Run the card tests to verify GREEN**

Run: `python -m pytest tests/test_news_radar_summary_cards.py -v`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add integrations/feishu/client.py integrations/feishu/news_summary_cards.py tests/test_news_radar_summary_cards.py
git commit -m "feat: add feishu summary cards"
```

### Task 5: Add summary orchestration jobs, scheduler wiring, and `/news` history

**Files:**
- Create: `engine/news_radar/summary_service.py`
- Create: `scripts/run_news_summary_job.py`
- Modify: `app/main.py`
- Modify: `engine/news_radar/queries.py`
- Modify: `app/web/routes.py`
- Modify: `app/templates/news.html`
- Test: `tests/test_news_radar_summary_job.py`
- Test: `tests/test_web_routes.py`

- [ ] **Step 1: Write the failing summary job tests**

```python
def test_pre_open_job_sends_once_when_qualifying_events_exist(tmp_path: Path):
    result = run_news_summary_job("pre_open", settings=_settings(tmp_path), now=_dt("2026-03-25T08:30:00+08:00"))
    assert result["status"] == "sent"
    assert result["event_count"] == 2
```

```python
def test_post_close_job_skips_when_no_important_or_red_events_exist(tmp_path: Path):
    result = run_news_summary_job("post_close", settings=_settings(tmp_path), now=_dt("2026-03-25T15:30:00+08:00"))
    assert result["status"] == "skipped"
```

```python
def test_job_does_not_duplicate_successful_send(tmp_path: Path):
    first = run_news_summary_job("post_close", settings=_settings(tmp_path), now=_dt("2026-03-25T15:30:00+08:00"))
    second = run_news_summary_job("post_close", settings=_settings(tmp_path), now=_dt("2026-03-25T15:31:00+08:00"))
    assert first["status"] == "sent"
    assert second["status"] == "skipped_duplicate"
```

- [ ] **Step 2: Run the job tests to verify RED**

Run: `python -m pytest tests/test_news_radar_summary_job.py -v`
Expected: FAIL because the orchestration service and CLI entrypoint do not exist yet.

- [ ] **Step 3: Implement the summary service**

```python
def run_news_summary(summary_type: str, *, settings: AppSettings, now: datetime | None = None, feishu_client: Any | None = None) -> dict[str, Any]:
    # derive local summary_date
    # skip if already sent today
    # load summary candidates
    # record skipped when no events
    # render and send one Feishu card
    # persist sent or failed status
```

- [ ] **Step 4: Add APScheduler jobs and CLI entrypoint**

```python
scheduler.add_job(
    lambda: run_news_summary_job("pre_open"),
    CronTrigger(hour=8, minute=30, timezone="Asia/Shanghai"),
    id="news_radar_pre_open_summary",
    replace_existing=True,
)
```

- [ ] **Step 5: Write the failing `/news` summary history test**

```python
def test_news_page_renders_recent_summary_history(tmp_path: Path, monkeypatch):
    response = client.get("/news")
    assert "摘要推送记录" in response.text
    assert "盘前命中摘要" in response.text
    assert "盘后事件复盘" in response.text
```

- [ ] **Step 6: Run the new web-route test to verify RED**

Run: `python -m pytest tests/test_web_routes.py -k summary_history -v`
Expected: FAIL because the route context and template panel do not exist yet.

- [ ] **Step 7: Implement `/news` summary history support**

Load the latest summary-send rows in `engine/news_radar/queries.py`, pass them through `app/web/routes.py`, and render a compact history/debug panel in `app/templates/news.html`.

- [ ] **Step 8: Run the focused job and web tests to verify GREEN**

Run: `python -m pytest tests/test_news_radar_summary_job.py tests/test_web_routes.py -k "summary or news_page" -v`
Expected: PASS

- [ ] **Step 9: Commit**

```bash
git add engine/news_radar/summary_service.py scripts/run_news_summary_job.py app/main.py engine/news_radar/queries.py app/web/routes.py app/templates/news.html tests/test_news_radar_summary_job.py tests/test_web_routes.py
git commit -m "feat: schedule and surface news summary cards"
```

### Task 6: Run regression verification and integrate the approved webhook locally

**Files:**
- Modify: local `.env` only if present and ignored
- Verify: repository working tree and target branch

- [ ] **Step 1: Set the local summary webhook without committing secrets**

If `.env` exists and is ignored, set:

```dotenv
NEWS_SUMMARY_FEISHU_WEBHOOK=https://open.feishu.cn/open-apis/bot/v2/hook/82a43b1b-905f-41b6-a4f4-4b84f98f8afb
```

If `.env` does not exist, create a local ignored file before writing the webhook. Do not place the webhook into `.env.example` or committed config.

- [ ] **Step 2: Run the summary-focused regression suite**

Run:
`python -m pytest tests/test_news_radar_summary_repository.py tests/test_news_radar_summary_queries.py tests/test_news_radar_summary_builder.py tests/test_news_radar_summary_cards.py tests/test_news_radar_summary_job.py tests/test_news_radar_config.py tests/test_web_routes.py -v`

Expected: PASS

- [ ] **Step 3: Run the existing radar regression suite**

Run:
`python -m pytest tests/test_news_radar_repository.py tests/test_news_radar_pipeline.py tests/test_news_radar_tushare.py tests/test_news_radar_adapters.py tests/test_news_radar_scoring.py -v`

Expected: PASS

- [ ] **Step 4: Smoke-test the new CLI entrypoint**

Run:
- `python scripts/run_news_summary_job.py pre_open`
- `python scripts/run_news_summary_job.py post_close`

Expected:
- JSON output with `status`, `summary_type`, and `summary_date`
- `sent`, `failed`, or `skipped` is recorded in `news_summary_sends`

- [ ] **Step 5: Inspect git status and merge back to `main`**

Run:
- `git status --short`
- `git log --oneline --decorate -5`

Expected:
- only intended files changed
- branch contains the summary-card commits only

- [ ] **Step 6: Commit any final cleanups**

```bash
git add tests/test_news_radar_summary_repository.py tests/test_news_radar_summary_queries.py tests/test_news_radar_summary_builder.py tests/test_news_radar_summary_cards.py tests/test_news_radar_summary_job.py tests/test_news_radar_config.py tests/test_web_routes.py
git commit -m "test: cover news summary card workflow"
```

- [ ] **Step 7: Merge the branch back to `main`**

```bash
git checkout main
git merge --ff-only codex/news-radar-summary-cards
```
