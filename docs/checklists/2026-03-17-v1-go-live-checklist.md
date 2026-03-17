# V1 Go-Live Checklist

这份清单的目标很简单：让你在一台新机器上把当前项目拉起来，并确认它真的能在第二天盘前稳定工作。

## 1. 环境准备

- [ ] 已安装 `Python 3.11+`
- [ ] 项目代码已完整复制到目标机器
- [ ] 已准备 `.env`，至少填写 `FEISHU_WEBHOOK` 与 `TUSHARE_TOKEN`
- [ ] `data/market/local_stock_data.db` 已存在，或已准备好可用于 bootstrap 的市场库源文件
- [ ] `data/app/app_state.db` 已存在，或允许项目首次自动初始化
- [ ] 如需复用旧环境，已一并复制 `storage/charts/` 与 `storage/reports/`

## 2. 安装与基础文件

- [ ] 执行 `scripts\windows\bootstrap.bat`
- [ ] 如使用 bootstrap 导入旧数据，确认 `integrations/market_data/copied_update_data.py` 已生成
- [ ] 确认 `.env` 中的 `MARKET_DB_PATH` 与 `APP_DB_PATH` 指向项目内路径
- [ ] 确认三段时序仍为 `07:40 / 07:50 / 08:00`

## 3. 测试与服务启动

- [ ] 执行 `python -m pytest -q`
- [ ] 执行 `scripts\windows\run-web.bat`
- [ ] 打开 `http://127.0.0.1:8000/` 能正常访问
- [ ] 打开 `http://127.0.0.1:8000/ops` 能正常访问
- [ ] 打开 `http://127.0.0.1:8000/api/health` 返回可读健康状态

## 4. 首次运行验证

- [ ] 执行 `scripts\windows\health-check.bat`
- [ ] 健康输出中能看到 `service_status`
- [ ] 健康输出中能看到 `latest_trade_date`
- [ ] 健康输出中能看到当日推荐数量或明确的无推荐说明
- [ ] `/ops` 页面能看到 `行情更新 / 策略扫描 / 飞书推送` 三类状态

## 5. 手动跑通日任务

- [ ] 执行 `python scripts/run_daily_job.py`
- [ ] 确认项目先做行情更新，再做策略扫描，再做飞书推送
- [ ] 如果当天有推荐，确认飞书先收到 `overview`
- [ ] 如果当天有推荐，确认飞书继续收到 `detail` 明细批次
- [ ] Web 首页能看到与飞书一致的推荐结果或阻断说明

## 6. 复盘与历史链路

- [ ] 执行 `python scripts/backfill_reviews.py`
- [ ] `/history` 页面能看到历史推荐记录
- [ ] `/reviews` 页面能看到复盘摘要或已平仓结果
- [ ] 个股详情页能看到触发策略、理由和历史推荐上下文

## 7. 常驻运行

- [ ] 确认 `scripts\windows\run-web.bat` 可单独正常启动
- [ ] 执行 `scripts\windows\install-startup-task.bat`
- [ ] Windows 任务计划程序中可看到 `A-Share-Daily-Recommendation-Web`
- [ ] 已确认系统层只需要常驻这一个 Web 进程，不额外拆分 3 个计划任务

## 8. 上线通过标准

下面 4 条都满足时，可以认为这台机器已经具备 V1 日常运行能力：

- [ ] Web 首页、`/ops`、`/api/health` 三个入口全部可用
- [ ] `python -m pytest -q` 通过
- [ ] `python scripts/run_daily_job.py` 能跑完整链路
- [ ] 飞书、Web、历史记录三者口径一致

