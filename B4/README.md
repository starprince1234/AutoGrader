# AutoGrader B4 —— 平台底座模块

B4 是 AutoGrader 的**平台底座插件**：负责身份与凭据、角色与作用域授权、课程/课序/选课主数据、名单导入处理、审计，以及 PostgreSQL 与 NATS JetStream 的**运行期维护**和**模块运行期注册表**。

**当前状态：`已上线运行`**（契约版本 `0.45.0`，`alembic` head `20261118_0012`）。已由 MAIN composition host 装配并在生产环境（`https://www.91idc.me` / `https://api.91idc.me`）与 GitHub Actions `verify-database`（真实 PostgreSQL 17 + NATS 2.10 容器）完整运行与验证。

## 已实现与在线运行能力

- **插件装载与运行期注册表**：`entry_point = autograder_b4.plugin:create_module` 注册 `B4Module`；启动时校验 `B*/module.yaml`、`contracts.lock`、运行时 `descriptor` 与 `MAIN/contracts` 摘要三方一致（漂移即启动失败）；提供 `GET /api/v1/modules`（管理员全量）与 `GET /api/v1/modules/{module}/health`（公开存活）。
- **认证与会话**：Argon2id 密码哈希（兼容并按需提升存量 bcrypt）；Ed25519 短期 JWT + `GET /api/v1/auth/jwks` 供其他模块本地验签；刷新凭据仅走 `HttpOnly`/`Secure`/`SameSite=Strict` cookie（支持轮换与重用检测）；登录失败按主体/客户端滑动窗口限流；支持邮箱验证码自助注册与找回密码。
- **RBAC 与课程 / 课序 / 班级 / 选课**：服务端强制执行 `student` / `teacher` / `admin` 三类角色与课程作用域校验（迁移 `20261029_0007` 已移除 `assistant` 角色）；提供用户、注册白名单、课程、课序、班级、选课、本人资料 `/api/v1/me`、作业通知投递及内部服务间接口；敏感操作与授权拒绝写入 `b4.audit_records`。
- **PDF / XLSX / XLS / CSV 名单导入**：支持解析文本型 PDF、XLSX、XLS 与 CSV 名单，定位表头并核对课程元信息，列映射与逐行校验暂存于 `b4.roster_import_rows`（确认前 `b4.enrollments` 零写入），确认后幂等原子写入并同事务写入 outbox 事件 `autograder.v1.roster.import.completed`。
- **JetStream 事件总线 / DLQ / Outbox**：`autograder_b4.messaging` 与 `ops.messaging` 管理拓扑供给（测试/开发环境 `ROSTER_IMPORT` / `DOMAIN_EVENTS` / `B4_DLQ` 三流合计 `268,435,456` 字节 = 0.25 GB；生产环境按资源账本在 `AUTOGRADER` + `B4_DLQ` 收敛配额）、outbox 中继、inbox 去重、`b4.dlq_messages` 查询与重放，并保证 NATS 故障不阻塞同步 HTTP 路径。
- **运维日志与审计**：结构化脱敏 JSON 日志（含 `producer=B4`、`request_id`、`correlation_id`，优先继承 `X-Correlation-ID` 与 W3C `traceparent`）；为迁移（`ops.migration.applied|failed`）、备份（`ops.backup.completed|failed`）与健康状态变化（`ops.health.changed`）提供发射点并通过 `attach_host_log_sink` 接入统一日志中心 `logs.log_events`。
- **数据库迁移与表结构规范**：`b4` schema 使用独立版本表 `alembic_version_b4`，迁移从 `20260915_0001` 至当前 head `20261118_0012`（共 22 张业务表 + `alembic_version_b4` = 23 张物理表），与 `module.yaml` 一致；最小权限角色 `autograder_b4` 由 `ops.provision` 与 `MAIN/infra/postgres/init.sql` 供给并拒绝超级用户连接；`autograder_b4.ops.table_standards` 支持 `--scope catalog`（真实 `b4` schema 0 违规）与 `--scope migrations`（全仓迁移 DDL 扫描，B4 自身 0 违规）。

## 明确非目标

- **不**拥有 B2/B3 的业务物理表（submission、evaluation、question 等）及其表结构。
- **不**是 `MAIN/contracts/**` 的作者；不修改、不重定义 OpenAPI/AsyncAPI/JSON Schema。
- **不**执行学生代码、**不**计算分数、**不**拥有题目/评测/成绩数据。
- **不**以超级用户运行应用；**不**做跨 schema 外键/视图/共享 ORM。

