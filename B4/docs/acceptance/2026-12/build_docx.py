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
run = subtitle.add_run("验收人：张婧钰（B4）   日期：2026-12-09   环境：线上 api.91idc.me + 仓库静态检查")
set_cn_font(run, size=10, color=(79, 85, 96))

p(
    document,
    "本记录按组长模板逐需求项填写。B4 的六条需求全部是后端能力，因此证据形态是"
    "「接口响应 / 数据库与迁移 / 自动化检查与命令行输出 / 运维演练记录」，没有前端页面。"
    "截图均来自本轮真实调用或真实执行；无法在本机复现的项明确标注【待服务器执行】，不写成“通过”。",
    size=10,
)

h(document, "一、验收口径与已采集证据", 1)
p(document, "线上公开端点（无需登录，任何人可复验）：")
code(
    document,
    """GET  https://api.91idc.me/health/ready                  -> 200，含 B4 的 postgres/migration/nats 三项结论
GET  https://api.91idc.me/api/v1/auth/jwks               -> 200，Ed25519 公钥（kty=OKP, crv=Ed25519, alg=EdDSA）
GET  https://api.91idc.me/api/v1/modules/B4/health       -> 200，只返回 {"module":"B4","healthy":true}
GET  https://api.91idc.me/docs                           -> Swagger（全部契约端点可查）""",
)
p(document, "需要登录的证据（本轮使用课程提供的管理员 / 学生测试账号，令牌与 cookie 值均已脱敏）：")
code(
    document,
    """POST /api/v1/auth/session           -> 200；Set-Cookie 带 HttpOnly/SameSite=Strict/Secure
GET  /api/v1/modules    (admin)     -> 200；4 个模块，B4 的 head/契约版本/能力齐全
GET  /api/v1/users      (student)   -> 403 ProblemDetails
GET  /api/v1/audit-records (student)-> 403 ProblemDetails
GET  /api/v1/ops/logs?producer=B4   -> 200；authz.denied 与 audit.record 同一 request_id""",
)
p(document, "仓库侧真实执行（MAIN/.venv 的 Python 3.12）：")
code(
    document,
    """cd B4
python -m autograder_b4.ops.table_standards --scope migrations   # exit 1，29 违规，其中 B4 1 条
python -m ruff check .                                           # All checks passed!""",
)

h(document, "二、逐需求项验收", 1)

# ---------------------------------------------------------------- B4-1-10
h(document, "需求项 B4-1-10：维护数据库的正常运行", 2)
p(document, "（1）需求原文：", bold_prefix=None)
p(document, "数据库的备份/恢复、健康检查、最小权限与迁移顺序都属于“正常运行”的一部分。")
p(document, "（2）验收方式：", bold_prefix=None)
p(document, "接口（就绪探针）+ 数据库（连接权限）+ 命令行（迁移/备份）+ 演练记录。")
p(document, "（3）操作与结果：")
bullet(document, "【已验】GET /health/ready 返回 ready=true；B4 的 detail 为 postgres reachable、migration head 20261118_0012 matches module.yaml、nats reachable（图 1）。")
bullet(document, "【已验】迁移 head 与 module.yaml 一致：module.yaml 声明 20261118_0012，运行时注册表返回同一个值（图 2）。")
bullet(document, "【待服务器】用 b4 应用角色对 b3 表执行 SELECT/CREATE，应由数据库拒绝（permission denied for schema b3）。")
bullet(document, "【待服务器】以超级用户连接串启动，应被配置校验拒绝。")
bullet(document, "【待服务器】备份 + 删除部分行 + 恢复演练，数据应回到备份点；命令与结果引用 B4/docs/phases/active/phase-01 的“备份 / 恢复演练”一节。")
image(document, "ev-health.png", "图 1  就绪探针：B4 的 postgres / migration head / nats 三项结论（真实响应，节选）")
image(document, "ev-registry-vs-manifest.png", "图 2  module.yaml 与运行时注册表对照：契约版本、schema、migration head 一致")
p(document, "（4）结论：部分。", bold_prefix=None)
p(document, "5 项验收点中，健康探针与 head 一致已线上验证；最小权限、拒绝超级用户、备份恢复演练需要在可执行 psql/uv 的服务器环境补图（命令见第五节）。")

