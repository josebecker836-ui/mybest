# Implementation Checklist: A-Share Daily Recommendation Web

## Metadata
- Plan ID: a-share-daily-recommendation-web
- Snapshot: .codex/context/latest-snapshot.json
- Last Settled At: 2026-03-17T05:54:41Z

## Tasks

### T-001
- Title: Settle the approved PRD and execution artifacts
- Status: done
- Phase: planning
- Depends On: none
- Confidence: confirmed
- Acceptance Criteria:
  - Approved PRD exists in a stable path for future sessions
  - PRD, ordered checklist, dependency graph, progress log, and resume guide all exist
- Evidence:
  - docs/prd/2026-03-16-a-share-daily-recommendation-web-prd.md
  - docs/checklists/2026-03-16-ordered-implementation-checklist.md
  - docs/architecture/2026-03-16-system-dependency-and-flow.md
  - docs/progress/2026-03-16-implementation-status.md
  - docs/runbooks/2026-03-16-minimal-context-resume.md

### T-002
- Title: Build the standalone app skeleton, copied assets, and core persistence
- Status: done
- Phase: foundation
- Depends On: T-001
- Confidence: confirmed
- Acceptance Criteria:
  - Project can bootstrap its own market DB copy and app DB schema
  - Top 10 strategy catalog loads from project-local configuration
- Evidence:
  - tests/test_bootstrap_project.py
  - tests/test_strategy_registry.py
  - README.md deployment guide

### T-003
- Title: Deliver strategy execution, merge, lifecycle, and operator surfaces
- Status: done
- Phase: delivery
- Depends On: T-002
- Confidence: confirmed
- Acceptance Criteria:
  - Daily job, signal merge, lifecycle, and push formatting all exist with tests
  - Web dashboard, stock detail, history, review, and API operations routes all work
- Evidence:
  - tests/test_daily_job.py
  - tests/test_action_merger.py
  - tests/test_feishu_formatter.py
  - tests/test_web_routes.py
  - tests/test_api_routes.py

### T-004
- Title: Eliminate current FastAPI, Starlette, and httpx deprecation warnings
- Status: done
- Phase: reliability
- Depends On: T-003
- Confidence: confirmed
- Acceptance Criteria:
  - App lifecycle uses FastAPI lifespan instead of deprecated startup or shutdown hooks
  - Templates use the new request-first TemplateResponse signature
  - Route tests use explicit ASGI transport instead of the deprecated httpx app shortcut
  - Full test suite passes without warnings
- Evidence:
  - app/main.py lifespan wiring
  - app/web/routes.py request-first TemplateResponse calls
  - tests_support.py explicit ASGI transport helper
  - python -m pytest -q -> 18 passed

### T-005
- Title: Guard the daily job when market data updates fail
- Status: done
- Phase: reliability
- Depends On: T-004
- Confidence: confirmed
- Acceptance Criteria:
  - If market data update fails, the daily job exits with a failed status before normal recommendation push
  - Alert or failure information is preserved for the operator instead of silently continuing
  - Regression test covers the failure path
- Evidence:
  - T005_market_update_failure_guard_pytest19passed

### T-006
- Title: Improve recommendation precision and duplicate protection
- Status: done
- Phase: accuracy
- Depends On: T-005
- Confidence: confirmed
- Acceptance Criteria:
  - Multi-window performance tracking uses real 1d, 3d, 5d, 10d, and 20d windows
  - Same-day duplicate recommendations are not written twice
  - Review records carry more structured attribution fields
- Evidence:
  - T006_accuracy_dedup_pytest20passed

### T-007
- Title: Deepen stock detail explanations and strategy comparison visuals
- Status: done
- Phase: experience
- Depends On: T-006
- Confidence: confirmed
- Acceptance Criteria:
  - Stock detail page compares triggered and non-triggered top strategies clearly
  - Chart analysis payloads are rendered in a more explanatory way for manual review
  - Historical recommendation pages expose enough context for post-close analysis
- Evidence:
  - T007_detail_history_review_pytest_passed

### T-008
- Title: Harden runtime path resolution and first-run dashboard startup
- Status: done
- Phase: reliability
- Depends On: T-007
- Confidence: confirmed
- Acceptance Criteria:
  - Runtime settings load `.env` from the project root even when the process starts elsewhere
  - Relative database and storage paths resolve from the project root instead of the current working directory
  - The web app can render the dashboard on first run without a pre-created app DB directory
- Evidence:
  - tests/test_runtime_paths.py
  - python -m pytest -q -> 24 passed

### T-009
- Title: Split market update, strategy scan, and push into an explicit daily runtime pipeline
- Status: done
- Phase: operations
- Depends On: T-008
- Confidence: confirmed
- Acceptance Criteria:
  - Daily scheduling is explicitly separated into market update, strategy scan, and push stages with configurable times
  - Push execution only sends same-day prepared recommendation results and skips stale prior-day outputs
  - Health and operator surfaces expose the active schedule, data mode, and data source path
  - Bootstrap and updater flow can reuse project-local market data assets on a new machine
