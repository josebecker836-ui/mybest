# A-Share Daily Recommendation Web

单用户 A 股每日推荐、推送、跟踪和复盘工具。

## 目标

这个项目把你当前分散的策略研究、数据库更新、飞书推送和历史复盘能力整理成一个可独立部署的 Web 工具。它会在每天早上按固定时序运行前 10 个保留策略，输出排序后的推荐结果，并把每只股票的触发策略、理由分数、图表分析、历史跟踪和平仓复盘串成闭环。

## 数据来源与每日时序

- 行情来源: `Tushare API`
- 运行模式: `先刷新本地市场库，再扫描本地市场库，不直接拿 API 实时跑策略`
- 市场库: `data/market/local_stock_data.db`
- 应用库: `data/app/app_state.db`
- Web 展示和飞书推送都读取应用库里的准备结果，不重新跑扫描

默认日程:

- `07:40` 更新市场数据库
- `07:50` 执行策略扫描并准备推荐结果
- `08:00` 推送飞书消息并在 Web 页面展示

这意味着当前实现不是“纯静态数据库”，也不是“每次推送时临时调 API 直接算”。它是混合模式:

- 更新阶段使用 `Tushare API`
- 策略阶段只扫描本地 `SQLite` 市场库
- 推荐结果、推送记录、历史收益、复盘结果写入本地 `SQLite` 应用库

## 主要能力

- 每日 `07:40 -> 07:50 -> 08:00` 三段调度执行
- 前 10 个策略统一扫描
- 单股唯一最终动作合并
- 飞书多条消息推送，每条最多 5 只股票
- Web 首页、详情页、历史页、复盘页、运行控制台
- 推荐收益快照和平仓总结
- 手动日任务执行
- 手动回补复盘
- 首页运行概览与 `/ops` 运维可视化
- 基础运维 API 与手动补跑接口

## 项目结构

```text
app/                FastAPI 页面与 API
config/             环境配置与策略目录
docs/               PRD、计划、架构、进度、恢复文档
engine/             信号、合并、跟踪、复盘逻辑
integrations/       飞书和市场数据更新适配层
scripts/            启动、日任务、回补脚本
storage/            图表和报表输出
tests/              pytest 测试
```

## 文档入口

- `docs/releases/2026-03-17-v1-release-candidate.md`
- `docs/checklists/2026-03-17-v1-go-live-checklist.md`
- `docs/runbooks/2026-03-17-daily-operations-cheatsheet.md`
- `docs/releases/2026-03-17-v1-scope-and-git-boundary.md`
- `docs/prd/2026-03-16-a-share-daily-recommendation-web-prd.md`
- `docs/checklists/2026-03-16-ordered-implementation-checklist.md`
- `docs/architecture/2026-03-16-system-dependency-and-flow.md`
- `docs/progress/2026-03-16-implementation-status.md`
- `docs/runbooks/2026-03-16-minimal-context-resume.md`
- `docs/runbooks/2026-03-16-cross-machine-deployment-and-operations.md`
- `docs/specs/2026-03-14-a-share-daily-recommendation-web-design.md`
- `docs/plans/2026-03-14-a-share-daily-recommendation-web.md`

## 环境要求

- Python `3.11+`
- SQLite
- 可访问飞书 Webhook 的网络环境

## 安装

```bat
python -m pip install -e .
```

## 配置

1. 复制环境模板：

```bat
copy .env.example .env
```

2. 按需修改 `.env`：

```env
APP_NAME=A-Share Daily Recommendation Web
APP_ENV=dev
FEISHU_WEBHOOK=
TUSHARE_TOKEN=
TUSHARE_HTTP_URL=http://42.194.163.97:5000
MARKET_UPDATE_TIME=07:40
STRATEGY_SCAN_TIME=07:50
DAILY_PUSH_TIME=08:00
MARKET_DB_PATH=data/market/local_stock_data.db
APP_DB_PATH=data/app/app_state.db
CHART_STORAGE_DIR=storage/charts
REPORT_STORAGE_DIR=storage/reports
```

## 初始化项目数据

如果你已经把数据库副本、更新脚本和 `config.json` 放进项目目录，可以跳过这一步。