# ---------------------------------------------------------------- B4-1-20
h(document, "需求项 B4-1-20：按需维护消息中间件", 2)
p(document, "（1）需求原文：JetStream 拓扑、至少一次投递与去重、死信可查可重放、NATS 故障不影响同步路径、配额与保留。")
p(document, "（2）验收方式：命令行（拓扑/配额/metrics/dlq）+ 集成测试 + 停机演练记录。")
p(document, "（3）操作与结果：")
bullet(document, "【已验（间接）】/health/ready 中 B4 的 detail 含 nats reachable（127.0.0.1:25222），说明运行期确实连上了 broker（图 1）。")
bullet(document, "【待服务器】python -m autograder_b4.ops.messaging provision，再 nats stream ls：DOMAIN_EVENTS / ROSTER_IMPORT / B4_DLQ 三条，subject 与 events.yaml 一致。")
bullet(document, "【待服务器】同一 event_id 投递两次，消费侧只产生一次业务效果（inbox 唯一键）。")
bullet(document, "【待服务器】dlq list 能看到耗尽投递的死信，dlq replay <id> 能重放。")
bullet(document, "【待服务器】停 NATS：登录等同步 API 仍可用、outbox 不丢；python -m autograder_b4.ops.outage_drill 应输出 4/4 PASS。")
bullet(document, "【待服务器】metrics：三条 stream 的 max_bytes 之和 = 资源账本 0.25 GB，且实测 bytes > 0。")
p(document, "（4）结论：部分。仅“NATS 可达”有线上证据；拓扑、去重、DLQ、停机与配额五项需在服务器执行并补图。")

# ---------------------------------------------------------------- B4-1-30
h(document, "需求项 B4-1-30：定义数据库表结构", 2)
p(document, "（1）需求原文：表结构规范成文且可自动校验；b4 平台表通过迁移建立；迁移 head 一致；禁止跨 schema 外键；无手改 DDL。")
p(document, "（2）验收方式：静态检查器 + 迁移文件 + 数据库 catalog + 测试。")
p(document, "（3）操作与结果：")
bullet(document, "【已验】规范检查器真实可运行：281 条 DDL / 52 个迁移文件，退出码 1，共 29 条违规。")
bullet(document, "【已验】B4 名下 1 条违规：registration_allowlist 表名为单数（规则要求复数 snake_case）。其余 28 条属 B2/B3，不计入 B4（图 3、图 4）。")
bullet(document, "【已验】迁移 head 20261118_0012 与 module.yaml 一致（图 2）。")
bullet(document, "【待服务器】--scope catalog 检查真实 b4 schema（应为 0 违规，前提是先完成下面的整改）。")
bullet(document, "【待服务器】在 b4 库中尝试创建跨 schema 外键，应被拒绝；并导出 b4 表清单（16+ 张，含 classes / assignment_notifications 等新表）。")
image(document, "ev-lint-b4.png", "图 3  B4 名下的规范检查结果：1 条违规（registration_allowlist 非复数）")
image(document, "ev-lint.png", "图 4  同一命令的完整输出（29 条违规、按模块归属；B4 只有最后那 1 条）")
p(document, "（4）结论：部分。", bold_prefix=None)
p(document, "检查器与 head 一致性已验证；但当前仓库 B4 自身存在 1 条规范违规，不能写“0 违规”。"
             "该表名来自 20261020_0003 迁移，已存在于生产库，改名会牵动历史迁移与线上数据，"
             "建议采用“文档化例外”方案（见第四节），需团队确认后再定稿。")

# ---------------------------------------------------------------- B4-1-40
h(document, "需求项 B4-1-40：运行期模块注册表", 2)
p(document, "（1）需求原文：注册表可查全量模块（模块名、契约版本、provides/requires、routes、events、schema、迁移 head）；"
            "与 module.yaml / SDK descriptor 三方一致；漂移导致启动失败；B4 不改契约；全量仅管理员可读。")
