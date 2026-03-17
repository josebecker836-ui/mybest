# T-012 每日运行诊断与数据新鲜度阻断设计

## 目标

在不改变现有 `07:40 -> 07:50 -> 08:00` 三段流水线的前提下，为系统增加一层面向操作者的“人话诊断”能力，让使用者在每天早上打开首页或 `/ops` 时，能够立即知道三件事：

1. 今天的行情数据是否足够新，可以信任后续结果。
2. 推荐为空是正常无信号，还是某一步失败或被阻断。
3. 下一步应该等待、补更新、补扫描，还是补推送。

## 范围

本设计覆盖以下内容：

1. 基于现有 SQLite 数据和任务状态派生统一的运行诊断结果。
2. 在首页、`/ops`、`/api/health`、`/api/ops/runtime` 中暴露这层诊断信息。
3. 当行情数据被判定为陈旧时，阻断后续扫描和推送。
4. 细化“扫描成功但无推荐”和“推送未完整送达”的区分逻辑。

本设计不覆盖以下内容：

1. 不改动前 10 个策略本身的买卖规则、评分逻辑或排序逻辑。
2. 不引入新的外部数据库、消息队列或常驻服务。
3. 不在这一轮做完整事件流审计系统或复杂状态机。
4. 不新增独立的图形化运维页面路径，优先复用现有首页和 `/ops`。

## 设计决策

### 决策 1：采用“派生诊断层”，不新增主业务表

当前系统已经有足够多的原始事实：

- `daily_job_states`
- `daily_merged_recommendations`
- `push_batches`
- 行情库中的最新交易日

因此本轮不新增一套运行状态主表，而是在服务端增加统一的诊断构建逻辑，将原始事实整理成一个面向人的结果对象。

这样做的好处是：

1. 风险低，不会破坏现有推荐、推送、回补主链路。
2. 页面和 API 不再各自重复拼接规则。
3. 后续如果需要升级到完整事件流，可以平滑迁移。

### 决策 2：将“数据是否新鲜”作为是否允许继续执行的前置门槛

当以下条件同时满足时，系统判定为“数据陈旧”：

1. `market_data_update` 任务状态为成功。
2. 行情库中最新交易日落后于“应有交易日”。

一旦进入该状态：

1. `07:50` 策略扫描不再继续执行。
2. `08:00` 飞书推送不再继续执行。
3. 首页和 `/ops` 明确显示“数据陈旧，今日推荐已阻断”。

这是为了避免“更新脚本执行成功，但实际市场库没有更新到应有日期”时继续产出误导性推荐。

### 决策 3：诊断结论只输出少量高价值状态

第一版诊断层只输出对操作者最有用的有限状态，避免状态爆炸。建议的公开诊断代码如下：

1. `waiting_update`
2. `update_failed`
3. `market_data_stale`
4. `scan_failed`
5. `no_signal_normal`
6. `ready_to_push`
7. `push_failed`
8. `ready`

这些状态已经足以覆盖日常盘前使用中的核心判断。

### 决策 4：对“无法确认应有交易日”的情况使用低置信度提示，而不是误报新鲜

“应有交易日”需要优先从稳定来源获取：

1. 优先读取本地行情库中的交易日历表或等价信息。
2. 如果本地不存在，再尝试轻量调用 Tushare 交易日历接口。
3. 如果仍然无法获得，则将新鲜度置信度标记为低。

在低置信度模式下：

1. 系统不能直接断言“数据新鲜”。
2. 系统也不因为缺少交易日历而误阻断全部流程。
3. 页面应显示“无法高置信度确认今日交易日”的提示。

也就是说，阻断只发生在“已能确定应有交易日，但本地行情库落后”的情况下。

### 决策 5：推送结果需要区分“完全成功”和“未完整送达”

当前推送逻辑只记录成功发送的批次数，不足以表达“应该发 3 批，结果只发出 1 批”的情况。

因此推送阶段要新增一个更细的结论：

1. `pushed`：应发批次等于实发批次。
2. `failed`：应发批次大于 0，但实发批次为 0。
3. `partial`：应发批次大于实发批次，且实发批次大于 0。

诊断层会把 `failed` 和 `partial` 统一归入 `push_failed`，并在说明文案里写清楚“应发 / 实发”差异。

## 诊断对象

