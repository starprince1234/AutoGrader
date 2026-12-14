# B4 需求追踪表

需求权威：`../../MAIN/docs/requirements/rq-catalog.md` 第 5 节。B4 共 **6 条**：`RQ-B-4-10` / `RQ-B-4-20` / `RQ-B-4-30` / `RQ-B-4-40` / `RQ-B-4-50` / `RQ-B-4-99`，**一条不漏（含 `RQ-B-4-99`）**。

状态以**真实环境证据**为准（见 `../phases/active/phase-01-platform-implementation.md`）：PostgreSQL 17 与
NATS 2.10 JetStream 实机运行，应用连接最小权限角色。

| RQ | 需求摘要 | 本模块实现方式 | 关联工作包 | 关联测试 | 状态 | 证据位置 |
|---|---|---|---|---|---|---|
| `RQ-B-4-10` | 维护数据库正常运行 | PostgreSQL 实例可用、最小权限角色/schema 供给（`ops/provision.py`）、真实 readiness 探针（postgres/migration/nats）、备份入口 + 运行手册 + 恢复演练、禁止超级用户 | `WP-B4-A` | `T-DB-01`…`T-DB-05`、`T-DB-10` | `已完成` | `../phases/active/phase-01-platform-implementation.md`、`../runbooks/database-operations.md` |
| `RQ-B-4-20` | 按需维护消息中间件 | JetStream 拓扑供给：**共享 `DOMAIN_EVENTS`**（契约里除 B4 自己那个 subject 外的全部地址）+ `ROSTER_IMPORT` + durable consumer + `B4_DLQ`（advisory）+ `dlq_messages` 可查可重放；outbox 与业务同事务；同步路径不依赖 broker；三条 stream 配额合计 = 账本行 0.25 GB，并有**实测**占用命令 | `WP-B4-C` | `T-MSG-01`…`T-MSG-07` | `已完成` | `../runbooks/messaging-operations.md`、`../api/events.md` |
| `RQ-B-4-30` | 定义数据库表结构（规范 + b4 平台表） | 规范成文并**自动校验**（真实 catalog + 全仓迁移 DDL 文本两种模式，`NON_PLURAL_TABLE_NAMES` 已登记 `registration_allowlist`）；22 张业务表（加 `alembic_version_b4` 共 23 张）迁移；head 与 `module.yaml` 双通道校验；跨 schema FK 与 SELECT/CREATE 实测被拒 | `WP-B4-A` | `T-DB-05`…`T-DB-07`、`T-DB-09` | `已完成`（2026-12-13 实测 B4 catalog 与迁移均 0 违规；B2/B3 历史迁移各 14 条由各模块修复） | `../database/table-standards.md`、`../database/schema.md`、`../database/migrations.md` |
| `RQ-B-4-40` | 定义管理模块间 API 调用接口（运行期注册表） | 运行期注册表 `GET /api/v1/modules`（模块名/契约版本/provides/requires/routes/publishes/subscribes/schema/migration_head/health）；三方一致性校验在**启动时**执行，漂移即失败；契约摘要镜像 MAIN 算法；模块名按契约 pattern（`^B[0-9]{1,3}$`）校验，同名 entry point 重复即失败 | `WP-B4-B` | `T-REG-01`…`T-REG-05` | `已完成` | `../architecture/components.md`、`../api/contract.md` |
| `RQ-B-4-50` | 用户管理 API | Ed25519 短期 JWT + JWKS；刷新凭据仅 HttpOnly/Secure/SameSite cookie（轮换 + 重用检测）；Argon2id；`student`/`teacher`/`admin` 三类角色（`20261029_0007` 移除 `assistant`）+ 课程作用域全部服务端判定；用户/课程/课序/班级/选课/名单导入/审计端点；敏感操作与拒绝入审计；登录失败滑动窗口限流（即"速率限制/锁定策略"，见下注） | `WP-B4-B` | `T-AUTH-01`…`T-AUTH-07`、`T-ROSTER-01`…`T-ROSTER-06`、`T-ENR-01` | `已完成` | `../api/contract.md`、`../architecture/boundaries.md` |
| `RQ-B-4-99` | 生成并记录运行日志 | 结构化 JSON 日志 + 强制脱敏（写入口即脱敏，调用点无法绕过）；`producer=B4`、`request_id`/`correlation_id`（优先继承 `X-Correlation-ID` 与 `traceparent`）/`user_id`；认证失败/权限拒绝/DB/NATS 异常有明确级别；**迁移执行、备份、健康检查结果各有发射点**并经 `attach_host_log_sink` 接入 `logs.log_events` | `WP-B4-C` | `T-LOG-01`…`T-LOG-05` | `已完成` | `src/autograder_b4/logging.py`、`tests/test_logging.py`、`tests/test_database.py`、`tests/test_health.py` |