- Evidence:
  - tests/test_scheduler.py
  - tests/test_daily_job.py
  - tests/test_api_routes.py
  - tests/test_bootstrap_project.py
  - python -m pytest -q -> 30 passed

### T-010
- Title: Polish cross-machine deployment and operator runbook
- Status: done
- Phase: operations
- Depends On: T-009
- Confidence: inferred
- Acceptance Criteria:
  - README and runbook document first-run bootstrap, scheduler timing, health checks, and failure recovery for a fresh machine
  - Operators can understand which files to migrate, which secrets to set, and how to confirm the next `07:40 -> 07:50 -> 08:00` cycle is healthy
  - Deployment guidance covers a practical always-on hosting shape for personal use
- Evidence:
  - README.md deployment sections
  - docs/runbooks/2026-03-16-cross-machine-deployment-and-operations.md

### T-011
- Title: Add operator-facing runtime visibility and lightweight deployment packaging
- Status: done
- Phase: operations
- Depends On: T-010
- Confidence: inferred
- Acceptance Criteria:
  - Operators can inspect the latest market update, strategy scan, and push states without manually querying SQLite
  - The project offers one clearer always-on packaging path beyond handwritten scheduler setup
  - Runtime issues are easier to diagnose from the app surface itself
- Evidence:
  - t011-runtime-visibility-packaging

### T-012
- Title: Add runtime diagnosis and market-data freshness blocking
- Status: done
- Phase: operations
- Depends On: T-011
- Confidence: confirmed
- Acceptance Criteria:
  - 首页、`/ops`、`/api/health`、`/api/ops/runtime` 都能输出统一的人话诊断结果
  - 当行情更新表面成功但市场库仍落后于应有交易日时，扫描与推送会被阻断
  - 系统能区分正常无信号、扫描失败、推送失败与部分推送失败
- Evidence:
  - docs/specs/2026-03-16-t012-runtime-diagnosis-and-data-freshness-design.md
  - docs/superpowers/plans/2026-03-16-runtime-diagnosis-and-data-freshness.md
  - presenters_diagnosis_wiring
  - api_health_ops_diagnosis_fields
  - dashboard_ops_diagnosis_panels
  - pytest52passed

### T-013
- Title: Enhance history, stock-detail, and review analytics surfaces
- Status: done
- Phase: experience
- Depends On: T-012
- Confidence: confirmed
- Acceptance Criteria:
  - `/history` 先展示推荐跟踪总览、观察窗表现和逐条生命周期摘要，而不是只显示原始列表
  - `/stocks/{code}` 可以同时解释推荐原因、当前或最终表现以及同票多次推荐历史
  - `/reviews` 以结论先行方式展示复盘概览、收益结果、持有天数和回撤信息
  - 同一只股票多次推荐时，历史快照、仓位和复盘不会错误串联到其他推荐实例
- Evidence:
  - docs/superpowers/specs/2026-03-16-history-analytics-enhancement-design.md
  - docs/superpowers/plans/2026-03-16-history-analytics-enhancement.md
  - engine/analytics.py
  - app/web/routes.py
  - app/web/presenters.py
  - tests/test_analytics.py
  - tests/test_web_routes.py
  - python -m pytest -q -> 60 passed

### T-014
- Title: Rebuild the homepage into a decision-first execution dashboard
- Status: done
- Phase: experience
- Depends On: T-013
- Confidence: confirmed
- Acceptance Criteria:
  - 首页先明确告诉操作者今日结果是否可执行、是否已推送完成，以及下一步应该去哪
  - 首页按优先级展示今日先处理股票，并给出动作、分数、策略触发和人话理由
  - 首页同时提供按动作分组、运行摘要和快捷入口，而 `/ops` 保留更细的运行控制台职责
  - 阻断日与无推荐日分别输出清晰的人话状态，不展示误导性的操作卡片
- Evidence:
  - docs/superpowers/specs/2026-03-16-dashboard-execution-view-design.md
  - docs/superpowers/plans/2026-03-16-dashboard-execution-view.md
  - app/web/presenters.py
  - app/web/routes.py
  - app/templates/dashboard.html
  - app/static/css/app.css
  - tests/test_web_presenters.py
  - tests/test_web_routes.py
  - python -m pytest -q -> 71 passed

### T-015
- Title: Upgrade Feishu push into an overview plus detail snapshot flow
- Status: done
- Phase: operations
- Depends On: T-014
- Confidence: confirmed
- Acceptance Criteria:
  - 飞书推送先发送盘前总览，再按每批最多 5 只股票发送明细批次
  - 飞书、首页和详情解释统一复用 recommendation snapshot，不在展示层重复拼接口径
  - `ready`、`empty`、`blocked`、`partial` 四种当日状态都能正确输出推送结果与审计记录
  - 运行诊断只统计成功送达的 `detail` 批次，不把 `overview` 误算成实际推荐批次