如果是新机器首次部署，执行一次 bootstrap，把外部源文件复制进项目：

```bat
python -c "from scripts.bootstrap_project import bootstrap_project; bootstrap_project('.', r'D:\APP\D\update_data_60days.py', r'D:\APP\D\local_stock_data.db', r'D:\APP\D\config.json')"
```

执行后会创建：

- `data/market/local_stock_data.db`
- `data/market/config.json`（如果源文件存在）
- `data/app/app_state.db`
- `integrations/market_data/copied_update_data.py`

如果你不想复制旧 `config.json`，也可以只在 `.env` 中填写 `TUSHARE_TOKEN`，项目内 updater 会优先使用环境变量。

## 运行方式

### 启动 Web

```bat
python scripts/run_web.py
```

默认访问：

- `http://127.0.0.1:8000/`

### 手动执行一次日任务

```bat
python scripts/run_daily_job.py
```

### 手动回补收益快照与复盘

```bat
python scripts/backfill_reviews.py
```

## 运维 API

启动 Web 服务后可用：

- `GET /api/health`
- `GET /api/ops/runtime`
- `POST /api/jobs/daily-run`
- `POST /api/jobs/market-update`
- `POST /api/jobs/strategy-scan`
- `POST /api/jobs/push`
- `POST /api/jobs/backfill-reviews`

## 运维界面

启动 Web 后，推荐优先查看这两个页面：

- `/`：查看“今日运行概览”和当天推荐列表
- `/ops`：查看任务状态、数据库路径、产出计数和手动操作入口

其中：

- 首页会展示 `行情更新 / 策略扫描 / 飞书推送` 三张状态卡
- `/ops` 会显示最新任务编码、状态、异常信息和手动触发入口
- 如果数据库里记录了失败消息，也会在页面上直接展示最近异常

## 推荐部署方式

当前最推荐的个人部署方式是：

- 只常驻一个进程：`python scripts/run_web.py`
- 由应用内部的 `APScheduler` 负责 `07:40 -> 07:50 -> 08:00`
- 使用 `Windows Task Scheduler` 保证这一个进程开机自动拉起

这意味着：

- 不需要另外拆 3 个系统级定时任务
- Web、调度、飞书推送和页面查看共用同一个运行实例
- 如果当天漏跑，直接执行 `python scripts/run_daily_job.py` 补齐

为了降低换机和首次部署成本，项目已经提供 Windows 脚本：

- `scripts\windows\bootstrap.bat`
- `scripts\windows\run-web.bat`
- `scripts\windows\install-startup-task.bat`
- `scripts\windows\health-check.bat`
- `scripts\windows\export-deploy-bundle.bat`

完整操作说明见：

- `docs/runbooks/2026-03-16-cross-machine-deployment-and-operations.md`

## 每日巡检与补跑

最少关注这几件事：

- 打开 `/` 或 `/ops` 看运行概览是否正常
- 看 `GET /api/health` 是否为 `ok`
- 确认 schedule 仍是 `07:40 / 07:50 / 08:00`
- 执行 `scripts\windows\health-check.bat` 快速打印运行状态
- 如果当天漏跑，执行 `python scripts/run_daily_job.py`
- 如果历史收益或复盘缺失，执行 `python scripts/backfill_reviews.py`

## 测试

```bat
python -m pytest -q
```

当前验证基线已覆盖分阶段调度、运行状态 API、Web 页面、bootstrap 和日任务主链路。

## 当前状态

已经完成：

- 核心推荐闭环
- 推送和页面闭环
- 回补脚本
- 运维 API
- 运行概览和 `/ops` 运维控制台
- Windows 一键部署辅助脚本
- 文档链路
- 分阶段数据更新 / 扫描 / 推送时序
- V1 Release Candidate 交付包，可用于换机部署、上线验收和日常巡检

## 换机部署建议

如果迁移到另一台电脑，优先保证以下内容一起复制：

- 项目代码
- `data/market/local_stock_data.db`
- `data/app/app_state.db`
- `.env`

如果不复制数据库副本，则至少要准备新的：

- 市场数据库源文件
- 数据更新脚本源文件

然后重新执行 bootstrap。
