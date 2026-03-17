# Approved PRD: A-Share Daily Recommendation Web

## Canonical Detail

- Detailed PRD: [2026-03-16-a-share-daily-recommendation-web-prd.md](../prd/2026-03-16-a-share-daily-recommendation-web-prd.md)
- Current implementation status: [2026-03-16-implementation-status.md](../progress/2026-03-16-implementation-status.md)
- Ordered execution checklist: [2026-03-16-ordered-implementation-checklist.md](../checklists/2026-03-16-ordered-implementation-checklist.md)

## Problem

现有 A 股研究、策略、数据库、推送和复盘逻辑分散在多个目录里，缺少一个可以每天稳定运行、可迁移、可解释、可持续复盘的单独项目。

## Goals

- 每天 `08:00` 自动更新数据并运行保留的前 10 个策略。
- 对同一股票输出唯一最终动作：`买入`、`加仓`、`持有`、`减仓`、`卖出`、`观察`。
- 将结果按优先级拆分成每条最多 5 只股票的飞书消息。
- 提供 Web 页面查看当日推荐、单股触发策略、理由分数、图表分析、历史推荐和平仓复盘。
- 通过虚拟仓位持续记录收益、回撤、平仓原因和总结。
- 让项目可以在另一台电脑上独立部署运行。

## Non-Goals

- 不做真实自动下单。
- 不读取个人真实持仓。
- 不做多用户系统。
- 不在 V1 中加入图形化策略编辑器或自动训练。

## Acceptance Criteria

- 前 10 个策略配置可以稳定加载并参与日任务。
- 每日链路能完成“更新数据 -> 跑策略 -> 合并 -> 推送 -> 写入跟踪”。
- 首页、详情页、历史页、复盘页都能打开并展示对应数据。
- 飞书推送支持每条 5 只股票的多条发送。
- 每条推荐都能追溯触发策略和最终动作，并能持续写入收益快照。
- 平仓后可以生成复盘记录。
- 项目目录自身包含部署所需脚本、数据库副本和操作说明。