- Evidence:
  - docs/superpowers/specs/2026-03-16-feishu-push-enhancement-design.md
  - docs/superpowers/plans/2026-03-16-feishu-push-enhancement.md
  - engine/recommendation_snapshot.py
  - integrations/feishu/formatter.py
  - integrations/feishu/client.py
  - scripts/run_daily_job.py
  - engine/runtime_diagnosis.py
  - app/web/presenters.py
  - config/settings.py
  - app/db/models.py
  - app/db/init_db.py
  - tests/test_recommendation_snapshot.py
  - tests/test_feishu_formatter.py
  - tests/test_feishu_client.py
  - tests/test_daily_job.py
  - tests/test_runtime_diagnosis.py
  - tests/test_web_presenters.py
  - python -m pytest -q -> 79 passed

### T-016
- Title: Package the current project as a V1 release candidate
- Status: done
- Phase: operations
- Depends On: T-015
- Confidence: confirmed
- Acceptance Criteria:
  - 项目存在一份面向交付的 V1 release candidate 主文档，能概括能力、验证结果、限制和入口
  - 项目存在一份可逐条执行的 go-live checklist，覆盖新机器部署和首版上线前验收
  - 项目存在一份面向日常使用的运维速查卡，而不是只依赖长篇 runbook
  - 项目存在一份 V1 范围与 Git 边界说明，能清楚区分当前交付与后续 Phase 2
  - `README.md` 已把这套交付包接入主入口，并且全量测试仍通过
- Evidence:
  - docs/superpowers/specs/2026-03-17-v1-release-candidate-pack-design.md
  - docs/superpowers/plans/2026-03-17-v1-release-candidate-pack.md
  - docs/releases/2026-03-17-v1-release-candidate.md
  - docs/checklists/2026-03-17-v1-go-live-checklist.md
  - docs/runbooks/2026-03-17-daily-operations-cheatsheet.md
  - docs/releases/2026-03-17-v1-scope-and-git-boundary.md
  - README.md
  - docs/progress/2026-03-16-implementation-status.md
  - python -m pytest -q -> 79 passed

### T-017
- Title: Add weekly strategy evaluation and managed Top10 adjustment workflow
- Status: done
- Phase: strategy-management
- Depends On: T-016
- Confidence: confirmed
- Acceptance Criteria:
  - 候选策略池与生效 Top10 分离，且每日推荐链路只读取人工确认后的生效策略集
  - 系统每周基于近 180 天数据生成完整候选 Top10、综合分排名和保留 / 换入 / 换出说明
  - Web 与 API 提供策略评估总览、单策略详情、确认替换页和调整历史页的人话版输出
  - 替换建议必须人工确认后才生效，并能查看 1 周 / 4 周 / 8 周后验表现
- Evidence:
  - docs/superpowers/specs/2026-03-17-strategy-evaluation-and-top10-adjustment-design.md
  - docs/superpowers/plans/2026-03-17-strategy-evaluation-and-top10-adjustment.md
  - config/strategy_candidate_pool.json
  - engine/strategy_evaluation.py
  - engine/strategy_top10_selection.py
  - engine/strategy_evaluation_store.py
  - engine/strategy_decision_review.py
  - scripts/run_weekly_strategy_evaluation.py
  - app/main.py
  - app/api/routes.py
  - app/web/presenters.py
  - app/web/routes.py
  - app/templates/strategy_evaluations.html
  - app/templates/strategy_evaluation_detail.html
  - app/templates/strategy_top10_decision.html
  - app/templates/strategy_top10_history.html
  - tests/test_strategy_evaluation.py
  - tests/test_strategy_top10_selection.py
  - tests/test_strategy_evaluation_store.py
  - tests/test_strategy_decision_review.py
  - tests/test_weekly_strategy_evaluation.py
  - tests/test_strategy_registry.py
  - tests/test_daily_job.py
  - tests/test_web_presenters.py
  - tests/test_web_routes.py
  - tests/test_api_routes.py
  - tests/test_scheduler.py
  - python -m pytest -q -> 108 passed

### T-018
- Title: Add recommendation quality gating and execution-priority ranking
- Status: done
- Phase: accuracy
- Depends On: T-017
- Confidence: confirmed
- Current: yes
- Acceptance Criteria:
  - 日度扫描结果在进入快照、推送和页面前，都会先经过 `pass / watch / blocked` 质量分层与 `execution_score` 排序
  - `daily_merged_recommendations` 与质量审计表会持久化质量状态、执行分、原因和规则命中明细
  - 首页、详情页、历史页、复盘页、飞书推送和 `GET /api/recommendations/latest` 都能输出统一的人话质量解释
  - 历史分析能够按质量状态与执行分区间统计收益、胜率和回撤，为后续规则调参提供依据
- Evidence:
  - docs/superpowers/specs/2026-03-17-recommendation-quality-gating-design.md
  - docs/superpowers/plans/2026-03-17-recommendation-quality-gating.md
  - engine/quality_audit_store.py
  - app/api/routes.py
  - app/web/routes.py
  - app/templates/dashboard.html
  - app/templates/stock_detail.html
  - app/templates/history.html
  - app/templates/reviews.html
  - pytest_q_131_passed