诊断层统一输出一个结构化对象，供 API 和页面复用。第一版建议包含以下字段：

```json
{
  "diagnosis_code": "market_data_stale",
  "diagnosis_label": "数据陈旧，今日推荐已阻断",
  "severity": "error",
  "blocking_stage": "market_update",
  "recommended_action": "先修复更新问题并重跑行情更新",
  "freshness_confidence": "high",
  "expected_trade_date": "20260316",
  "market_latest_trade_date": "20260313",
  "prepared_trade_date": "",
  "pushed_trade_date": "",
  "recommendation_count": 0,
  "expected_push_batches": 0,
  "actual_push_batches": 0,
  "can_retry_update": true,
  "can_retry_scan": false,
  "can_retry_push": false
}
```

其中：

- `diagnosis_code` 用于程序判断
- `diagnosis_label` 用于页面主文案
- `severity` 用于页面状态颜色和健康摘要
- `blocking_stage` 表示当前卡在什么阶段
- `recommended_action` 表示下一步建议
- `freshness_confidence` 表示数据新鲜度判定的可信程度

## 状态判定规则

### `waiting_update`

适用条件：

1. 今天还没有 `market_data_update` 状态。
2. 或当前时间早于计划更新时刻。

显示结论：

- 标签：`等待今日行情更新`
- 阻塞阶段：`market_update`
- 建议动作：等待或手动执行更新

### `update_failed`

适用条件：

1. `market_data_update` 状态为 `failed`。

显示结论：

- 标签：`行情更新失败，今日流程已阻断`
- 阻塞阶段：`market_update`
- 建议动作：检查更新脚本、Token、网络后重新更新

### `market_data_stale`

适用条件：

1. `market_data_update` 状态为 `updated`。
2. 已成功求得 `expected_trade_date`。
3. `market_latest_trade_date < expected_trade_date`。

显示结论：

- 标签：`数据陈旧，今日推荐已阻断`
- 阻塞阶段：`market_update`
- 建议动作：确认行情库未更新到位后先补更新

该状态是第一版唯一会主动阻断后续扫描与推送的“成功但不可用”状态。

### `scan_failed`

适用条件：

1. 数据更新和新鲜度检查已通过。
2. `daily_strategy_scan` 状态为 `failed`。

显示结论：

- 标签：`策略扫描失败，未生成今日推荐`
- 阻塞阶段：`strategy_scan`
- 建议动作：查看异常并重跑策略扫描

### `no_signal_normal`

适用条件：

1. `daily_strategy_scan` 状态为 `prepared`。
2. `recommendation_count == 0`。

显示结论：

- 标签：`今日无推荐，这是正常结果`
- 阻塞阶段：`none`
- 建议动作：无需补跑，可选推送“今日无信号”提示

这类情况必须和“扫描失败导致没有推荐”清晰区分。

### `ready_to_push`

适用条件：

1. `daily_strategy_scan` 状态为 `prepared`。
2. `recommendation_count > 0`。
3. 今日尚未完成成功推送。

显示结论：

- 标签：`推荐已生成，等待飞书推送`
- 阻塞阶段：`push`
- 建议动作：等待计划推送或手动执行推送

### `push_failed`

适用条件：

1. `daily_recommendation_push` 状态为 `failed` 或 `partial`。
2. 或者应发批次大于实发批次。

显示结论：

- 标签：`飞书推送未完成，需补推`
- 阻塞阶段：`push`
- 建议动作：检查 webhook 与网络后补推

页面文案应附带：

- 应发批次
- 实发批次
- 最近推送错误

### `ready`

适用条件：

1. 数据新鲜度检查通过。
2. 扫描成功。
3. 若有推荐，则推送状态已完整送达；若无推荐，则已归类为正常无信号。

显示结论：

- 标签：`今日结果可用`
- 阻塞阶段：`none`
- 建议动作：直接查看推荐

## 页面与 API 设计

### 首页 `/`

首页在现有“今日运行概览”上方新增一个总诊断卡，只回答一句最关键的人话结论，例如：

1. `今日结果可用`
2. `数据陈旧，今日推荐已阻断`
3. `策略扫描失败，未生成今日推荐`
4. `推荐已生成，等待飞书推送`

该卡片同时显示：

1. 建议动作
2. 阻塞阶段
3. 应有交易日与行情库最新交易日
4. 新鲜度置信度提示（如适用）