p(document, "（2）验收方式：接口（管理员 / 学生 / 匿名）+ 清单对照 + 测试（漂移路径）。")
p(document, "（3）操作与结果：")
bullet(document, "【已验】管理员 GET /api/v1/modules 返回 4 个模块，B4 条目含全部字段；contract_version=0.45.0、database_schema=b4、migration_head=20261118_0012（图 5）。")
bullet(document, "【已验】公开端点只暴露存活：GET /api/v1/modules/B4/health 仅返回 module + healthy（图 6）。")
bullet(document, "【已验】学生令牌访问 /api/v1/users 与 /api/v1/audit-records 均为 403 ProblemDetails（图 7）。")
bullet(document, "【部分已验】清单与运行时一致（图 2）；SDK descriptor 一致性由 tests/test_registry.py 覆盖，未单独截图。")
bullet(document, "【待现场/测试证明】重复路由、缺 capability、摘要漂移会让 host 启动失败并点名模块；用 pytest tests/test_registry.py 演示即可，不建议现场改 module.yaml。")
image(document, "ev-modules.png", "图 5  管理员读取全量注册表（B4 条目，令牌已隐去）")
image(document, "ev-b4-health.png", "图 6  公开的模块存活端点只返回最小信息")
image(document, "ev-403.png", "图 7  学生令牌访问管理员端点：403 标准 ProblemDetails")
p(document, "（4）结论：通过（漂移启动失败路径未现场演示，由自动化测试覆盖）。", bold_prefix=None)

# ---------------------------------------------------------------- B4-1-50
h(document, "需求项 B4-1-50：用户管理 API", 2)
p(document, "（1）需求原文：短期 JWT + JWKS 本地验签；刷新凭据只在 HttpOnly cookie；强哈希；四类角色；"
            "管理 API 仅管理员且留审计；名单导入语义；登录失败保护；敏感操作入审计。")
p(document, "（2）验收方式：接口（登录/JWKS/越权/审计）+ 数据库（哈希、名单）+ 受控尝试（限流）。")
p(document, "（3）操作与结果：")
bullet(document, "【已验】GET /api/v1/auth/jwks 返回 Ed25519 公钥（kty=OKP、crv=Ed25519、kid、use=sig、alg=EdDSA），其他模块可本地验签（图 8）。")
bullet(document, "【已验】登录响应的 Set-Cookie 带 HttpOnly、SameSite=Strict、Secure、Max-Age，Path 受限；响应体只含 access_token/expires_in/角色（图 9）。")
bullet(document, "【已验】学生令牌调用 /api/v1/users、/api/v1/audit-records 均 403，且 detail 说明所需角色（图 7）。")
bullet(document, "【已验】越权请求留下审计：同一 request_id 下同时有 authz.denied 日志与 audit.record（action=authz.denied、outcome=denied、actor_user_id、correlation_id）（图 10）。")
bullet(document, "【待服务器】credentials.password_hash 为 $argon2id$ 前缀（或 bcrypt），无明文/可逆。")
bullet(document, "【待现场】四类角色（student/teacher/assistant/admin）授权：用四类账号各调一次受控端点，越权均 403。")
bullet(document, "【待现场】名单导入：确认前零写入、确认幂等、被拒行出现在结果报告（先查 count，再确认，再重复确认）。")
bullet(document, "【待现场】登录失败保护：连续错误应出现 429/锁定，且“用户不存在”与“密码错误”响应不可区分（注意不要锁死管理员账号）。")
image(document, "ev-jwks.png", "图 8  JWKS：Ed25519 公钥（kty=OKP / crv=Ed25519 / alg=EdDSA）")
image(document, "ev-login-headers.png", "图 9  登录响应头：HttpOnly、SameSite=Strict、Secure；cookie 值已脱敏")
image(document, "ev-audit-logs.png", "图 10  越权留审计：日志行与审计行同一 request_id（真实数据）")
p(document, "（4）结论：部分。", bold_prefix=None)
p(document, "8 项验收点中 4 项（JWT/JWKS、cookie、管理员专属+403、审计）已线上验证；强哈希、四角色全覆盖、"
             "名单导入语义、登录失败保护需要在服务器/受控账号下补图。")

