# V1 Release Candidate Pack Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a V1 release-candidate documentation pack so the current project can be deployed, validated, and operated as a stable personal daily-recommendation system.

**Architecture:** Keep the implementation documentation-only. Add four focused deliverables for release notes, go-live validation, daily operations, and V1 scope boundaries, then wire them into the existing README and project context so future sessions have one clear handoff path.

**Tech Stack:** Markdown docs, existing README/runbooks, context-governor artifacts, pytest verification

---

## File Map

- Create: `docs/releases/2026-03-17-v1-release-candidate.md`
  - V1 release overview and master entry for the delivery pack.
- Create: `docs/checklists/2026-03-17-v1-go-live-checklist.md`
  - Step-by-step deployment and first-run validation checklist.
- Create: `docs/runbooks/2026-03-17-daily-operations-cheatsheet.md`
  - Short daily operator guide for routine checks and recovery actions.
- Create: `docs/releases/2026-03-17-v1-scope-and-git-boundary.md`
  - Defines what belongs to V1 and what should move to Phase 2.
- Modify: `README.md`
  - Add a V1 release-candidate entry point to the existing docs index and current-status area.
- Modify: `docs/implementation/checklist.md`
  - Register the new delivery-pack task with a stable task ID and evidence once the docs land.
- Modify: `docs/progress/2026-03-16-implementation-status.md`
  - Refresh “current gap” and “recommended next step” after the release pack exists.

## Chunk 1: Write The Four Delivery Docs

### Task 1: Add the V1 release overview document

**Files:**
- Create: `docs/releases/2026-03-17-v1-release-candidate.md`
- Test: visual/manual doc review

- [ ] **Step 1: Draft the release overview structure**

```md
# V1 Release Candidate

## 版本目标
## 已完成能力
## 每日运行主链路
## 当前验证结果
## 已知限制
## 文档入口
```

- [ ] **Step 2: Fill the release overview with current project facts**

Use only current validated facts, including:

- `07:40 -> 07:50 -> 08:00`
- `overview + detail batches`
- `python -m pytest -q -> 79 passed`
- single-user / no broker / no real holdings limits

- [ ] **Step 3: Manually review the document for overlap and missing entry links**

Check that it answers:

1. What this version is
2. What it already does
3. What still is not included
4. Where to go next for validation and operations

### Task 2: Add the go-live checklist

**Files:**
- Create: `docs/checklists/2026-03-17-v1-go-live-checklist.md`
- Test: visual/manual doc review

- [ ] **Step 1: Write the checklist as executable checkboxes**

```md
- [ ] Python 3.11+ available
- [ ] `.env` configured
- [ ] market/app DB files exist
- [ ] `python -m pytest -q` passes
- [ ] `scripts\windows\run-web.bat` starts
- [ ] `/`, `/ops`, `/api/health` all respond
```

- [ ] **Step 2: Add first-run validation and push verification steps**

Include checks for:

1. `scripts\windows\health-check.bat`
2. `python scripts/run_daily_job.py`
3. Feishu receives `overview + detail`
4. `install-startup-task.bat` succeeds

- [ ] **Step 3: Manually review the checklist for ordering**

Make sure the sequence flows from environment setup to first-run validation to long-running startup.

### Task 3: Add the daily operations cheatsheet

**Files:**
- Create: `docs/runbooks/2026-03-17-daily-operations-cheatsheet.md`
- Test: visual/manual doc review

- [ ] **Step 1: Draft the shortest useful daily workflow**

```md
## 每日必看
## 异常先看哪里
## 漏跑补救
## 回补复盘
## 今日不执行条件
```

- [ ] **Step 2: Fill in concrete commands, pages, and fields**

Reference only existing project surfaces:

- `/`
- `/ops`
- `/api/health`
- `scripts\windows\health-check.bat`
- `python scripts/run_daily_job.py`
- `python scripts/backfill_reviews.py`

- [ ] **Step 3: Manually review for brevity**

Cut anything that belongs in the long-form runbook instead of the daily cheat sheet.

### Task 4: Add the V1 scope and Git boundary document

