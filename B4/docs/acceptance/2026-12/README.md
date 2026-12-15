# B4 需求项验收记录（2026-12）

> 对象：`RQ-B-4-10 / 20 / 30 / 40 / 50 / 99`（B4 平台底座，全部为后端能力）
> 交付物：`B4-需求验收记录-2026-12.docx`（可直接导入 WPS / Word）、`B4-需求验收记录-2026-12.md`、本 README、`screens/` 原始截图（13 张 PNG）
> 证据时间：初验 `2026-12-09`；全量复测 `2026-12-13`（Run `#49127301184` / `0a5c66c`）与 `2026-12-14`（Run `#49291214613` / commit `b2b0750`，生产 `deploy` job `151661550728` 实测闭环 `B4-1-20` / `B4-1-30` 与线上探针）

## 1. 这些截图与证据是怎么来的

| 类别 | 来源 | 是否可复验 |
|---|---|---|
| 公开端点 | 直接请求 `https://api.91idc.me/health/ready`、`/api/v1/auth/jwks`、`/api/v1/modules/B4/health`、`/api/v1/platform/conformance`、`/docs` | 是，无需登录 |
| 登录后端点 | 管理员 / 学生测试账号调用 `/api/v1/auth/session`、`/api/v1/modules`、`/api/v1/users`、`/api/v1/audit-records`、`/api/v1/ops/logs`（临时测试账号已于验收后软停用 `is_active=false`） | 是，令牌与 cookie 值均已脱敏 |
| 线上 Playwright 运维日志实拍 | 2026-12-13 在 `https://www.91idc.me/app/ops/logs` 实拍 `b4_99_ops_logs_migration.png`（`ops.migration.applied` `log_id: 27399`）与 `b4_99_ops_logs_trace.png`（`X-Correlation-ID` 链路串联） | 是，可按 `log_id` / `correlation_id` 复查 |
| CI 真实容器与仓库检查 | GitHub Actions `verify-database`（Run `#49127301184` & Run `#49291214613` / `151658846843`）在真实 `postgres:17` + `nats:2.10-alpine -js` 执行 R1–R12 / R14 及 composed host 验收；`deploy` job（`151661550728`）在生产执行 `ensure-nats-stream.py` | 是，CI 与部署日志可追溯 |
| 初验证据页（2026-12-09） | 把**真实响应 / 真实命令输出**排版成 HTML 后用无头 Edge 截图（`screens/ev-*.png`） | 页面本身是排版，内容为真实响应 |

## 2. 最新复测结论汇总

| 需求 | 复测已验内容（2026-12-13 ~ 2026-12-14） | 结论 |
|---|---|---|
| B4-1-10 | 线上 `/health/ready`（`ready: true`）；CI Run `#49291214613` 真实 `postgres:17` 实测跨 schema `SELECT` 被拒（R1）、拒绝超级用户（R2）、空库迁移至 `20261118_0012` 共 23 张表（R3）、`79,070` 字节 `PGDMP` 备份恢复演练（R4；Run `#49127301184` 实测 `79,063` 字节，`tables src=23 dst=23`） | **通过（5/5）** |
| B4-1-20 | CI Run `#49291214613` 真实 `nats:2.10` 容器实测三流拓扑（R5）、`inbox` 去重（R6）、DLQ 查询与重放（R7）、`docker stop nats-js` 停机演练（R8：`during-outage outbox pending=1` → `published=1 failed=0 still_pending=0`）、总配额 `268,435,456` B 实测 `total stored=76 bytes`（`0.00%`）；生产 `deploy`（Run `#49291214613` / `151661550728`）实测 `ensure-nats-stream.py` 原地更新 `AUTOGRADER`（`max_bytes=23488***24`）+ 创建 `B4_DLQ`（`max_bytes=33***4432`），硬断言总配额 `268,435,456` B 与不超限通过，实测占比 `0.36%`（`total stored=9***4***0 bytes of the 26843***4***6 byte ledger line (0.36%)`，`***` 为 GitHub runner 自动脱敏） | **通过（5/5）** |
| B4-1-30 | `NON_PLURAL_TABLE_NAMES` 已登记 `("B4", "registration_allowlist")`；Run `#49291214613` `verify-database` 实测 `test_schema_standard.py` + `test_database.py -k "not backup"` `35 passed, 2 deselected`、`table_standards --scope catalog`（`0 violation(s)`）与 `--scope migrations`（B4 0 违规）均通过，跨 schema FK 被拒（R10/R11）；`--scope catalog` 表名复数规则与双向单测已落地 | **通过（5/5）** |
| B4-1-40 | 注册表全字段（管理员）、公开健康端点最小、学生 403、清单与运行时一致；部署后线上 `/api/v1/platform/conformance` 返回 `consistent: true, loaded_modules: ["B4", "B3", "B2", "B5"], contract_path_count: 105, differences: []`，B5 `/health/ready` detail 已收敛为 `"105 contract paths loaded"`（漂移失败由 `tests/test_registry.py` 覆盖） | **通过\*** |
| B4-1-50 | JWKS、HttpOnly cookie、越权 403 留审计；CI `b4.credentials` 实查 `$argon2id$`（R12）、线上角色矩阵 `admin=200 / teacher=403 / student=403 / anonymous=401`（R13，契约三类角色）、CI 名单导入 0 写/原子/幂等（R14）、线上 5 次错密后第 6 次 `429` 且错密/无账号 `401` 一致（R15） | **通过（8/8）** |
| B4-1-99 | 结构化 JSON / 级别 / 脱敏；`X-Correlation-ID` → `traceparent` → `request_id` 全链路贯通并线上实拍串联 `audit.record` + `authz.denied`（`b4_99_ops_logs_trace.png`）；`ops.migration.applied`（`log_id: 27399`）真实落库（`b4_99_ops_logs_migration.png`）且 R4 `ops.backup.completed` 发射实测（R16） | **通过（5/5）** |

