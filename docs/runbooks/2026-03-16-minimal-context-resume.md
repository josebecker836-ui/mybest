# Minimal Context Resume

## 目标

当下次需要继续开发时，用最小上下文恢复到可执行状态，不用重新读完整个项目。

## 必看顺序

1. 先看 `.codex/context/active-context.md`
2. 再看 `.codex/context/session-delta.md`
3. 如仍不够，再看 `.codex/context/latest-snapshot.json`
4. 再看 `README.md`
5. 再看 `docs/prd/approved-prd.md`
6. 如需系统结构，再看 `docs/architecture/2026-03-16-system-dependency-and-flow.md`
7. 如需详细实施细节，再看 `docs/plans/2026-03-14-a-share-daily-recommendation-web.md`

## 当前仓库与关键路径

- 主项目：`D:\APP\G\a_share_daily_recommendation_web`
- 当前隔离 worktree：`C:\Users\WeiZhaoyuan\.config\superpowers\worktrees\a_share_daily_recommendation_web\codex\prd-dev-next`
- 市场数据库源：`D:\APP\D\local_stock_data.db`
- 更新脚本源：`D:\APP\D\update_data_60days.py`

## 恢复开发时的最小命令

```bat
git -C D:\APP\G\a_share_daily_recommendation_web status -sb
git -C C:\Users\WeiZhaoyuan\.config\superpowers\worktrees\a_share_daily_recommendation_web\codex\prd-dev-next status -sb
python -m pytest -q
```

## 当前事实

- 当前基线测试通过，结果是 `18 passed`。
- 当前运维和回补能力已经补齐。
- `.codex/context` 已经初始化，可作为下次恢复的第一入口。
- 当前优先级最高的是“数据更新失败时不要继续正常推送”的保护路径。

## 恢复执行流程

1. 确认 worktree 分支干净。
2. 跑一次测试，确保基线仍然是绿的。
3. 打开 `.codex/context/active-context.md` 看当前任务和最小读取集合。
4. 如 active context 不够，再依次放宽到 `session-delta.md` 和 `latest-snapshot.json`。
5. 严格按 TDD 写下一个失败测试。
6. 只做一个小步，跑红、写实现、跑绿。
7. 完成后更新进度文档和 `.codex/context`。

## 如果要重新创建 worktree

建议规则：

- 分支前缀统一用 `codex/`
- 不直接在 `main` 上开发
- 新任务开始前先跑基线测试

## 当前推荐的下一任务

为每日任务补上“更新数据失败 -> 失败返回/异常提醒/不继续正常推送”的回归测试和实现。
