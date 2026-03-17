# Cross-Machine Deployment And Operations Runbook

## 1. 适用范围

这份 runbook 面向当前的个人部署场景：

- 使用 `Windows` 为主
- 每天早上自动执行 `07:40 -> 07:50 -> 08:00`
- 会把项目迁移到另一台电脑继续跑
- 结果主要通过飞书接收，同时需要能在 Web 页面直接排查运行情况

## 2. 当前推荐形态

这套项目现在采用单机单进程形态：

- 常驻入口：`python scripts/run_web.py`
- 定时器：应用内 `APScheduler`
- 运行链路：
  - `07:40` 行情更新
  - `07:50` 策略扫描
  - `08:00` 飞书推送

这样做的好处：

- 不需要维护 3 个系统级定时任务
- Web、调度、飞书推送、运行状态页面共用一个进程
- 换机时只要迁移代码、`.env` 和 SQLite 数据库

## 3. 数据来源与执行时机

当前数据链路已经固定：

1. `07:40` 使用 `Tushare API` 更新本地市场库 `data/market/local_stock_data.db`
2. `07:50` 只扫描本地市场库，执行保留策略并写入应用库 `data/app/app_state.db`
3. `08:00` 只读取应用库中当天已准备好的推荐结果，拆批推送到飞书

因此运行方式不是：

- 不是每次打开页面临时跑策略
- 不是推送时直接调用 API 动态计算

而是：

- 更新阶段依赖外部 API
- 扫描阶段依赖本地 SQLite
- 推送与页面展示都读取应用库落地结果

## 4. 运维查看入口

### 4.1 首页 `/`

首页现在包含“今日运行概览”，用于快速确认：

- `行情更新`
- `策略扫描`
- `飞书推送`

每张卡片都会展示：

- 任务状态
- 对应运行日
- 交易日
- 最近一条任务说明

### 4.2 运维控制台 `/ops`

`/ops` 是更完整的操作页面，适合你每天 08:00 前后检查：

- 今日任务状态表
- 最新运行日 / 最新交易日
- 今日推荐数量
- 今日飞书推送批次数
- 行情库 / 应用库路径与存在状态
- 最近异常
- 手动执行入口

### 4.3 API

如果你要脚本化检查，也可以直接调用：

- `GET /api/health`
- `GET /api/ops/runtime`
- `POST /api/jobs/market-update`
- `POST /api/jobs/strategy-scan`
- `POST /api/jobs/push`
- `POST /api/jobs/backfill-reviews`
- `POST /api/jobs/daily-run`

## 5. Windows 辅助脚本

项目根目录下新增了 `scripts/windows/`：

- `bootstrap.bat`
  - 安装依赖
  - 若 `.env` 缺失则自动从 `.env.example` 复制
- `run-web.bat`
  - 从项目根目录启动 `python scripts/run_web.py`
- `install-startup-task.bat`
  - 注册一个 Windows 开机自启任务，目标为 `run-web.bat`
- `health-check.bat`
  - 读取 `/api/health` 和 `/api/ops/runtime`，打印可读摘要
- `export-deploy-bundle.bat`
  - 导出一份可换机迁移的部署包

## 6. 新机器部署步骤

### 6.1 复制项目

推荐优先保留这些内容：

- 整个项目代码目录
- `.env`
- `data/market/local_stock_data.db`
- `data/app/app_state.db`
- `storage/charts/`
- `storage/reports/`

如果你只想快速换机，最省事的方式是直接执行：

```bat
scripts\windows\export-deploy-bundle.bat
```

把导出的 `deploy-bundles\bundle-时间戳` 整包拷到新电脑。

### 6.2 安装依赖

进入项目根目录执行：

```bat
scripts\windows\bootstrap.bat
```

它会：

- 执行 `python -m pip install -e .`
- 如果没有 `.env`，自动从 `.env.example` 复制

### 6.3 配置环境

至少确认 `.env` 中这些变量有效：