\* 结论中的「通过\*」指漂移导致启动失败路径未在生产现场破坏性触发，由 `tests/test_registry.py` 与 `tests/test_host_integration.py` 自动化覆盖。

## 3. 此前待决策问题的闭环情况

1. **`B4-1-30` 规范合规（`registration_allowlist`）**：**已闭环**。已在 `B4/docs/database/table-standards.md` §2.4/§9 与 `B4/src/autograder_b4/ops/table_standards.py` 的 `NON_PLURAL_TABLE_NAMES` 中以集合名词例外登记，并补齐 `--scope catalog` 表名复数检查与双向单测；Run `#49291214613` `verify-database` 实测 `catalog (b4): 0 violation(s)`、`35 passed, 2 deselected`。
2. **`B4-1-99` `correlation_id` 与运维日志落库**：**已闭环**。`MAIN/host` `_RequestContextMiddleware` 与 `B4/logging.py` 已统一继承并回显 `X-Correlation-ID`，`attach_host_log_sink` 已挂入 `alembic/env.py` 与 `ops/backup.py`，`production-prepare.sh` 已使 `logs.provision` 先于迁移执行，线上已实拍留证。
3. **`B4/README.md` 过时骨架描述**：**已闭环**。已按当前上线能力与 `20261118_0012` 真实状态重写。
4. **`B4-1-20` 生产 NATS 配额强制收敛**：**已闭环（Run `#49291214613` / commit `b2b0750`）**。`deploy` job（`151661550728`，`2026-12-14T13:01:20Z`）实测原地更新 `AUTOGRADER`（`max_bytes=23488***24`，代码断言 `234_881_024` B）并创建 `B4_DLQ`（`max_bytes=33***4432`，代码断言 `33_554_432` B），合计 `268,435,456` B（0.25 GB），线上占用比例 `0.36%`（原字 `total stored=9***4***0 bytes of the 26843***4***6 byte ledger line (0.36%)`；`B4_DLQ` `stored=0 bytes`）。

## 4. R1–R16 补证索引

完整 `R1–R16` 补证矩阵、真实指标（含 Run `#49291214613`：`verify-database` `35 passed, 2 deselected`、R4 `79070 bytes` `PGDMP`、R9 CI `76 bytes` 与生产 `0.36%` 实测、R10 `catalog (b4): 0 violation(s)`；以及 Run `#49127301184` R13/R15/R16 线上实测）见 [B4-需求验收记录-2026-12.md](B4-需求验收记录-2026-12.md) 与 `B4-需求验收记录-2026-12.docx`。

## 5. 复验命令（复制即用）

```powershell
# 公开端点
Invoke-WebRequest -UseBasicParsing https://api.91idc.me/health/ready | Select-Object -Expand Content
Invoke-WebRequest -UseBasicParsing https://api.91idc.me/api/v1/auth/jwks | Select-Object -Expand Content
Invoke-WebRequest -UseBasicParsing https://api.91idc.me/api/v1/modules/B4/health | Select-Object -Expand Content
Invoke-WebRequest -UseBasicParsing https://api.91idc.me/api/v1/platform/conformance | Select-Object -Expand Content

# 仓库静态检查（需 uv 或已装依赖的 Python）
cd B4
python -m autograder_b4.ops.table_standards --scope migrations
python -m ruff check src
```

## 6. 文件

- `B4-需求验收记录-2026-12.docx` — 正式交付（含 13 张截图与 R1–R16 矩阵）
- `B4-需求验收记录-2026-12.md` — 同源 Markdown 验收记录
- `screens/` — 13 张原始 PNG（11 张 `ev-*.png` + 2 张 `b4_99_ops_logs_*.png`）
- `build_docx.py` — DOCX 生成脚本（改文字后重跑即可）
