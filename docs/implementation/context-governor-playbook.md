# Context Governor Playbook

Keep human-readable planning files in `docs/implementation/` and machine state in `.codex/context/`.
Treat `.codex/context/latest-snapshot.json` as the settlement point before starting or ending a session.

## Daily Loop
1. Before work, run `python "C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\resume_context_governor.py" --root .`.
2. Start from `.codex/context/active-context.md`, check `.codex/context/resume-manifest.json`, then copy `.codex/context/next-session-prompt.md` into the next Codex session.
3. In `.codex/context/active-context.md`, obey the `Context Gate`: read `Read Now`, stop at `Stop Reading After`, and widen only through `Next Allowed Reads`.
4. After rewriting `docs/implementation/checklist.md`, run `python "C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py" --root .`.
5. After a task changes status, run `python "C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\sync_progress_context_governor.py" --root . --task T-001 --status done --evidence shipped-checklist`.
6. Before stopping, run `python "C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\closeout_context_governor.py" --root .`.

## Files To Trust First
- `.codex/context/active-context.md`
- `.codex/context/resume-manifest.json` (resume-only observability output; refreshed by `resume_context_governor.py`)
- `.codex/context/session-delta.md`
- `.codex/context/history-rollup.md`
- `.codex/context/budget-report.md`
- `.codex/context/latest-snapshot.json` (settled fallback)
- `.codex/context/resume-pack.md` (auxiliary current-task recap)
- `.codex/context/next-session-prompt.md`
- `docs/implementation/checklist.md`
- `docs/implementation/current-graph.mmd`

## Reset Or Bootstrap
- First run: `python "C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\init_context_governor.py" --root .`
- Replace generated starters: `python "C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\init_context_governor.py" --root . --overwrite`
- Re-settle a rewritten checklist: `python "C:\Users\WeiZhaoyuan\.codex\skills\context-governor\scripts\settle_checklist_context_governor.py" --root .`

## Minimal Resume Order
- Start with `.codex/context/active-context.md`.
- Use `.codex/context/resume-manifest.json` to inspect `recommended_files_to_read`, the current context level, and the next widening step.
- In the `Context Gate`, read `Read Now`, stop at `Stop Reading After`, and widen only through `Next Allowed Reads`.
- Treat `.codex/context/session-delta.md` as the first widening step.
- Read `.codex/context/history-rollup.md` only after `.codex/context/session-delta.md` when broader recent history still matters.
- Check `.codex/context/budget-report.md` before widening to `.codex/context/latest-snapshot.json`.
- Read `.codex/context/latest-snapshot.json` only when the active slice is insufficient or structurally ambiguous.
- Use `.codex/context/resume-pack.md` only as an auxiliary current-task recap, not as part of the primary widening ladder.

## Working Rule
- Do not re-paste the full PRD unless the narrow context cannot answer the current task safely.
- If you changed task structure in the checklist, settle the checklist before syncing individual task progress.
- When you finish or block a task, update the hidden state with evidence and refresh the settled outputs.
- Keep task IDs stable so the checklist, graph, and snapshot keep pointing to the same work item.
- Check `.codex/context/budget-report.md` when you want to quantify how much resume context the narrow path is saving.
- Check `.codex/context/sync-history.ndjson` when you need the append-only trail of resume, sync, and closeout events.