**Files:**
- Create: `docs/releases/2026-03-17-v1-scope-and-git-boundary.md`
- Test: visual/manual doc review

- [ ] **Step 1: Draft the V1 in-scope vs out-of-scope structure**

```md
## V1 纳入范围
## V1 未纳入范围
## 当前建议发布边界
## Phase 2 进入条件
## Git 收口建议
```

- [ ] **Step 2: Fill the document using current PRD boundaries**

Keep it aligned with the approved PRD:

- in scope: local DB, top-10 strategies, Feishu push, Web pages, review tracking
- out of scope: broker integration, real holdings, multi-user, auto-training, UI strategy editor

- [ ] **Step 3: Manually review for boundary drift**

Confirm the document does not accidentally introduce new feature commitments.

## Chunk 2: Wire The Delivery Pack Into Existing Docs

### Task 5: Update README to point to the release pack

**Files:**
- Modify: `README.md`
- Test: visual/manual doc review

- [ ] **Step 1: Add the new release-pack links to the docs index**

Insert links for:

- `docs/releases/2026-03-17-v1-release-candidate.md`
- `docs/checklists/2026-03-17-v1-go-live-checklist.md`
- `docs/runbooks/2026-03-17-daily-operations-cheatsheet.md`
- `docs/releases/2026-03-17-v1-scope-and-git-boundary.md`

- [ ] **Step 2: Add a short “release candidate” note in the current-status section**

Example content:

```md
- V1 Release Candidate 交付包已补齐，可用于换机部署、上线验收和日常巡检
```

- [ ] **Step 3: Manually review README for duplication**

Make sure README remains a hub, not a copy of every new document.

### Task 6: Register the new task in the implementation checklist

**Files:**
- Modify: `docs/implementation/checklist.md`
- Test: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py --root .`

- [ ] **Step 1: Add a new task after T-015**

Use a stable ID and concise acceptance criteria, for example:

```md
### T-016
- Title: Package the current project as a V1 release candidate
- Status: in_progress
- Phase: operations
- Depends On: T-015
```

- [ ] **Step 2: Add evidence placeholders for the four new documents and README**

- [ ] **Step 3: Run checklist settlement**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py --root .`
Expected: PASS and regenerate `.codex/context` artifacts without duplicate or cyclic task errors

## Chunk 3: Refresh Progress And Resume State

### Task 7: Refresh progress summary after the release pack lands

**Files:**
- Modify: `docs/progress/2026-03-16-implementation-status.md`
- Test: visual/manual doc review

- [ ] **Step 1: Update the “current gap” section**

Shift the summary from “needs delivery pack” to the next real decision:

1. finalize release handoff
2. choose whether to open a Phase 2 PRD

- [ ] **Step 2: Update the “recommended next step” section**

Make it clear that the next move is either:

1. finalize Git/release handoff
2. open a new planning cycle for Phase 2

- [ ] **Step 3: Manually review for consistency with README and release docs**

### Task 8: Refresh resume context after the new task is settled

**Files:**
- Modify: `.codex/context/*` via generator scripts
- Test: generated outputs

- [ ] **Step 1: Run resume refresh**

Run: `python C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\resume_context_governor.py --root .`
Expected: `active-context.md` points to `T-016` while in progress, or the next follow-up if marked done

- [ ] **Step 2: Read back the refreshed active context**

Run: `cmd /c type .codex\context\active-context.md`
Expected: current task and next candidates reflect the new release-pack work

## Chunk 4: Verify The Delivery Pack

### Task 9: Run final verification and inspect the worktree

**Files:**
- Test: `python -m pytest -q`
- Test: `git status --short`

- [ ] **Step 1: Run the full test suite**

Run: `python -m pytest -q`
Expected: PASS with the existing `79 passed` baseline or better

- [ ] **Step 2: Review the release-pack docs as a connected set**

Confirm:

1. release doc points to checklist and cheatsheet
2. README points to the release doc
3. scope doc does not promise Phase 2 work

- [ ] **Step 3: Check the worktree**

Run: `git status --short`
Expected: only intended doc/context changes are added for this slice
