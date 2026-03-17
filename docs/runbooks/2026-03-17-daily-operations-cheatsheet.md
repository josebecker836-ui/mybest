# Daily Operations Cheatsheet

这份速查卡只保留每天真正会用到的动作。看不懂时再回到长篇 runbook。

## 每日必看

每天盘前或 `08:00` 前后，按这个顺序检查：

1. 打开 `/` 看“今日运行概览”
2. 打开 `/ops` 看三类任务状态和最近异常
3. 查看 `/api/health` 是否仍为可执行状态
4. 看飞书是否收到总览和明细

重点字段只盯这几个就够了：

- `latest_trade_date`
- `today_recommendation_count`
- `today_push_batch_count`
- `recent_error`
- `market_data_update`
- `daily_strategy_scan`
- `daily_recommendation_push`

## 异常先看哪里

优先级按下面顺序排查：

1. `/ops`
2. `/api/health`
3. `scripts\windows\health-check.bat`

常见定位方式：

- 页面打不开：先确认 `scripts\windows\run-web.bat` 是否还在运行
- 健康状态异常：先看数据库路径、`latest_trade_date` 和 `recent_error`
- 飞书没收到：先看 `/ops` 里的推送状态，再看 `FEISHU_WEBHOOK`
- 首页没推荐：先区分是“正常无信号”还是“扫描被阻断”

## 漏跑补救

如果当天 `07:40 -> 07:50 -> 08:00` 某一步漏跑，最直接的补救是：

```bat
python scripts/run_daily_job.py
```

如果只想补某一段，可以在 `/ops` 页面手动触发，或调用对应接口：

- `POST /api/jobs/market-update`
- `POST /api/jobs/strategy-scan`
- `POST /api/jobs/push`

## 回补复盘

如果历史收益、持有表现或平仓复盘缺失，执行：

```bat
python scripts/backfill_reviews.py
```

然后重点查看：

- `/history`
- `/reviews`
- 个股详情页中的历史推荐与分析区块

## 今日不执行条件

下面这些情况出现时，不要直接根据今天的推荐去做操作，应该先修复后再重跑：

- `/api/health` 明确显示 `degraded` 或阻断信息
- `latest_trade_date` 明显落后于应有交易日
- `行情更新` 成功但市场库没有真正更新
- `策略扫描` 状态不是成功完成
- 飞书只有总览没有明细，且系统显示 `partial` 或失败
- `/ops` 中存在明确的 `recent_error`

一句话原则：

先确认“数据新鲜 + 扫描成功 + 推送一致”，再看当天推荐。