## 系统位置

```text
B1 静态 UI ── HTTP/SSE ── MAIN composition host
                             ├── B4 身份/课程/名单/审计 ── PostgreSQL b4 schema
                             ├── B3 题库 ──────────────── PostgreSQL b3
                             ├── B2 评测 ──────────────── PostgreSQL b2 ── nsjail
                             └── NATS JetStream（事件）
```

B4 是**身份权威**：签发令牌、暴露 JWKS；其他模块**本地验签，不回**调 B4。

## 前置条件

- Python `>=3.12,<3.13`；包管理 `uv`。
- PostgreSQL 17（本地开发经 compose 宿主端口 `55432`）、NATS 2.10 + JetStream（宿主端口 `54222`）。
- 环境变量见 `.env.example`（仅变量名 + 安全占位值，真值不提交仓库）。

## 安装 / 迁移 / 启动 / 验证

> 提示：模块级联环境由仓库根目录 `MAIN` 工作区（`uv sync --project MAIN --all-groups --extra modules --locked`）统一管理；本地 `.env.example` 与 `alembic.ini` 默认端口对齐 `MAIN/compose.yaml`（PostgreSQL `55432`、NATS `54222`），而 `B4/tests/conftest.py` 默认指向模块隔离测试实例（PostgreSQL `55435`、NATS `54224`），详见 `docs/phases/active/phase-02-test-instance-isolation.md`。

Windows（PowerShell）：

```powershell
uv sync --project ../MAIN --all-groups --extra modules --locked
uv run --project ../MAIN --locked ruff check src
uv run pytest
# 依赖服务（在 MAIN 目录）：
# docker compose up -d
# 迁移（按需以 DATABASE_URL 覆盖目标库）：
uv run alembic upgrade head
```

Linux（CI / 验收环境）：

```bash
uv sync --project ../MAIN --all-groups --extra modules --locked
uv run --project ../MAIN --locked ruff check src
uv run pytest
uv run alembic upgrade head
uv run python -m autograder_b4.ops.table_standards --scope catalog
```

## 入口

- 模块装载入口：`autograder_b4.plugin:create_module`（entry point 组 `autograder.modules`，见 `pyproject.toml`）。
- 声明的 API 路由前缀（见 `module.yaml: routes` 与 `plugin.py: DESCRIPTOR.routes`）：`/api/v1/auth`、`/api/v1/users`、`/api/v1/courses`、`/api/v1/sections`、`/api/v1/classes`、`/api/v1/enrollments`、`/api/v1/roster-imports`、`/api/v1/audit-records`、`/api/v1/modules`、`/api/v1/me`、`/api/v1/internal`、`/api/v1/registration-allowlists`（以及统一日志中心由 host 提供并挂载在 B4 路由声明内的 `/api/v1/ops/logs`、`/api/v1/ops/insights`、`/api/v1/logs/client`）。
- 运维 CLI 入口：`autograder_b4.ops.provision`、`generate_key`、`bootstrap_admin`、`roles`、`messaging`、`table_standards`、`backup`、`outage_drill`。

## 文档入口

- 唯一索引与状态表：`docs/README.md`。
- 冷启动路径（30 分钟）：`docs/collaboration/onboarding.md`。
- 验收记录（2026-12）：`docs/acceptance/2026-12/README.md`。

## 已知限制与边界

- `descriptor.events` 仍是**扁平元组**且只列 1 个事件，未区分 `publishes`/`subscribes`，方向以 `module.yaml` 为准（SDK 已知缺口，见 `../MAIN/docs/adr/ADR-0003-api-authority-and-runtime-registry.md`）。
- `MAIN/contracts/openapi/b4.yaml` 中 `getModuleHealth` / `RegisteredModule.module` 的模块名 pattern 仍为 `^B[1-4]$`（B4 已按 `^B[0-9]{1,3}$` 放开并记录于 `docs/api/contract.md`，待 MAIN 走契约变更对齐）。
- `table_standards --scope migrations` 全仓静态扫描中 B2/B3 历史迁移仍存违规，归属各模块治理，B4 只报告不越界修改；B4 自身 catalog 与迁移均 0 违规。