# ---------------------------------------------------------------- B4-1-99
h(document, "需求项 B4-1-99：运行日志", 2)
p(document, "（1）需求原文：JSON 行结构化（producer、request_id、user_id）；脱敏；异常有级别；运维动作可追溯；correlation_id 可串联。")
p(document, "（2）验收方式：日志接口 + 脱敏扫描 + 运维命令执行后的日志。")
p(document, "（3）操作与结果：")
bullet(document, "【已验】B4 日志行是 JSON：含 log_id、timestamp、level、event、producer=B4、process、request_id、fields，事件如 authz.denied / audit.record / registry.read / auth.session.created（图 10）。")
bullet(document, "【已验】级别可用：认证/授权拒绝为 warn，审计记录为 info（图 10）。")
bullet(document, "【已验】脱敏抽检：对最近 16 条 B4 日志扫描，未出现 password/secret/cookie/DSN/refresh_token/api_key 字段，未出现 JWT 形态串或 Argon2 哈希；唯一命中的 “authorization” 是 target_type 取值，不是凭据（图 10 底部说明）。")
bullet(document, "【待服务器】运维动作日志：执行迁移、备份、健康检查后，应分别出现 ops.migration.* / ops.backup.* / 健康状态变化记录。")
bullet(document, "【待修】correlation_id 串联：审计行有 correlation_id，但对应日志行的 correlation_id 为 null；目前只能靠 request_id 串联，RQ-B-4-99 验收 5 尚未完全满足（图 10）。")
p(document, "（4）结论：部分。结构化、级别、脱敏抽检 3 项已验；运维动作日志待补；correlation_id 存在真实缺口，需修后再验。")

h(document, "三、结论汇总", 1)
table(
    document,
    ["需求项", "已验 / 总项", "结论", "说明"],
    [
        ["B4-1-10 数据库运行", "2 / 5", "部分", "健康探针、head 一致已验；权限/超级用户/备份恢复待服务器"],
        ["B4-1-20 消息中间件", "1 / 5（间接）", "部分", "仅 nats 可达有线上证据；拓扑/去重/DLQ/停机/配额待服务器"],
        ["B4-1-30 表结构", "2 / 5", "部分", "检查器可跑、head 一致；B4 自身 1 条规范违规待整改"],
        ["B4-1-40 注册表", "4 / 5", "通过*", "*漂移启动失败由 test_registry 覆盖，未现场演示"],
        ["B4-1-50 用户管理", "4 / 8", "部分", "JWT/cookie/403/审计已验；哈希/四角色/名单/限流待补"],
        ["B4-1-99 日志", "3 / 5", "部分", "结构化/级别/脱敏已验；运维日志待补；correlation_id 待修"],
    ],
    widths=[4.4, 3.0, 2.0, 7.6],
)

h(document, "四、已知偏差与风险（需要先决策）", 1)
p(document, "1. registration_allowlist 表名为单数（RQ-B-4-30 违规）。", bold_prefix=None)
p(document, "该表由迁移 20261020_0003 建立，已存在于生产库。两条路：")
bullet(document, "方案 A（改名）：新增迁移 ALTER TABLE ... RENAME，并改代码引用。风险：历史迁移文本里仍是旧名，静态检查器继续报违规；生产数据迁移不可逆，不建议在验收前做。")
bullet(document, "方案 B（文档化例外）：在 table-standards.md §2.4 增加第三种情况并说明理由，在 NON_PLURAL_TABLE_NAMES 精确声明 (B4, registration_allowlist)，同步补测试。风险：需要团队认可“例外”的理由，不能写成“为了过检查”。")
p(document, "在决策前，本记录如实写“1 条违规”，不写“0 条”。")
p(document, "2. 日志 correlation_id 缺口。", bold_prefix=None)
p(document, "审计行有 correlation_id，日志行为 null。需要定位日志发射点是否透传了 trace/correlation，修复后再做 RQ-B-4-99 验收 5。")
p(document, "3. /health/ready 的 B5 detail 暴露发布路径。", bold_prefix=None)
p(document, "公开端点返回了 /opt/autograder/releases/... 的绝对路径，建议收敛为“契约路径数量”等非敏感表述。")
p(document, "4. B2 的健康 detail 出现乱码。", bold_prefix=None)
p(document, "本轮 health 响应里 B2 的中文 detail 是双重编码（“猫炉聞…”），虽不属 B4，但会影响整体演示观感，建议转给 B2 修复。")
p(document, "5. B4/README 仍写“当前状态：骨架 / 没有任何业务能力”。", bold_prefix=None)
p(document, "这是验收前的第一印象风险：老师打开 README 会误判“没实现”。应按真实能力改写（身份/课程/名单/审计/注册表/消息/日志均已落地）。")

