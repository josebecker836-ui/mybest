# A-Share Daily Recommendation Web

单用户 A 股推荐与新闻异动协同面板。

## 现在包含的能力

- 每日推荐任务：保留原有推荐、详情、历史与复盘页面。
- 新闻雷达任务：从公开网络源抓取实时新闻，做去重、聚类和级别判定。
- 飞书推送：`重要` 与 `标红` 新闻都会立即推送到飞书 webhook。
- Web 入口：顶部导航新增 `新闻雷达`，仪表盘也提供新闻入口卡片，独立页面地址为 `/news`。

## 新闻雷达来源

默认来源目录在 `config/news_source_catalog.json`。

当前 starter catalog 已包含混合公网来源：

- `GDELT Global DOC`：JSON API
- `SEC Press Releases`：RSS
- `NASA News Releases`：RSS
- `FDA Recalls`：HTML 列表页

可以继续在该 JSON 中扩展更多公开源，当前适配器支持：

- `rss`
- `json`
- `html`

## 运行方式

安装依赖后可以直接启动 Web：

```bash
uvicorn app.main:app --reload
```

也可以手动执行一次新闻雷达抓取：

```bash
python scripts/run_news_radar_job.py
```

脚本会输出本轮结果摘要，包括：

- `run_status`
- `fetched_source_count`
- `new_item_count`
- `new_cluster_count`
- `push_count`

## 调度行为

- 每日推荐任务继续按 `DAILY_PUSH_TIME` 注册。
- 新闻雷达任务在 `NEWS_RADAR_ENABLED=true` 时注册为独立定时任务 `news_radar_poll`。
- 默认每 `3` 分钟抓取一次。
- 同一事件在冷却窗口内不会重复推送，但如果级别从 `重要` 升级到 `标红`，会立即再次推送。

## 环境变量

示例配置见 `.env.example`。

新闻雷达相关的关键变量：

- `FEISHU_WEBHOOK`
- `NEWS_RADAR_ENABLED`
- `NEWS_RADAR_POLL_INTERVAL_MINUTES`
- `NEWS_RADAR_PUSH_COOLDOWN_MINUTES`
- `NEWS_RADAR_SOURCE_CATALOG_PATH`
- `NEWS_RADAR_HTTP_TIMEOUT_SECONDS`
- `NEWS_RADAR_CLUSTER_SIMILARITY_THRESHOLD`

## 文档

- `docs/specs/2026-03-25-global-news-radar-design.md`
- `docs/plans/2026-03-25-global-news-radar.md`