```env
FEISHU_WEBHOOK=
TUSHARE_TOKEN=
MARKET_UPDATE_TIME=07:40
STRATEGY_SCAN_TIME=07:50
DAILY_PUSH_TIME=08:00
MARKET_DB_PATH=data/market/local_stock_data.db
APP_DB_PATH=data/app/app_state.db
```

## 7. 首次启动验证

### 7.1 跑测试

```bat
python -m pytest -q
```

### 7.2 启动 Web

```bat
scripts\windows\run-web.bat
```

默认访问地址：

- `http://127.0.0.1:8000/`
- `http://127.0.0.1:8000/ops`
- `http://127.0.0.1:8000/api/health`

### 7.3 跑健康检查

```bat
scripts\windows\health-check.bat
```

理想情况下会打印：

- `service_status: ok`
- `latest_trade_date`
- `today_recommendation_count`
- `today_push_batch_count`
- 三个任务的中文状态

## 8. 开机自动启动

在确认 `run-web.bat` 能正常启动后，执行：

```bat
scripts\windows\install-startup-task.bat
```

它会创建一个名为 `A-Share-Daily-Recommendation-Web` 的开机自启任务。

运维原则保持不变：

- 系统层只守护这个单一 Web 进程
- 不再额外创建三个定时任务分别跑更新、扫描、推送

## 9. 每日巡检建议

每天开盘前或 08:00 后，按这个顺序看就够了：

1. 打开 `/`，确认“今日运行概览”是否正常
2. 打开 `/ops`，确认三类任务状态和数据库路径
3. 运行 `scripts\windows\health-check.bat` 输出一份纯文本快照
4. 检查飞书是否收到当天推送

重点字段：

- `latest_trade_date`
- `today_recommendation_count`
- `today_push_batch_count`
- `recent_error`
- `market_data_update / daily_strategy_scan / daily_recommendation_push`

## 10. 手动补跑与恢复

### 10.1 一键补当天全链路

```bat
python scripts/run_daily_job.py
```

适用场景：

- Web 进程在计划时间前后掉线
- 想人工补齐当天更新、扫描和推送

### 10.2 单独重跑某一步

如果只需要补某一段，可直接调用 API：

- `POST /api/jobs/market-update`
- `POST /api/jobs/strategy-scan`
- `POST /api/jobs/push`

也可以在 `/ops` 页面直接点击“立即执行”。

### 10.3 回补收益和复盘

```bat
python scripts/backfill_reviews.py
```

或调用：

- `POST /api/jobs/backfill-reviews`

适用场景：

- 历史收益快照不完整
- 已平仓记录缺少总结

## 11. 常见问题

### 11.1 `/api/health` 是 `degraded`

先检查：

- `data/market/local_stock_data.db` 是否存在
- `data/app/app_state.db` 是否存在
- `.env` 中的 `MARKET_DB_PATH` / `APP_DB_PATH` 是否写错

### 11.2 07:40 更新失败

重点排查：

- `TUSHARE_TOKEN`
- 网络连通性
- `integrations/market_data/copied_update_data.py` 是否存在

修复后建议执行：

```bat
python scripts/run_daily_job.py
```

### 11.3 页面能打开但飞书没收到消息

先看：

- `/ops` 中 `飞书推送` 卡片的状态
- `recent_error`
- `FEISHU_WEBHOOK`

如果数据库有 `pushed` 但飞书没收到，通常是 webhook 或网络问题。

## 12. 当前运维结论

对这个项目来说，最稳妥的日常使用方式已经比较清晰：

- 常驻入口：`scripts\windows\run-web.bat`
- 状态查看：`/` 和 `/ops`
- 健康快照：`scripts\windows\health-check.bat`
- 一键补跑：`python scripts/run_daily_job.py`
- 回补复盘：`python scripts/backfill_reviews.py`
- 换机迁移：`scripts\windows\export-deploy-bundle.bat`

只要 `.env` 和两个 SQLite 数据库跟着项目一起走，这套系统在新电脑上恢复会比较直接。