### `/ops`

`/ops` 顶部新增完整诊断面板，显示：

1. 当前诊断状态
2. 严重级别
3. 阻塞阶段
4. 应有交易日
5. 行情库最新交易日
6. 扫描产出数量
7. 推送应发 / 实发批次
8. 推荐动作按钮

“手动操作”区域不再只是孤立按钮，而要与当前诊断推荐动作对齐。

例如：

1. `market_data_stale` 时主按钮突出“执行行情更新”
2. `scan_failed` 时主按钮突出“执行策略扫描”
3. `push_failed` 时主按钮突出“推送今日结果”

### `GET /api/health`

保留当前轻量健康检查风格，但补充：

- `diagnosis_summary`
- `freshness_confidence`
- `expected_trade_date`
- `market_latest_trade_date`
- `blocking_stage`

这样 Windows `health-check.bat` 和未来外部监控都能直接读到“人话摘要”。

### `GET /api/ops/runtime`

返回完整运行事实和完整诊断对象，供 `/ops` 页面与手动诊断使用。

## 文件影响

### 新增

- `engine/runtime_diagnosis.py`
  - 统一收集运行事实
  - 计算诊断状态
  - 输出 API / 页面可复用的诊断对象

### 修改

- `app/web/presenters.py`
  - 接入诊断层
  - 输出首页诊断卡与 `/ops` 诊断面板的数据结构
- `app/api/routes.py`
  - 在 `/api/health` 中暴露简版诊断结果
  - 在 `/api/ops/runtime` 中暴露完整诊断结果
- `app/web/routes.py`
  - 首页和 `/ops` 路由接入诊断视图
- `app/templates/dashboard.html`
  - 增加总诊断卡与新鲜度摘要
- `app/templates/ops.html`
  - 增加完整诊断面板与建议动作
- `app/static/css/app.css`
  - 增加诊断卡、严重级别、阻塞提示样式
- `scripts/run_daily_job.py`
  - 增加数据陈旧阻断逻辑
  - 记录更细的推送结果信息

### 测试

- `tests/test_daily_job.py`
  - 数据陈旧时应阻断扫描与推送
  - 推送部分失败时不能误报完全成功
- `tests/test_api_routes.py`
  - `/api/health` 与 `/api/ops/runtime` 返回诊断结果
- `tests/test_web_routes.py`
  - 首页和 `/ops` 展示诊断结论与建议动作
- 如有必要，新增针对诊断构建器的纯单元测试

## 风险与缓解

### 风险 1：交易日判断误伤周末或节假日

缓解方式：

1. 优先使用交易日历来源，而不是简单比较自然日。
2. 无法确认时进入低置信度提示，不直接误报陈旧。

### 风险 2：诊断规则分散在页面和 API 内部，后续难维护

缓解方式：

1. 所有判断统一落在 `engine/runtime_diagnosis.py`。
2. `presenters.py` 只做展示转换，不写业务规则。

### 风险 3：推送状态继续只用 `pushed/skipped`，导致误判

缓解方式：

1. 在推送阶段记录期望批次与实发批次。
2. 明确引入 `partial` 或同等表达的中间状态。

### 风险 4：为了诊断层引入过多新表和持久化逻辑，反而增加复杂度

缓解方式：

1. 第一版坚持派生诊断层，不新增主业务表。
2. 只有在后续确实需要完整审计链路时，再升级为事件流方案。

## 测试策略

1. 先为诊断构建器补纯规则测试，覆盖：
   - `waiting_update`
   - `update_failed`
   - `market_data_stale`
   - `scan_failed`
   - `no_signal_normal`
   - `ready_to_push`
   - `push_failed`
   - `ready`
2. 为 `scripts/run_daily_job.py` 增加“数据陈旧时阻断”的失败优先测试。
3. 为 API 层补充诊断字段返回测试。
4. 为首页与 `/ops` 增加诊断卡渲染测试。
5. 最后跑全量 `python -m pytest -q`。

## 预期结果

完成这一轮后：

1. 你每天早上打开首页就能知道“今天的结果能不能用”。
2. 系统能明确区分“正常无信号”和“流程出错导致没结果”。
3. 行情更新看似成功但数据仍旧落后的情况，不会再继续产出误导性推荐。
4. 飞书推送失败时，页面和 API 都能直接告诉你应该补哪一步。
