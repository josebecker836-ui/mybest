# System Dependency And Flow

## 1. 模块依赖图

```mermaid
graph TD
    A["APScheduler"] --> A1["07:40 run_market_update_job"]
    A --> A2["07:50 run_strategy_scan_job"]
    A --> A3["08:00 run_push_job"]
    A1 --> B["Market Update Adapter / Tushare"]
    A2 --> C["Strategy Registry"]
    A2 --> D["Signal Runner"]
    A2 --> E["Action Merger"]
    A2 --> F["Lifecycle Engine"]
    A2 --> G["Performance Writer"]
    A2 --> H["Review Writer"]
    A3 --> I["Feishu Formatter / Client"]
    A2 --> J["SQLite App DB"]
    A3 --> J
    A2 --> K["SQLite Market DB"]
    B --> K
    D --> C
    D --> K
    E --> J
    E --> F
    F --> J
    G --> J
    H --> J
    I --> J
    L["FastAPI Web"] --> J
    L --> M["Templates / Charts"]
    M --> J
```

## 2. 每日运行流程图

```mermaid
flowchart TD
    A["07:40 更新市场数据"] --> B{"更新成功?"}
    B -- "否" --> C["记录 market_data_update 失败状态"]
    C --> D["发送飞书异常提醒"]
    D --> Z["结束"]
    B -- "是" --> E["写入 market_data_update 成功状态"]
    E --> F["07:50 执行策略扫描"]
    F --> G["读取本地 SQLite 市场库"]
    G --> H["执行前 10 个策略"]
    H --> I["写入原始策略信号"]
    I --> J["按股票合并最终动作"]
    J --> K["生成排序后的推荐列表"]
    K --> L["更新虚拟仓位"]
    L --> M["写入收益快照 / 平仓复盘"]
    M --> N["写入 daily_strategy_scan prepared 状态"]
    N --> O["08:00 读取 prepared 推荐结果"]
    O --> P["格式化飞书消息"]
    P --> Q["按 5 只一批发送"]
    Q --> R["写入推送批次和条目"]
    R --> S["写入 daily_recommendation_push 状态"]
    S --> Z["结束"]
```

## 3. 单股解释数据流

```mermaid
flowchart LR
    A["daily_strategy_signals"] --> B["detail query"]
    C["daily_merged_recommendations"] --> B
    D["recommendation_positions"] --> B
    E["recommendation_performance_snapshots"] --> B
    F["recommendation_reviews"] --> B
    G["storage/charts/*.json"] --> B
    B --> H["stock_detail.html"]
```

## 4. 当前架构判断

### 已经成立的部分

- 单服务架构已经成立。
- SQLite 双库思路已经成立。
- 调度、推送、页面、跟踪的最小闭环已经存在。
- 数据链路已经明确为 `Tushare -> 本地市场库 -> 策略扫描 -> 应用库 -> 飞书/Web`。
- 运维 API 已接入基础健康检查和手动任务入口。

### 仍需补齐的部分

- 首次换机部署后的持续运行手册还可以继续细化。
- 失败恢复、补跑顺序和每日巡检动作需要补成操作化 runbook。
