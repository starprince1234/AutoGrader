# B4 需求项验收记录（2026-12）

> 对象：`RQ-B-4-10 / 20 / 30 / 40 / 50 / 99`（B4 平台底座，全部为后端能力）
> 交付物：`B4-需求验收记录-2026-12.docx`（可直接导入 WPS / Word）、本 README、`screens/` 原始截图
> 证据时间：2026-12-09（Asia/Shanghai）

## 1. 这些截图是怎么来的

| 类别 | 来源 | 是否可复验 |
|---|---|---|
| 公开端点 | 直接请求 `https://api.91idc.me/health/ready`、`/api/v1/auth/jwks`、`/api/v1/modules/B4/health`、`/docs` | 是，无需登录 |
| 登录后端点 | 课程提供的管理员 / 学生测试账号调用 `/api/v1/auth/session`、`/api/v1/modules`、`/api/v1/users`、`/api/v1/audit-records`、`/api/v1/ops/logs` | 是，令牌与 cookie 值均已脱敏 |
| 仓库静态检查 | `MAIN/.venv` 的 Python 3.12 运行 `python -m autograder_b4.ops.table_standards --scope migrations` 与 `ruff check .` | 是，需仓库 + 依赖 |
| 证据页 | 把**真实响应 / 真实命令输出**排版成 HTML 后用无头 Edge 截图（页面上标注了请求、状态码、采集时间） | 页面本身是排版，内容不是编的 |

## 2. 本轮实际验证到的结论（不要写成全部通过）

| 需求 | 已验 | 结论 |
|---|---|---|
| B4-1-10 | 就绪探针（postgres / migration head / nats）、head 与 module.yaml 一致 | 部分（2/5） |
| B4-1-20 | 仅 nats 可达（间接） | 部分（1/5 间接） |
| B4-1-30 | 规范检查器真实可跑、head 一致；**B4 自身 1 条违规** | 部分（2/5） |
| B4-1-40 | 注册表全字段（管理员）、公开健康端点最小、学生 403、清单与运行时一致 | 通过*（漂移失败由测试覆盖，未现场演示） |
| B4-1-50 | JWKS、HttpOnly cookie、403、越权留审计 | 部分（4/8） |
| B4-1-99 | 结构化日志、级别、脱敏抽检；**correlation_id 有缺口** | 部分（3/5） |

\* 结论中的「通过」只覆盖已验部分；未演示的路径在正文中写明由哪个测试覆盖。

## 3. 必须先决策的三个真问题

1. **B4-1-30 规范违规**：`registration_allowlist` 表名为单数（迁移 `20261020_0003`）。
   - 方案 A：新增迁移改名（历史迁移文本仍会被检查器报违规，且改生产表，不建议验收前做）。
   - 方案 B：在 `table-standards.md` §2.4 与 `NON_PLURAL_TABLE_NAMES` 中做「文档化例外」并补测试（需给出认可的理由）。
   - 决策前，文档如实写「1 条违规」。
2. **B4-1-99 correlation_id**：审计行有 `correlation_id`，日志行为 `null`；目前只能靠 `request_id` 串联。
3. **B4/README.md 仍写「骨架 / 没有任何业务能力」**：验收第一印象风险，应按真实能力改写。

## 4. 仍需在服务器补的截图

见 DOCX 第五节表格（最小权限、拒绝超级用户、空库迁移、备份恢复、消息拓扑/去重/DLQ/停机/配额、
catalog 检查、跨 schema FK、强哈希、四角色、名单导入、登录限流、运维日志）。每条都给了命令与期望输出。

## 5. 复验命令（复制即用）

```powershell
# 公开端点
Invoke-WebRequest -UseBasicParsing https://api.91idc.me/health/ready | Select-Object -Expand Content
Invoke-WebRequest -UseBasicParsing https://api.91idc.me/api/v1/auth/jwks | Select-Object -Expand Content
Invoke-WebRequest -UseBasicParsing https://api.91idc.me/api/v1/modules/B4/health | Select-Object -Expand Content

# 仓库静态检查（需 uv 或已装依赖的 Python）
cd B4
python -m autograder_b4.ops.table_standards --scope migrations
python -m ruff check .
```

## 6. 文件

- `B4-需求验收记录-2026-12.docx` — 正式交付（含 11 张截图）
- `screens/` — 原始 PNG（便于单独插入在线文档）
- `build_docx.py` — 生成脚本（改文字后重跑即可）