> `RQ-B-4-50` 验收 7 的"速率限制**/锁定**策略"由**限流**一半满足：`api/auth.py` 按 principal 的
> SHA-256 做滑动窗口（窗口 `B4_LOGIN_FAILURE_WINDOW_SECONDS`=300s、阈值 `B4_LOGIN_FAILURE_LIMIT`=5），
> 超限即 `429` 且**先提交限流台账与审计再抛错**（`tests/test_auth.py::test_failed_logins_are_throttled`、
> `::test_a_throttled_attempt_is_recorded`）。它本身就是**有界、限时、按账号**的策略；因此不存在第二套
> "锁定"实现：永久锁定会把拒绝服务变成攻击面（攻击者用错误口令锁死任意账号，且本系统没有自助解锁
> 通道）。原先的 `B4_LOGIN_LOCKOUT_SECONDS` 是从未有任何读取点的死配置，已删除（见下"本轮清理"）。

## 本轮清理（死配置，2026-09-19）

| 配置 | 判定 | 依据 |
|---|---|---|
| `B4_REGISTRY_ENFORCE` | **删除**（行为必然而非可配） | 全仓无读取点；注册表漂移必须让 host 启动失败（`RQ-B-4-40` AC2/AC3，`plugin.py` 装载时 `validate_registry` 直接抛错）。给它一个 "off" 开关等于给一条隐藏旁路，与"禁止隐藏开关"冲突 |
| `B4_ROSTER_PREVIEW_LIMIT` | **删除**（已被别处实现取代） | 全仓无读取点；预览返回**全部**行（`accepted_rows`/`rejected_rows` 均不截断），契约 `RosterImportPreview` 没有 limit 字段，且"被拒行不静默丢弃"（`RQ-B-1-10`）本就禁止截断 |
| `B4_LOGIN_LOCKOUT_SECONDS` | **删除**（需求由限流满足） | 全仓无读取点；见上注——滑动窗口限流即 AC7 的"速率限制/锁定策略"，另加永久锁定会引入 DoS 与"无自助解锁"问题 |

## 已闭环记录与平台侧残余观察项

| 项 | 所属 RQ | 状态 | 说明 |
|---|---|---|---|
| JetStream 占用与配额实测 | `RQ-B-4-20` | `已完成`（长期流量淘汰属持续运维观测） | 开发/CI 三条 stream 配额合计等于账本行 `268,435,456` B（0.25 GB），`ops.messaging metrics` 已纳入 CI `verify-database`（Run `#49127301184` 与 `#49291214613` 均实测 `total stored=76 bytes of the 268435456 byte ledger line (0.00%)`）；生产环境已在 Run `#49291214613`（`deploy` job `151661550728`，`2026-12-14T13:01:20Z`）由 `ensure-nats-stream.py` 原地收敛 `AUTOGRADER`（`234,881,024` B）+ `B4_DLQ`（`33,554,432` B）= `268,435,456` B（0.25 GB），内置硬断言通过且实测输出 `total stored=9***4***0 bytes of the 26843***4***6 byte ledger line (0.36%)`（`***` 为 GitHub runner 脱敏掩码）。真实生产流量下的长期保留淘汰行为属平台级资源门禁（`resource-budget.md` §5）持续观测 |
| B2/B3 迁移文本历史违规 | `RQ-B-4-30` | `待实现`（非 B4 文件） | 2026-12-13 `table_standards --scope migrations` 实测：全仓 281 条 DDL / 52 个迁移文件共 28 条违规（B2 14 条、B3 14 条，**B4 自身 0 违规**）；`--scope catalog` 对真实 `b4` schema 为 0 违规（Run `#49127301184` 与 `#49291214613` 均实测通过）。B4 只报告，不修改其他模块的迁移 |
| 共享域事件流的**消费**端 | `RQ-B-4-20` | `已完成`（消费实现属 B2/B3 各自模块） | B4 已供给事件流并保障发布通路；CI `verify-database`（Run `#49291214613`）已实测 B3 durable consumer 消费真实 NATS 2.10 JetStream 消息（`tests/test_consumer_nats.py` 3 passed），生产线上 `/health/ready` 实测 B3 为 `consuming, 75 accepted, 0 duplicate deliveries deduplicated` |
| `MAIN/contracts/openapi/b4.yaml` 的模块名 pattern 未随 CHG-0009 更新 | — | `待实现`（MAIN 侧） | `manifest.schema.json` 已改为 `^B[0-9]{1,3}$`，但 `b4.yaml` 的 `getModuleHealth` 路径参数与 `RegisteredModule.module` 仍是 `^B[1-4]$`；第五模块能通过 manifest 校验却违反注册表响应声明。B4 不修改契约（见 `../api/contract.md` 复核发现 8） |
| 初始管理员引导 | `RQ-B-4-50` | `已完成` | 已落地 `python -m autograder_b4.ops.bootstrap_admin`（幂等、Argon2id、口令不落日志不回显），可按需创建首个平台管理员 |
| 契约缺口：课程级角色授予 operation | `RQ-B-4-50` | `待实现`（MAIN 契约） | 契约无此 operation，B4 不新增路径，改由 `ops/roles.py` 运维命令承担；补齐需 MAIN 走 P1 变更（见 `../api/contract.md` 复核发现 4） |
| 契约缺口：导入解析说明字段 | `RQ-B-4-50` | `待实现`（MAIN 契约） | `RosterImportPreview` 为 `additionalProperties: false`，人类可读的"为什么需要人工映射"无字段可放；当前以结构化字段表达（见 `../api/contract.md` 复核发现 3） |

> 状态词仅使用 `骨架` / `待实现` / `已完成` / `阻塞`；本表无 `阻塞` 项。
