# Implementation Status

## 截止时间

- 日期：`2026-03-17`
- 分支：`codex/prd-dev-next`
- 最近一次全量测试基线：`79 passed`

## 总体判断

项目已经从“可运行的最小闭环”推进到“可交付的 V1 Release Candidate”阶段，当前主链路已经明确：

- `07:40` 使用 `Tushare API` 刷新项目本地市场库。
- `07:50` 只读取本地 `SQLite` 市场库运行前 10 个策略并准备推荐结果。
- `08:00` 只读取应用库里的当日 prepared 结果与 recommendation snapshot 进行飞书推送和 Web 展示。

这意味着现在的数据方案已经不是模糊的“跑的时候临时取数”，而是明确的混合模式：

- 更新阶段：`Tushare API`
- 扫描阶段：本地 `data/market/local_stock_data.db`
- 展示与推送阶段：本地 `data/app/app_state.db` + 同日 recommendation snapshot

同时，本轮已经把“换机部署、常驻运行、日常巡检、失败补跑”和“飞书总览 + 明细批次推送”都落成到代码与测试里，并补齐了面向交付的 release pack 文档：

- `docs/releases/2026-03-17-v1-release-candidate.md`
- `docs/checklists/2026-03-17-v1-go-live-checklist.md`
- `docs/runbooks/2026-03-17-daily-operations-cheatsheet.md`
- `docs/releases/2026-03-17-v1-scope-and-git-boundary.md`

这意味着当前项目已经具备较完整的个人长期运行说明，也形成了一个适合收口的 V1 边界。

## 已完成模块

### 已完成并有测试覆盖

- 项目骨架和 bootstrap
- 数据库初始化
- 策略目录加载
- 动作合并与排序
- 每日任务主链路
- 飞书批量格式化
- 首页与详情/历史/复盘页面
- 分阶段调度与同日 prepared 结果保护
- 健康检查接口中的数据模式与时序暴露
- 换机部署与运维 runbook
- recommendation snapshot 真源
- 飞书 `overview + detail batches` 推送链路
- `ready / empty / blocked / partial` 推送状态与审计
- runtime diagnosis 的 detail-only 推送统计

### 证据

- 最近主要能力对应测试：
  - `tests/test_recommendation_snapshot.py`
  - `tests/test_feishu_client.py`
  - `tests/test_runtime_paths.py`
  - `tests/test_scheduler.py`
  - `tests/test_daily_job.py`
  - `tests/test_runtime_diagnosis.py`
  - `tests/test_api_routes.py`
  - `tests/test_bootstrap_project.py`
- 本轮新增运维文档：
  - `README.md`
  - `docs/runbooks/2026-03-16-cross-machine-deployment-and-operations.md`
  - `docs/releases/2026-03-17-v1-release-candidate.md`
  - `docs/checklists/2026-03-17-v1-go-live-checklist.md`
  - `docs/runbooks/2026-03-17-daily-operations-cheatsheet.md`
  - `docs/releases/2026-03-17-v1-scope-and-git-boundary.md`
  - `docs/superpowers/specs/2026-03-16-feishu-push-enhancement-design.md`
  - `docs/superpowers/plans/2026-03-16-feishu-push-enhancement.md`

## 当前最重要缺口

当前 PRD 内的主链路能力和 V1 交付文档已经补齐，最重要缺口已经从“功能缺口”切换成“收口后的下一步决策”：

### 第一优先级

- 完成最终 Git 收口动作，例如核对当前工作树范围、确认 V1 发布边界、决定是否形成一次正式提交或发布节点。

### 第二优先级

- 如果还要继续做 Phase 2，则应新开一轮需求，而不是继续在 V1 checklist 上隐式追加功能，避免上下文再次漂移。

## 推荐下一步

当前 checklist 已推进到 `T-016`，并已补齐 release pack 文档。推荐下一步不要再盲目追加零散改动，而是在以下两条路径里二选一：

1. 做交付收口：核对 Git 状态、整理最终交付边界、形成 V1 handoff。
2. 做新阶段规划：为 Phase 2 单独写新 PRD / checklist，再继续开发。

## 进度标记规则

后续每完成一个开发批次，都按下面规则更新本文件：

- 更新日期
- 更新分支
- 更新测试结果
- 把“当前最重要缺口”改成新的下一步
- 如有新风险，追加到对应小节