h(document, "五、待补证据清单（服务器执行）", 1)
table(
    document,
    ["验收点", "命令", "期望", "截图位置"],
    [
        ["最小权限", 'psql "$DATABASE_URL" -c "select count(*) from b3.questions"', "permission denied for schema b3", "B4-1-10"],
        ["拒绝超级用户", "DATABASE_URL=<superuser DSN> uvicorn ... 或启动测试", "ConfigurationError：角色过度授权", "B4-1-10"],
        ["迁移从零", "uv run alembic upgrade head（空库）", "16+ 张表；alembic_version_b4=head", "B4-1-10 / 30"],
        ["备份恢复", "uv run python -m autograder_b4.ops.backup --container b4-postgres-1 + runbook §5", "PGDMP 魔数；恢复后行数回到备份点", "B4-1-10"],
        ["消息拓扑", "uv run python -m autograder_b4.ops.messaging provision && nats stream ls", "三条 stream；subject 与 events.yaml 一致", "B4-1-20"],
        ["去重", "同一 event_id 投递两次", "一次业务效果", "B4-1-20"],
        ["DLQ", "uv run python -m autograder_b4.ops.messaging dlq list / replay <id>", "可查、可重放", "B4-1-20"],
        ["停机演练", "uv run python -m autograder_b4.ops.outage_drill", "4/4 PASS；同步 API 可用", "B4-1-20"],
        ["配额", "uv run python -m autograder_b4.ops.messaging metrics", "三条配额合计 = 0.25 GB；实测 > 0", "B4-1-20"],
        ["catalog 检查", "uv run python -m autograder_b4.ops.table_standards --scope catalog", "0 违规（整改后）", "B4-1-30"],
        ["跨 schema FK", "psql：CREATE TABLE b4.x(... REFERENCES b3.questions(...))", "被拒绝", "B4-1-30"],
        ["强哈希", "psql：select left(password_hash,9) from b4.credentials limit 1", "$argon2id$ 或 $2b$", "B4-1-50"],
        ["四角色", "四类账号各调 /api/v1/users（或受控端点）", "仅管理员 200，其余 403", "B4-1-50"],
        ["名单导入", "创建导入 → mapping → confirm；确认前后 count 对比；重复 confirm", "确认前 0 行；确认后 N 行；重复仍 N 行", "B4-1-50"],
        ["登录限流", "连续错误登录（用非管理员测试账号）", "429/锁定；用户不存在与密码错误不可区分", "B4-1-50"],
        ["运维日志", "执行迁移/备份后查 /api/v1/ops/logs", "ops.migration.* / ops.backup.* 出现", "B4-1-99"],
    ],
    widths=[3.0, 7.4, 5.2, 2.4],
)

h(document, "附录：契约入口与完整输出", 1)
image(document, "ev-docs.png", "附录图 1  线上 Swagger（/docs）：B4 的契约端点均可在此核对")
p(document, "复验提示：所有线上调用可用 curl 直接重放；本记录中的令牌、cookie 值均已脱敏，"
            "管理员/学生账号见团队内部约定，不写入文档正文。", size=9.5)

document.save(OUT)
print(f"saved {OUT}")
