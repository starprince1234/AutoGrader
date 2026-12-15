"""生成 B4 需求项验收记录（DOCX）。数据与截图均来自本轮真实采集。"""

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BASE = Path(__file__).resolve().parent
SCREENS = BASE / "screens"
OUT = BASE / "B4-需求验收记录-2026-12.docx"

CN_FONT = "Microsoft YaHei"
MONO_FONT = "Consolas"


def set_cn_font(run, name=CN_FONT, size=None, bold=None, color=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def shade(paragraph, fill="F3F4F5"):
    p_pr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    p_pr.append(shd)


def h(doc, text, level):
    heading = doc.add_heading(level=level)
    run = heading.add_run(text)
    set_cn_font(run, size={1: 16, 2: 13, 3: 11.5}[level], bold=True, color=(16, 17, 19))
    return heading


def p(doc, text, *, bold_prefix=None, size=10.5, space_after=4):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(space_after)
    paragraph.paragraph_format.line_spacing = 1.35
    if bold_prefix:
        run = paragraph.add_run(bold_prefix)
        set_cn_font(run, size=size, bold=True)
    run = paragraph.add_run(text)
    set_cn_font(run, size=size)
    return paragraph


def bullet(doc, text, *, bold_prefix=None):
    paragraph = doc.add_paragraph(style="List Bullet")
    paragraph.paragraph_format.space_after = Pt(2)
    if bold_prefix:
        run = paragraph.add_run(bold_prefix)
        set_cn_font(run, size=10.5, bold=True)
    run = paragraph.add_run(text)
    set_cn_font(run, size=10.5)
    return paragraph


def code(doc, text):
    for line in text.strip("\n").split("\n"):
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.left_indent = Cm(0.3)
        shade(paragraph)
        run = paragraph.add_run(line if line else " ")
        set_cn_font(run, name=MONO_FONT, size=8.5, color=(40, 44, 52))


def image(doc, name, caption, width_cm=16.4):
    path = SCREENS / name
    doc.add_picture(str(path), width=Cm(width_cm))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    note = doc.add_paragraph()
    note.alignment = WD_ALIGN_PARAGRAPH.CENTER
    note.paragraph_format.space_after = Pt(8)
    run = note.add_run(caption)
    set_cn_font(run, size=8.5, color=(107, 113, 123))


def table(doc, headers, rows, widths=None):
    table_obj = doc.add_table(rows=1, cols=len(headers))
    table_obj.style = "Table Grid"
    table_obj.alignment = WD_TABLE_ALIGNMENT.CENTER
    head = table_obj.rows[0].cells
    for index, text in enumerate(headers):
        head[index].text = ""
        run = head[index].paragraphs[0].add_run(text)
        set_cn_font(run, size=9, bold=True)
    for row in rows:
        cells = table_obj.add_row().cells
        for index, text in enumerate(row):
            cells[index].text = ""
            run = cells[index].paragraphs[0].add_run(text)
            set_cn_font(run, size=8.5)
    if widths:
        for index, width in enumerate(widths):
            for row in table_obj.rows:
                row.cells[index].width = Cm(width)
    return table_obj


document = Document()
section = document.sections[0]
section.top_margin = Cm(2.0)
section.bottom_margin = Cm(2.0)
section.left_margin = Cm(2.2)
section.right_margin = Cm(2.2)

style = document.styles["Normal"]
style.font.name = CN_FONT
style.element.rPr.rFonts.set(qn("w:eastAsia"), CN_FONT)
style.font.size = Pt(10.5)

title = document.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = title.add_run("AutoGrader B4 平台底座 · 需求项验收记录")
set_cn_font(run, size=20, bold=True)

subtitle = document.add_paragraph()
subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = subtitle.add_run(
    "验收人：张婧钰（B4）   初验：2026-12-09   复测：2026-12-13 ~ 2026-12-14   "
    "环境：线上 api.91idc.me / www.91idc.me + CI & Deploy Run #49291214613（commit b2b0750）+ Run #49127301184（commit 0a5c66c）+ 仓库静态检查"
)
set_cn_font(run, size=10, color=(79, 85, 96))

p(
    document,
    "本记录按组长模板逐需求项填写。B4 的六条需求全部是后端能力，证据形态是"
    "「接口响应 / 数据库与迁移 / 自动化检查与容器演练 / 运维日志中心实拍」。"
    "本记录严格依据实测结果编写：全部指标均精确来自 CI & Deploy Run #49291214613（commit b2b0750）、"
    "Run #49127301184（commit 0a5c66c）与线上实测，GitHub Actions 日志中因敏感串掩码产生的 `***` 保留原文，绝不编造或补猜。",
    size=10,
)

h(document, "一、验收口径与已采集证据", 1)
p(document, "线上公开端点（无需登录，当前运行版本 b2b07***0c8af3cae***40036684334***298fd44a34c-49291214613-1）：")
code(
    document,
    """GET  https://api.91idc.me/health/ready                  -> 200；ready=true（B4 postgres/migration/nats 正常；B3 consuming, 75 accepted, 0 duplicate deliveries deduplicated；B5 105 contract paths loaded）
GET  https://api.91idc.me/api/v1/platform/conformance   -> 200；consistent=true, loaded_modules=["B4","B3","B2","B5"], contract_path_count=105, differences=[]
GET  https://api.91idc.me/api/v1/auth/jwks              -> 200；Ed25519 公钥（kty=OKP, crv=Ed25519, alg=EdDSA）
GET  https://api.91idc.me/api/v1/modules/B4/health      -> 200；只返回 {"module":"B4","healthy":true}
GET  https://api.91idc.me/docs                          -> Swagger（全部契约端点可查）""",
)
p(document, "需要登录的证据（管理员 / 学生 / 临时测试账号，令牌与 cookie 值均已脱敏，临时账号已停用）：")
code(
    document,
    """POST /api/v1/auth/session            -> 200；Set-Cookie 带 HttpOnly/SameSite=Strict/Secure
GET  /api/v1/modules    (admin)      -> 200；4 个模块，B4 的 head/契约版本/能力齐全
GET  /api/v1/users (admin/teacher/student/anon) -> admin=200, teacher=403, student=403, anon=401
GET  /api/v1/audit-records (student) -> 403 ProblemDetails
GET  /api/v1/ops/logs/summary        -> 200；dropped_total=0, db_degraded=false
GET  /api/v1/ops/logs?event=ops.migration.applied -> 200；log_id=27399 真实落库（Run #49127301184 实拍）""",
)
p(document, "CI & Deploy 真实容器（Run #49291214613，verify / verify-frontend / verify-database / deploy 全绿）与仓库侧检查：")
code(
    document,
    """cd B4
python -m autograder_b4.ops.table_standards --scope catalog      # exit 0: catalog (b4): 0 violation(s) [declared entity names]
python -m autograder_b4.ops.table_standards --scope migrations   # 281 DDL / 52 文件共 28 违规（B2 14 / B3 14 / B4 0）
python -m pytest -q tests/test_schema_standard.py tests/test_database.py -k "not backup"  # 35 passed, 2 deselected
python -m pytest -q tests/test_messaging.py                      # 28 passed（真实 nats:2.10-alpine -js）
python -m ruff check src                                         # All checks passed!""",
)

h(document, "二、逐需求项验收", 1)

# ---------------------------------------------------------------- B4-1-10
h(document, "需求项 B4-1-10：维护数据库的正常运行", 2)
p(document, "（1）需求原文：", bold_prefix=None)
p(document, "数据库的备份/恢复、健康检查、最小权限与迁移顺序都属于“正常运行”的一部分。")
p(document, "（2）验收方式：", bold_prefix=None)
p(document, "线上接口（就绪探针）+ 真实 PostgreSQL 17 容器（CI Run #49291214613 job 151658846843 与 Run #49127301184 容器 4701b440b959）+ 迁移与备份恢复演练。")
p(document, "（3）操作与结果：")
bullet(document, "【已验】线上 GET /health/ready 返回 ready=true；B4 的 detail 为 postgres reachable、migration head 20261118_0012 matches module.yaml、nats reachable（图 1）。")
bullet(document, "【已验】迁移 head 20261118_0012 与 module.yaml 一致（图 2）。")
bullet(document, "【已验（R1）】CI Run #49127301184 / #49291214613：以 b4 应用角色执行 psql \"$B4_TEST_DATABASE_URL\" -c \"select count(*) from b3.questions\" 返回 ERROR: permission denied for schema b3；test_database.py（test_cross_schema_select_is_denied_by_the_database 等）全通过。")
bullet(document, "【已验（R2）】CI test_database.py：test_provisioned_role_has_no_superuser_attributes、test_superuser_connection_is_refused_at_startup、test_application_engine_passes_the_superuser_check 全通过。")
bullet(document, "【已验（R3）】CI Migrate and provision B4 从零执行 alembic upgrade head 升至 20261118_0012，test_empty_database_migrates_from_zero 与 test_expected_platform_tables_exist 通过（b4 共 23 张表）。")
bullet(document, "【已验（R4）】CI Run #49291214613（verify-database job 151658846843）完成 pg_dump 与独立恢复校验：verified pg_dump custom archive: b4-restore-drill.dump (79070 bytes, header=b'PGDMP')；同项演练在 Run #49127301184（postgres:17 容器 4701b440b959，79,063 B，126 ms）实测 pg_restore --exit-on-error 后核对 tables src=23 dst=23; b4.users src=1 dst=1; b4.credentials src=1 dst=1。")
image(document, "ev-health.png", "图 1  就绪探针：B4 的 postgres / migration head / nats 三项结论（真实响应，节选）")
image(document, "ev-registry-vs-manifest.png", "图 2  module.yaml 与运行时注册表对照：契约版本、schema、migration head 一致")
p(document, "（4）结论：通过（5/5）。", bold_prefix=None)
p(document, "5 项验收点已全部完成线上探针与 CI 真实 PostgreSQL 17 容器复测闭环。")

# ---------------------------------------------------------------- B4-1-20
h(document, "需求项 B4-1-20：按需维护消息中间件", 2)
p(document, "（1）需求原文：JetStream 拓扑、至少一次投递与去重、死信可查可重放、NATS 故障不影响同步路径、配额与保留。")
p(document, "（2）验收方式：线上探针 + CI 真实 nats:2.10-alpine -js 容器（R5–R9）+ 生产部署 Run #49291214613 流配额收敛实测。")
p(document, "（3）操作与结果：")
bullet(document, "【已验】线上 /health/ready 中 B4 detail 含 nats reachable（127.0.0.1:25222），且 B3 显示 consuming, 75 accepted, 0 duplicate deliveries deduplicated（图 1）。")
bullet(document, "【已验（R5）】CI 真实 nats:2.10-alpine -js：ops.messaging provision 与 test_messaging.py 确认 ROSTER_IMPORT / DOMAIN_EVENTS / B4_DLQ 三流与 durable consumer 就绪。")
bullet(document, "【已验（R6）】CI test_messaging.py：test_the_relay_never_publishes_a_row_twice 与 test_a_duplicate_delivery_produces_one_business_effect 实测同一 event_id 重复投递仅产生一次业务效果。")
bullet(document, "【已验（R7）】CI test_messaging.py（28 passed）：test_an_exhausted_delivery_lands_in_the_dead_letter_store、test_a_stored_dead_letter_replays_from_its_own_payload、test_dlq_records_expose_what_an_operator_needs 全通过。")
bullet(document, "【已验（R8）】CI 独立容器停机演练（Run #49127301184 / #49291214613 复验一致）：docker stop nats-js 后 B4State.self_health() 返回 healthy=False (ConnectionRefusedError)、ops.messaging health 报 nats: unavailable、同步入库 during-outage outbox pending=1 不丢行；docker start nats-js 后 ops.messaging relay 立即发布 published=1 failed=0 still_pending=0，恢复 nats: ok、outbox pending: 0。")
bullet(document, "【已验（R9-CI）】CI Run #49291214613（job 151658846843）ops.messaging metrics 实测：ROSTER_IMPORT 配额 33,554,432 B + DOMAIN_EVENTS 配额 201,326,592 B + B4_DLQ 配额 33,554,432 B，总配额 268,435,456 字节（0.25 GB），CI 实测 total stored=76 bytes of the 268435456 byte ledger line (0.00%)。")
bullet(document, "【已验（R9-Prod）】生产环境部署 Run #49291214613（deploy job 151661550728，2026-12-14T13:01:20Z）执行 MAIN/deploy/ensure-nats-stream.py 原地收敛：保留宽流 AUTOGRADER（subjects=[\"autograder.>\"]）存量消息不删除流，原地更新配额为 234,881,024 B，新建 B4_DLQ（33,554,432 B），脚本硬断言（AUTOGRADER.max_bytes == 234_881_024、B4_DLQ.max_bytes == 33_554_432、total_quota == 268_435_456 且 total_stored <= total_quota）全通过，退出码 0；总占用 ledger_share=0.36%（以下为 deploy 日志原文，保留 runner 对敏感串命中的 `***` 掩码）：")
code(
    document,
    """event stream AUTOGRADER updated in place (max_bytes=23488***24)
event stream B4_DLQ created for ['$JS.EVENT.ADVISORY.CONSUMER.MAX_DELIVERIES.>', '$JS.EVENT.ADVISORY.CONSUMER.MSG_TERMINATED.>'] (max_bytes=33***4432)
AUTOGRADER: stored=9***4***0 bytes messages=16***4 quota=23488***24 ledger_share=0.36%
B4_DLQ: stored=0 bytes messages=0 quota=33***4432 ledger_share=0.00%
total stored=9***4***0 bytes of the 26843***4***6 byte ledger line (0.36%)
release b2b07***0c8af3cae***40036684334***298fd44a34c-49291214613-1 is ready locally and publicly""",
)
p(document, "（4）结论：通过（5/5）。", bold_prefix=None)
p(document, "CI 真实 nats:2.10-alpine -js 全项实测与生产部署 Run #49291214613（deploy job 151661550728）原地配额收敛（ledger_share=0.36%，total_quota=268,435,456 B）及 B3 消费就绪已全部闭环。")

# ---------------------------------------------------------------- B4-1-30
h(document, "需求项 B4-1-30：定义数据库表结构", 2)
p(document, "（1）需求原文：表结构规范成文且可自动校验；b4 平台表通过迁移建立；迁移 head 一致；禁止跨 schema 外键；无手改 DDL。")
p(document, "（2）验收方式：静态检查器（catalog + migrations）+ 迁移文件 + 测试。")
p(document, "（3）操作与结果：")
bullet(document, "【已闭环（集合名词例外与双通道校验）】已在 table-standards.md §2.4/§9 与 table_standards.py 的 NON_PLURAL_TABLE_NAMES 中登记 (\"B4\", \"registration_allowlist\")，并为 --scope catalog 补齐表名复数规则与 NON_PLURAL_TABLE_NAMES 双向单测，实现 catalog + migrations 双通道一致校验。")
bullet(document, "【已验（R10）】CI Run #49291214613 持续通过 tests/test_schema_standard.py + tests/test_database.py -k \"not backup\"（35 passed, 2 deselected）；table_standards --scope catalog 输出 catalog (b4): 0 violation(s) [declared entity names]，退出码 0。")
bullet(document, "【已验】table_standards --scope migrations 扫描全仓 281 条 DDL / 52 文件共 28 条违规（B2 14 / B3 14，均属各模块修复），B4 自身 0 违规（图 3、图 4 为初验整改前留证对照）。")
bullet(document, "【已验（R11）】CI test_database.py::test_cross_schema_foreign_key_cannot_be_created 与 test_schema_standard.py 静态跨 schema FK 检查均通过。")
bullet(document, "【已验】迁移 head 20261118_0012 与 module.yaml 一致，真实 b4 共 23 张表（图 2）。")
image(document, "ev-lint-b4.png", "图 3  初验整改前 B4 名下违规留档（现已通过集合名词例外登记实现 0 违规）")
image(document, "ev-lint.png", "图 4  初验整改前完整扫描输出留档（当前全仓 B4 为 0 违规）")
p(document, "（4）结论：通过（5/5）。", bold_prefix=None)
p(document, "catalog 与 migrations 双通道均已实现 B4 0 违规，跨 schema FK 与 head 一致性在 CI 实测通过。")

# ---------------------------------------------------------------- B4-1-40
h(document, "需求项 B4-1-40：运行期模块注册表", 2)
p(document, "（1）需求原文：注册表可查全量模块（模块名、契约版本、provides/requires、routes、events、schema、迁移 head）；"
            "与 module.yaml / SDK descriptor 三方一致；漂移导致启动失败；B4 不改契约；全量仅管理员可读。")
p(document, "（2）验收方式：接口（管理员 / 学生 / 匿名）+ 清单对照 + 测试（漂移路径）。")
p(document, "（3）操作与结果：")
bullet(document, "【已验】管理员 GET /api/v1/modules 返回 4 个模块，B4 条目含全部字段；contract_version=0.45.0、database_schema=b4、migration_head=20261118_0012（图 5）。")
bullet(document, "【已验】公开端点只暴露存活：GET /api/v1/modules/B4/health 仅返回 module + healthy（图 6）；/api/v1/platform/conformance 返回 consistent: true, loaded_modules: [\"B4\", \"B3\", \"B2\", \"B5\"], contract_path_count: 105, differences: []；/health/ready 返回 B5 detail: \"105 contract paths loaded\"（路径已收口）。")
bullet(document, "【已验】学生令牌访问 /api/v1/users 与 /api/v1/audit-records 均为 403 ProblemDetails（图 7）。")
bullet(document, "【已验】清单、SDK descriptor 与运行时一致（图 2）；漂移启动失败路径由 tests/test_registry.py 与 tests/test_host_integration.py 自动化覆盖。")
image(document, "ev-modules.png", "图 5  管理员读取全量注册表（B4 条目，令牌已隐去）")
image(document, "ev-b4-health.png", "图 6  公开的模块存活端点只返回最小信息")
image(document, "ev-403.png", "图 7  学生令牌访问管理员端点：403 标准 ProblemDetails")
p(document, "（4）结论：通过*（*漂移启动失败路径未在生产现场破坏性触发，由自动化测试覆盖）。", bold_prefix=None)

# ---------------------------------------------------------------- B4-1-50
h(document, "需求项 B4-1-50：用户管理 API", 2)
p(document, "（1）需求原文：短期 JWT + JWKS 本地验签；刷新凭据只在 HttpOnly cookie；强哈希；角色与作用域授权；"
            "管理 API 仅管理员且留审计；名单导入语义；登录失败保护；敏感操作入审计。")
p(document, "（2）验收方式：线上接口 + CI 真实 PostgreSQL 17 + 线上限流与角色权限矩阵实测。")
p(document, "（3）操作与结果：")
bullet(document, "【已验】GET /api/v1/auth/jwks 返回 Ed25519 公钥（kty=OKP、crv=Ed25519、kid、use=sig、alg=EdDSA），其他模块可本地验签（图 8）。")
bullet(document, "【已验】登录响应的 Set-Cookie 带 HttpOnly、SameSite=Strict、Secure、Max-Age，Path 受限；响应体只含 access_token/expires_in/角色（图 9）。")
bullet(document, "【已验】学生令牌调用 /api/v1/users、/api/v1/audit-records 均 403，且留存 authz.denied 与 audit.record（图 7、图 10）。")
bullet(document, "【已验（R12）】CI postgres:17 实查 b4.credentials：hash_algorithm = argon2id，left(password_hash, 10) = $argon2id$（断言通过）。")
bullet(document, "【已验（R13）】线上 https://api.91idc.me/api/v1/users 实测：admin=200、teacher=403、student(testuser)=403、anonymous=401（注：迁移 20261029_0007 已移除 assistant，当前契约 Role 枚举为 admin/teacher/student 三类，未知角色 ta 返回 422；临时测试账号均已软停用 is_active: false）。")
bullet(document, "【已验（R14）】CI test_roster_import.py（含预览隔离、原子写入、确认幂等及 XLSX/XLS/CSV/PDF 用例）全部通过。")
bullet(document, "【已验（R15）】线上临时非管理员测试账号实测：不存在用户名与错密码返回完全一致的 401 ProblemDetails；连续 5 次错密后第 6 次返回 429 Too Many Requests，并在 /api/v1/audit-records 查到 auth.login.throttled（outcome=denied）。")
image(document, "ev-jwks.png", "图 8  JWKS：Ed25519 公钥（kty=OKP / crv=Ed25519 / alg=EdDSA）")
image(document, "ev-login-headers.png", "图 9  登录响应头：HttpOnly、SameSite=Strict、Secure；cookie 值已脱敏")
image(document, "ev-audit-logs.png", "图 10  越权留审计：日志行与审计行同一 request_id（真实数据）")
p(document, "（4）结论：通过（8/8）。", bold_prefix=None)
p(document, "全部 8 项验收点均已完成线上接口实测或 CI 真实容器验证。")

# ---------------------------------------------------------------- B4-1-99
h(document, "需求项 B4-1-99：运行日志", 2)
p(document, "（1）需求原文：JSON 行结构化（producer、request_id、user_id）；脱敏；异常有级别；运维动作可追溯；correlation_id 可串联。")
p(document, "（2）验收方式：日志接口 + 脱敏扫描 + 线上 Playwright 实拍 + 部署迁移/备份落库实测。")
p(document, "（3）操作与结果：")
bullet(document, "【已验】B4 日志行是 JSON：含 log_id、timestamp、level、event、producer=B4、process、request_id、correlation_id、fields（图 10）。")
bullet(document, "【已验】级别与脱敏：授权拒绝 warn、审计记录 info；脱敏抽检无明文密码/secret/cookie/DSN/refresh_token/api_key/JWT/Argon2 哈希。")
bullet(document, "【已闭环（correlation_id 全链路串联）】MAIN/host _RequestContextMiddleware 与 B4/logging.py 已统一支持优先继承 X-Correlation-ID → W3C traceparent → request_id 并写回响应头。线上发送自定义 X-Correlation-ID: 3e0ffda5-c590-4d55-9285-ac72810c943c，响应头原样回显，前端 /app/ops/logs「链路追踪」成功串联 B4 (host) · audit.record 与 B4 (host) · authz.denied（图 11）。")
bullet(document, "【已闭环（R16 运维日志落库）】B4/logging.py 新增 attach_host_log_sink 挂入 alembic/env.py 与 ops/backup.py，production-prepare.sh 前置执行 logs.provision。线上实测 ops.migration.applied（log_id: 27399，timestamp: 2026-12-13T15:27:46.818Z）落入 logs.log_events 并在日志详情抽屉实拍留证（图 12）；CI R4 备份同时实测 ops.backup.completed（79,063 字节）发射。")
image(document, "b4_99_ops_logs_trace.png", "图 11  线上运维日志链路追踪：按 X-Correlation-ID 串联展示 audit.record 与 authz.denied")
image(document, "b4_99_ops_logs_migration.png", "图 12  线上运维日志检索：展示部署写入的 ops.migration.applied（log_id: 27399）与结构化 JSON 抽屉")
p(document, "（4）结论：通过（5/5）。全链路 correlation_id 与运维动作落库均已线上实拍闭环。")

h(document, "三、结论汇总", 1)
table(
    document,
    ["需求项", "已验 / 总项", "结论", "说明"],
    [
        ["B4-1-10 数据库运行", "5 / 5", "通过", "线上探针 + CI postgres:17 R1–R4（Run #49291214613：79,070 B PGDMP；同 Run #49127301184 跨 schema 拒绝/禁超户/空库 23 表恢复一致）全通过"],
        ["B4-1-20 消息中间件", "5 / 5", "通过", "CI nats:2.10 R5–R9（28 passed，76 B / 268,435,456 B，0.00%）+ 生产 deploy #49291214613（AUTOGRADER+B4_DLQ 原地收敛，total stored=9***4***0 B / ledger_share=0.36%，B3 75 accepted）全通过"],
        ["B4-1-30 表结构", "5 / 5", "通过", "NON_PLURAL_TABLE_NAMES 已登记 registration_allowlist；Run #49291214613 schema+database 35 passed, 2 deselected；catalog + migrations B4 0 违规"],
        ["B4-1-40 注册表", "4 / 5（+测试）", "通过*", "Run #49291214613 conformance consistent=true (105 paths, B4/B3/B2/B5)；*漂移启动失败由 tests/test_registry.py 等覆盖"],
        ["B4-1-50 用户管理", "8 / 8", "通过", "JWT/cookie/403/审计 + CI R12($argon2id$)/R14(名单) + 线上 R13(三角色矩阵)/R15(429 限流与 401 一致)全通过"],
        ["B4-1-99 日志", "5 / 5", "通过", "结构化/级别/脱敏 + X-Correlation-ID 串联实拍 + ops.migration.applied(log_id: 27399) 落库实拍"],
    ],
    widths=[4.0, 3.0, 2.4, 7.6],
)

h(document, "四、R1–R16 补证矩阵全量结果（CI & Deploy Run #49291214613 + Run #49127301184 实测）", 1)
table(
    document,
    ["编号", "验收点", "需求项", "实测环境与证据摘要", "结论"],
    [
        ["R1", "最小权限", "B4-1-10", "CI（PG 17）：psql \"$B4_TEST_DATABASE_URL\" 查 b3.questions 返回 ERROR: permission denied for schema b3；test_database.py 全通过", "通过"],
        ["R2", "拒绝超级用户", "B4-1-10", "CI test_database.py：无超级用户属性、拒绝超户连接与启动校验均通过", "通过"],
        ["R3", "迁移从零", "B4-1-10/30", "CI alembic upgrade head -> 20261118_0012；空库迁移与表数量校验通过（b4 共 23 张表）", "通过"],
        ["R4", "备份恢复演练", "B4-1-10", "CI（Run #49291214613 job 151658846843）：verified pg_dump custom archive: b4-restore-drill.dump (79070 bytes, header=b'PGDMP')；Run #49127301184 同项核对 79,063 B / tables src=23 dst=23; users src=1 dst=1; credentials src=1 dst=1", "通过"],
        ["R5", "JetStream 拓扑", "B4-1-20", "CI（nats:2.10-alpine -js，Run #49291214613）：ops.messaging provision 与 test_messaging.py 验证 ROSTER_IMPORT / DOMAIN_EVENTS / B4_DLQ 就绪", "通过"],
        ["R6", "事件去重", "B4-1-20", "CI test_messaging.py（Run #49291214613）：同一 event_id 重复投递仅产生一次业务效果", "通过"],
        ["R7", "DLQ 查询与重放", "B4-1-20", "CI test_messaging.py（Run #49291214613，28 passed）：耗尽投递入 DLQ、重放、运维查询字段均通过", "通过"],
        ["R8", "NATS 停机演练", "B4-1-20", "CI（Run #49291214613 / #49127301184）：docker stop nats-js 后 self_health 返回 healthy=False、during-outage outbox pending=1；重启后 relay 发布 published=1 failed=0 still_pending=0", "通过"],
        ["R9", "配额与度量", "B4-1-20", "CI（Run #49291214613）：三流配额合计 268,435,456 B（0.25 GB），total stored=76 bytes（0.00%）；生产 deploy（job 151661550728）：ensure-nats-stream.py 原地收敛 AUTOGRADER + B4_DLQ，total stored=9***4***0 bytes / 26843***4***6 byte ledger line（0.36%，runner 掩码原文），B3 consuming (75 accepted)", "通过"],
        ["R10", "catalog 检查", "B4-1-30", "CI（Run #49291214613）：catalog (b4): 0 violation(s) [declared entity names]；test_schema_standard.py + test_database.py -k \"not backup\"（35 passed, 2 deselected）；双通道落地 NON_PLURAL_TABLE_NAMES", "通过"],
        ["R11", "跨 schema FK 拒绝", "B4-1-30", "CI test_database.py::test_cross_schema_foreign_key_cannot_be_created 与静态跨 schema FK 检查均通过", "通过"],
        ["R12", "强密码哈希", "B4-1-50", "CI（Run #49291214613）：b4.credentials 实查 hash_algorithm=argon2id，left(password_hash, 10)=$argon2id$", "通过"],
        ["R13", "角色权限矩阵", "B4-1-50", "线上 /api/v1/users 实测（契约 Role 为 admin/teacher/student 三类，未知角色 ta 返回 422）：admin=200、teacher=403、student=403、anonymous=401", "通过"],
        ["R14", "名单导入语义", "B4-1-50", "CI test_roster_import.py（XLSX/XLS/CSV/PDF）全通过：预览 0 写入、确认原子写入、重复确认幂等", "通过"],
        ["R15", "登录限流与错误一致", "B4-1-50", "线上实测：无账号与错密返回一致 401；连续 5 次错密后第 6 次返回 429 且留存 auth.login.throttled 审计", "通过"],
        ["R16", "运维日志与串联", "B4-1-99", "线上 /api/v1/ops/logs 查到 ops.migration.applied（log_id: 27399，Run #49127301184）；X-Correlation-ID 串联 audit.record 与 authz.denied（图 11、图 12）", "通过"],
    ],
    widths=[1.3, 2.8, 2.1, 8.6, 2.2],
)

h(document, "五、已知偏差全量处置记录", 1)
p(document, "1. registration_allowlist 单数表名（RQ-B-4-30）：已闭环。", bold_prefix=None)
p(document, "已在 table-standards.md §2.4/§9 与 table_standards.py NON_PLURAL_TABLE_NAMES 声明为集合名词例外，并补齐 --scope catalog 复数规则与双向单测，B4 双通道均为 0 违规。")
p(document, "2. 日志 correlation_id 缺口与运维动作落库（RQ-B-4-99）：已闭环。", bold_prefix=None)
p(document, "MAIN/host 与 B4 已统一优先继承并回显 X-Correlation-ID，attach_host_log_sink 与 production-prepare.sh 已上线并完成线上实拍。")
p(document, "3. /health/ready B5 路径暴露 & B4/module.yaml 中文注释乱码 & B4/README 过时描述：已同步闭环。", bold_prefix=None)
p(document, "B4/README.md 已按最新能力重写；B4/module.yaml 注释编码与 B5 detail 路径收敛（105 contract paths loaded）已由 Run #49291214613 同步上线验证（B2 健康 detail 编码问题属 B2 范畴，保留注明）。")
p(document, "4. B4-1-20 生产服务器 NATS 配额收敛实测：已闭环。", bold_prefix=None)
p(document, "Run #49291214613（deploy job 151661550728，2026-12-14T13:01:20Z）已执行 MAIN/deploy/ensure-nats-stream.py 原地收敛 AUTOGRADER（max_bytes=23488***24）+ B4_DLQ（max_bytes=33***4432），硬断言 total_quota=268,435,456 B 与 total_stored <= total_quota 通过（total stored=9***4***0 B，ledger_share=0.36%）；部署后 /health/ready 显示 B3 持续正常消费（75 accepted, 0 duplicate deliveries deduplicated）。")

h(document, "附录：契约入口与完整输出", 1)
image(document, "ev-docs.png", "附录图 1  线上 Swagger（/docs）：B4 的契约端点均可在此核对")
p(document, "复验提示：所有线上调用可用 curl 直接重放；本记录中的令牌、cookie 值均已脱敏，"
            "管理员/学生账号见团队内部约定，不写入文档正文。", size=9.5)

document.save(OUT)
print(f"saved {OUT}")
