"""Build the B1 acceptance document (DOCX + Markdown) from the captured screenshots.

The structure mirrors the team lead's sample: 需求项 → 1、2、3 小项 →（1）前端页面 /（2）操作 /（3）结论，
每一处结论都由一张截图支撑。Run after the capture script has produced screenshots/.
"""

from __future__ import annotations

import pathlib

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

ROOT = pathlib.Path(__file__).resolve().parents[2] / "B1" / "docs" / "acceptance"
SHOTS = ROOT / "screenshots"

DATE = "2026-12-10（初验）；2026-12-13（D1–D3 复测通过）"
SITE = "https://www.91idc.me/"
DEPLOY = (
    "初验：4a29d9e 之后前端包 + 后端 releases/e0f203f 起；"
    "复测：commit 0a5c66c（GitHub Actions Run #49127301184，运行版本 0a5c66c6788ef463e183ea8cd9771b7305df8fb9-49127301184-1）"
)

# ------------------------------------------------------------------ 文档内容（单一数据源）
# 每项：需求项原文 → 小项列表（名称 / 前端页面图 / 操作步骤[(文字, 图)] / 结论 / 备注）
REQUIREMENTS = [
    {
        "id": "RQ-B-1-10",
        "title": "同学信息管理，导入 pdf, xlsx 格式同学信息，包含姓名、学号、课程编号、课序号等",
        "items": [
            {
                "name": "同学信息管理（账号列表与字段）",
                "page": ("用户管理页：账号列表按姓名 / 用户名 / 学号 / 所属班级 / 角色 / 状态展示，右侧是「筛选」与「创建用户」。",
                         "b1-1-10-01-users-list.png"),
                "ops": [
                    ("2026-12-13 线上复测（Run #49127301184 / commit 0a5c66c）：在 /app/admin/users 关键词检索学号「2024141460052」"
                     "与姓名「于天名」，均精确返回「于天名 · starshipmiyabi · 2024141460052 · 计金班」（且无匹配时展示提示与「清除筛选」按钮）。",
                     "d1_users_search.png"),
                    ("2026-12-10 初验留档（修复前）：在「关键词」里输入 testuser，当时筛选结果为空，暴露缺陷 D1。",
                     "b1-1-10-02-users-search.png"),
                ],
                "verdict": "已复测通过",
                "note": "初验暴露的缺陷 D1 已于 fdcae12 / 0a5c66c 修复上线，2026-12-13 线上 Playwright 复测关键词按学号/姓名检索均正常命中。",
            },
            {
                "name": "导入 XLSX 名单",
                "page": ("课程与名单 → 汇入名单：选择名单归属（课程 08 / 课序号 1 / 班级 开发者小组）后上传文件。",
                         "b1-1-10-03-import-panel.png"),
                "ops": [
                    ("上传 b1-roster.xlsx（表头：学号 / 姓名 / 课程编号 / 课序号；两行数据）。解析结果："
                     "「检测到的列：学号、姓 名、课程编号、课序号，表头位于第 1 行」，通过校验的行 2、被拒绝的行 0，"
                     "并明确提示「确认之前，B4 数据库中不会有任何名单写入」。",
                     "b1-1-10-04-xlsx-preview.png"),
                    ("点「确认写入名单」后出现已导入回执，名单人数由 8 人变为 10 人（新增验收学生戊、己）。",
                     "b1-1-10-05-xlsx-imported.png"),
                ],
                "verdict": "通过",
                "note": "文件级课程核对对 XLSX 显示「无法从文件核对课程信息」（XLSX 无文档元数据），列已识别且导入正常，记入风险 D4。",
            },
            {
                "name": "导入 PDF 名单",
                "page": ("同一导入页，选择归属后上传 b1-roster.pdf（文本型 PDF，中文表头）。",
                         "b1-1-10-06-pdf-preview.png"),
                "ops": [
                    ("PDF 解析结果与 XLSX 一致：列识别为 学号 / 姓名 / 课程编号 / 课序号，通过校验 2 行（验收学生庚、辛），"
                     "被拒绝 0 行。",
                     "b1-1-10-06-pdf-preview.png"),
                    ("确认写入后班级人数变为 10 → 12，两名学生进入名单。",
                     "b1-1-10-07-pdf-imported.png"),
                ],
                "verdict": "通过",
                "note": "中文文本型 PDF 可正确抽取中文姓名，与需求「导入 pdf 格式同学信息」一致。",
            },
        ],
    },
    {
        "id": "RQ-B-1-20",
        "title": "同学信息编辑功能，操作需要权限控制",
        "items": [
            {
                "name": "编辑学号（写操作）",
                "page": ("用户管理 → 目标账号行「详情」→「补录 / 修改学号」表单。",
                         "b1-1-20-01-edit-form.png"),
                "ops": [
                    ("把 testuser 的学号改为 TESTUSER001A 并保存，列表即时刷新为新学号。",
                     "b1-1-20-02-edit-saved.png"),
                    ("再改回 TESTUSER001，确认编辑可重复且落库（验收后已恢复原值）。",
                     "b1-1-20-02b-edit-restored.png"),
                ],
                "verdict": "通过",
                "note": "",
            },
            {
                "name": "变更角色 / 停用账号",
                "page": ("同一账号行的「变更角色」弹窗：显示账号、原角色 → 新角色、新角色下拉。",
                         "b1-1-20-03-change-role.png"),
                "ops": [
                    ("「停用账号」弹窗：说明停用是软停用（历史成绩与名单不变），需要二次确认。本次只截图未确认，避免影响其它验收。",
                     "b1-1-20-04-deactivate.png"),
                ],
                "verdict": "通过",
                "note": "两处弹窗都带「确认 / 取消」，符合「操作需要权限控制」的二次确认语义。",
            },
            {
                "name": "权限控制（学生视角）",
                "page": ("学生账号 testuser 直接访问 /app/admin/users。",
                         "b1-1-20-05-student-forbidden-users.png"),
                "ops": [
                    ("同一账号访问 /app/roster（课程与名单），同样被拦下。",
                     "b1-1-20-06-student-forbidden-roster.png"),
                ],
                "verdict": "通过",
                "note": "两页都渲染「无权限」面板而非数据，导航栏也没有这两个入口。",
            },
        ],
    },
    {
        "id": "RQ-B-1-30",
        "title": "成绩显示，按班级、按课程显示课程成绩，提供查询功能",
        "items": [
            {
                "name": "按课程 / 按班级显示成绩",
                "page": ("成绩页：课程、课序号、题目、学号/姓名查询、起止时间；下方是班级汇总卡与明细表。",
                         "b1-1-30-01-grades-course.png"),
                "ops": [
                    ("选择课程 08 · Python编程与实践作业后，汇总卡显示已完成 4 人 / 未完成 4 人 / 平均分 84.31 / 通过率 85%。",
                     "b1-1-30-02-grades-query.png"),
                    ("课序号（班级）下拉可选，切换后明细与汇总跟随。",
                     "b1-1-30-05-grades-drilldown.png"),
                ],
                "verdict": "通过",
                "note": "",
            },
            {
                "name": "学号 / 姓名查询",
                "page": ("2026-12-13 线上复测（Run #49127301184 / commit 0a5c66c）：课程 08 筛选前汇总为 已完成 4 / 未完成 8 / 平均分 82.79 / 通过率 83%（77 行）；"
                         "在「学号 / 姓名查询」输入 2024141460017（金智超）后，班级汇总卡实时联动更新为 已完成 0 人 / 未完成 1 人 / 平均分 69.5 / 通过率 75%（5 行）。",
                         "d1_grades_matched.png"),
                "ops": [
                    ("2026-12-13 线上复测：输入「不存在的学生zzz」时，空态精确提示「当前课程名单中未找到匹配「不存在的学生zzz」的学生」"
                     "并提供「清除筛选」按钮，不再与查询未生效混淆。",
                     "d1_grades_not_in_roster.png"),
                    ("2026-12-10 初验留档（修复前）：当时输入 2024141460052 后明细仍为 0 行且汇总卡未随查询变化（原缺陷 D1）。",
                     "b1-1-30-03-grades-student-number.png"),
                    ("2026-12-10 初验留档（修复前）：当时输入「不存在的学生zzz」的空态基线图。",
                     "b1-1-30-04-grades-empty.png"),
                ],
                "verdict": "已复测通过",
                "note": "缺陷 D1 已闭环：useGradeIdentities.ts 新增 byStudentId 兜底，GradesPage.tsx 使汇总卡/分布图与 SubmissionMatrix 随查询词实时联动，空态精确区分 not-in-roster 与 no-submissions。",
            },
            {
                "name": "学生视角只看到本人",
                "page": ("学生账号打开 /app/grades：没有班级/姓名查询与导出入口，只显示本人成绩。",
                         "b1-1-30-07-student-grades.png"),
                "ops": [],
                "verdict": "通过",
                "note": "",
            },
        ],
    },
    {
        "id": "RQ-B-1-40",
        "title": "作业题目显示，题干包含文字和图形",
        "items": [
            {
                "name": "题干文字（教师侧题目详情）",
                "page": ("题目「两数之和」详情：题干、示例、提示、IO 规范说明均为正常富文本。",
                         "b1-1-40-01-question-stem-image.png"),
                "ops": [],
                "verdict": "通过（文字部分）",
                "note": "",
            },
            {
                "name": "题干图形",
                "page": ("2026-12-13 线上复测（Run #49127301184 / commit 0a5c66c）：教师端题目「两数之和」（d50951e9-91f3-470a-8280-5c5690a69016）"
                         "详情页实测 img[data-testid=\"stem-asset\"] 加载完成（complete === true，699×765，原资产 494c8429-6d39-493a-aab2-7adcb31f2270 为 58,244 B 白底示例 PNG）；"
                         "styles.css 为 .stem img 增加边框（0.666667px solid rgb(227, 229, 233)）、表面底色与圆角（8px）后边界清晰可见。",
                         "d2_teacher_stem_image.png"),
                "ops": [
                    ("2026-12-13 线上复测：学生端 testuser 作业工作区（/app/assignments/d3970008-6ed0-424f-a083-aaf679b614d4）同一道题的题干图形"
                     "同样带清晰边框正常渲染（699×765）。",
                     "d2_student_stem_image.png"),
                    ("2026-12-10 初验留档（修复前）：当时白底示例截图因无边框融入页面背景被误判为未渲染（教师端）。",
                     "b1-1-40-01-question-stem-image.png"),
                    ("2026-12-10 初验留档（修复前）：学生工作区修复前基线对照图。",
                     "b1-1-40-02-student-stem-image.png"),
                ],
                "verdict": "已复测通过",
                "note": "缺陷 D2 已闭环：经核实原图即白底示例图截图，补充 .stem img 边框与留白成帧后，教师端与学生端均实测 complete === true（699×765）。",
            },
        ],
    },
    {
        "id": "RQ-B-1-50",
        "title": "作业答案提交，接收同学提交的作业答案，使用 API 接口发送到 B-2 模块",
        "items": [
            {
                "name": "网页直接输入并提交",
                "page": ("学生作业工作区：左侧题干与示例，右侧「代码作答区」（支持 .txt 或直接输入）。",
                         "b1-1-50-01-student-workspace.png"),
                "ops": [
                    ("输入答案后点「提交本题」：出现「提交已受理，正在进行提交…」，本题当前结果为「处理中」，"
                     "并记下提交时间 2026-12-10 11:25:11。",
                     "b1-1-50-02-student-submitted.png"),
                    ("「AI 评价与评测结果」页签随后给出本次提交的评测状态与历史记录。",
                     "b1-1-50-03-student-evaluation.png"),
                ],
                "verdict": "通过",
                "note": "提交由 B1 通过 API 交给 B2（前端只上传答案，判分在 B2），与需求文字一致。",
            },
            {
                "name": "上传 .txt 文件提交",
                "page": ("工作区「选择文件」控件接受 .txt，选择后与直接输入等价。",
                         "b1-1-50-04-txt-upload.png"),
                "ops": [],
                "verdict": "通过",
                "note": "",
            },
        ],
    },
    {
        "id": "RQ-B-1-60",
        "title": "成绩导出，按班级、课程等形式导出成绩",
        "items": [
            {
                "name": "导出对话框（格式与列）",
                "page": ("成绩页 →「导出成绩」：格式可选 XLSX / CSV，导出范围跟随当前筛选，"
                         "固定列（学号/姓名/课程/班级/题目/得分/满分/提交时间）与可选列都列在对话框里。",
                         "b1-1-60-01-export-modal.png"),
                "ops": [
                    ("2026-12-13 线上复测（Run #49127301184 / commit 0a5c66c）：Playwright 拦截 GET /api/v1/grades/export（勾选 state），"
                     "XLSX 与 CSV 请求均携带去重后的全部必选列（REQUIRED_EXPORT_FIELDS）+ state 并返回 200；捕获真实 download 事件并解析"
                     "「Python编程与实践作业-成绩.xlsx」与「.csv」，均含 1 行中文表头 + 77 行成绩数据；顶部筛选面板（grades-filter-panel）内"
                     "立即可见「成绩已下载：Python编程与实践作业-成绩.csv」（visibleInViewport: true）。",
                     "d3_grades_export.png"),
                    ("2026-12-10 初验留档（修复前）：初验点击下载后回到成绩页，但成功横幅位于页底且未捕获导出请求与下载文件。",
                     "b1-1-60-02-export-downloaded.png"),
                ],
                "verdict": "已复测通过",
                "note": "缺陷 D3 已闭环：useGrades.ts 显式拼接全部必选列，GradesPage.tsx 将成功横幅移入顶部筛选面板，XLSX/CSV 实测导出 1 行中文表头 + 77 行数据。",
            },
        ],
    },
    {
        "id": "RQ-B-1-99",
        "title": "生成并记录运行日志",
        "items": [
            {
                "name": "日志总览",
                "page": ("运维日志中心 → 总览：各模块健康卡、24h 告警数、日志存储与保留策略。",
                         "b1-1-99-01-logs-overview.png"),
                "ops": [],
                "verdict": "通过",
                "note": "",
            },
            {
                "name": "日志检索与结构化详情",
                "page": ("日志检索页签：模块 / 级别 / 事件名（支持片段）/ 关联 ID / IO 类型 / 关键词，"
                         "下方是运行日志列表。",
                         "b1-1-99-02-logs-search.png"),
                "ops": [
                    ("点击任意一行，右侧抽屉展示该条日志的完整结构化 JSON（敏感字段为 [REDACTED]）。",
                     "b1-1-99-03-log-drawer.png"),
                ],
                "verdict": "通过",
                "note": "",
            },
            {
                "name": "链路追踪",
                "page": ("链路追踪页签：输入关联 ID / 请求 ID 后按时间顺序列出同一链路的全部事件。",
                         "b1-1-99-04-log-trace.png"),
                "ops": [],
                "verdict": "通过",
                "note": "",
            },
        ],
    },
]

RETEST_SUMMARY = [
    (
        "D1",
        "RQ-B-1-30 / RQ-B-1-10",
        "useGradeIdentities.ts 新增 byStudentId 兜底；GradesPage.tsx 使汇总卡/图表及 SubmissionMatrix 随 studentQuery 联动并区分 not-in-roster / no-submissions 空态；UsersPage.tsx 补充空态提示与清除筛选。",
        "课程 08 搜索 2024141460017 后汇总卡即时联动为 已完成 0 / 未完成 1 / 平均分 69.5 / 通过率 75%（5 行）；搜索「不存在的学生zzz」精确提示名单无匹配；/app/admin/users 检索 2024141460052 与「于天名」均正常命中。",
        "已复测通过",
    ),
    (
        "D2",
        "RQ-B-1-40",
        "核实资产 494c8429-6d39-493a-aab2-7adcb31f2270（58,244 B PNG）为白底示例截图；styles.css 为 .stem img 增加边框、表面底色与圆角成帧。",
        "教师端题目「两数之和」与学生端 testuser 作业页均实测 img[data-testid=\"stem-asset\"] complete === true、699×765，border: 0.666667px solid rgb(227, 229, 233)，borderRadius: 8px。",
        "已复测通过",
    ),
    (
        "D3",
        "RQ-B-1-60",
        "useGrades.ts 显式拼接去重后的 REQUIRED_EXPORT_FIELDS + 可选列；GradesPage.tsx 将 export-success 横幅移入顶部 grades-filter-panel 内。",
        "Playwright 拦截 GET /api/v1/grades/export（勾选 state），XLSX 与 CSV 均携带必选列+state 返回 200；解析下载文件均为 1 行中文表头 + 77 行成绩数据；顶部筛选区内立即可见成功横幅（visibleInViewport: true）。",
        "已复测通过",
    ),
]

DEFECTS = [
    {
        "id": "D1",
        "level": "高 · 已复测通过",
        "title": "用户管理「关键词」与成绩页「学号/姓名查询」输入后不生效",
        "detail": (
            "初验现象（2026-12-10）：两处输入框都能接受输入，但列表未按输入过滤、汇总卡不随查询变化。\n"
            "修复与复测（2026-12-13，commit 0a5c66c / Run #49127301184）：useGradeIdentities.ts 新增 byStudentId 兜底映射，"
            "GradesPage.tsx 使 rowsForSummary 与 rosterForSummary 随 studentQuery 同步过滤并联动汇总卡/分布图、空态精确区分 not-in-roster 与 no-submissions，"
            "SubmissionMatrix.tsx 同步跟随查询词过滤，UsersPage.tsx 补充空态提示与「清除筛选」。线上 Playwright 复测：课程 08 搜索 2024141460017（金智超）"
            "后汇总卡由 4/8/82.79/83% 即时更新为 0/1/69.5/75%，搜索「不存在的学生zzz」明确提示名单查无此人；/app/admin/users 搜索 2024141460052 与「于天名」均正常命中。"
        ),
        "evidence": [
            "d1_grades_matched.png",
            "d1_grades_not_in_roster.png",
            "d1_users_search.png",
            "b1-1-10-02-users-search.png",
            "b1-1-30-03-grades-student-number.png",
        ],
    },
    {
        "id": "D2",
        "level": "高 · 已复测通过",
        "title": "题干中的图片在页面上不渲染（需求「题干包含文字和图形」未达成）",
        "detail": (
            "初验现象（2026-12-10）：题目「两数之和」的题干 Markdown 含 `/api/v1/questions/<id>/assets/<asset>`，但页面视觉上与文字融为一体。\n"
            "根因与复测（2026-12-13，commit 0a5c66c / Run #49127301184）：实测下载资产 494c8429-6d39-493a-aab2-7adcb31f2270（58,244 B PNG），"
            "确认原图本身即为白底「示例 1…提示」截图，原页面因无边框融入白色背景被误判为文字；styles.css 为 .stem img 增加边框、表面底色与圆角成帧后，"
            "教师详情页与学生 testuser 作业页（/app/assignments/d3970008-6ed0-424f-a083-aaf679b614d4）均实测 img[data-testid=\"stem-asset\"] "
            "complete === true、699×765，border: 0.666667px solid rgb(227, 229, 233)，borderRadius: 8px，视觉边界清晰。"
        ),
        "evidence": [
            "d2_teacher_stem_image.png",
            "d2_student_stem_image.png",
            "b1-1-40-01-question-stem-image.png",
            "b1-1-40-02-student-stem-image.png",
        ],
    },
    {
        "id": "D3",
        "level": "中 · 已复测通过",
        "title": "成绩导出的下载动作未观察到 /api/v1/grades/export 请求",
        "detail": (
            "初验现象（2026-12-10）：点「下载」后回到成绩页但未捕获 /api/v1/grades/export 请求及导出文件内容。\n"
            "修复与复测（2026-12-13，commit 0a5c66c / Run #49127301184）：useGrades.ts 修正 columns 参数拼接（勾选可选列时显式包含去重后的全部 REQUIRED_EXPORT_FIELDS），"
            "GradesPage.tsx 将 export-success 横幅移入顶部 grades-filter-panel 内。线上 Playwright 复测：勾选可选列 state 后，XLSX 与 CSV 请求均携带完整必选列 + state 返回 200；"
            "捕获真实 download 事件并解析「Python编程与实践作业-成绩.xlsx」与「.csv」，均含 1 行中文表头 + 77 行成绩数据；顶部筛选面板内立即可见成功横幅（visibleInViewport: true）。"
        ),
        "evidence": [
            "d3_grades_export.png",
            "b1-1-60-01-export-modal.png",
            "b1-1-60-02-export-downloaded.png",
        ],
    },
    {
        "id": "D4",
        "level": "低",
        "title": "名单导入的文件级课程核对对 XLSX / PDF 显示「无法从文件核对课程信息」",
        "detail": (
            "两份样例的列识别都正确（学号/姓名/课程编号/课序号），但没有文档级课程元数据，"
            "因此「文件里的课程编号-课序号 是否与所选一致」这项核对是「无法核对」而不是「一致」。"
            "导入仍可进行，建议在文档或界面里说明该核对依赖文件元数据。"
        ),
        "evidence": ["b1-1-10-04-xlsx-preview.png", "b1-1-10-06-pdf-preview.png"],
    },
]

UNCOVERED = [
    "（已闭环）成绩导出文件的**内容**（列值、行数是否与筛选一致）：已于 2026-12-13 线上复测闭环（XLSX 与 CSV 均解析验证含 1 行中文表头 + 77 行成绩数据）。",
    "B1→B2 的提交**接口调用明细**（method / URL / 状态码）以页面状态与时间戳作为间接证据，"
    "抓包清单见 screenshots/network-1-50-02.json，未做成截图卡。",
    "名单导入的跨课程校验（文件 08-1 选成 07-1 应报「不一致并禁止确认」）：本次只验了匹配路径。",
    "并发与错误路径（409/403/422）的界面呈现：本文件只覆盖主流程。",
]


def build_markdown() -> str:
    lines = ["# B1（UI 用户界面）验收记录", "", f"- 验收日期：{DATE}",
             f"- 验收地址：{SITE}", f"- 部署版本：{DEPLOY}",
             "- 验收账号：admin（管理员）、testuser（学生）", "",
             "## 2026-12-13 复测闭环汇总（Run #49127301184 / commit 0a5c66c）", "",
             "| 缺陷编号 | 需求项 | 代码修复摘要 | 线上 Playwright 实测结果 | 结论 |",
             "|---|---|---|---|---|"]
    for defect_id, req_id, fix_summary, result_text, status in RETEST_SUMMARY:
        lines.append(f"| **{defect_id}** | `{req_id}` | {fix_summary} | {result_text} | **{status}** |")
    lines.append("")
    for requirement in REQUIREMENTS:
        lines.append(f"## 需求项 {requirement['id']}：{requirement['title']}")
        lines.append("")
        for index, item in enumerate(requirement["items"], start=1):
            lines.append(f"### {index}、{item['name']}")
            lines.append("")
            lines.append(f"（1）前端页面：{item['page'][0]}  \n![{item['page'][1]}](screenshots/{item['page'][1]})")
            lines.append("")
            if item["ops"]:
                lines.append("（2）操作：")
                for op_index, (text, shot) in enumerate(item["ops"]):
                    letter = "ABCDEFG"[op_index]
                    lines.append(f"- {letter}. {text}  \n  ![{shot}](screenshots/{shot})")
                lines.append("")
            else:
                lines.append("（2）操作：无（本项为只读展示，见图）。")
                lines.append("")
            lines.append(f"（3）结论：{item['verdict']}")
            if item["note"]:
                lines.append(f"  备注：{item['note']}")
            lines.append("")
    lines.append("## 缺陷清单")
    lines.append("")
    for defect in DEFECTS:
        lines.append(f"### {defect['id']}（{defect['level']}）：{defect['title']}")
        lines.append("")
        lines.append(defect["detail"])
        lines.append("")
        for shot in defect["evidence"]:
            lines.append(f"![{shot}](screenshots/{shot})")
        lines.append("")
    lines.append("## 未覆盖 / 待确认")
    lines.append("")
    for entry in UNCOVERED:
        lines.append(f"- {entry}")
    lines.append("")
    return "\n".join(lines)


def add_picture(document: Document, name: str) -> None:
    # 用缩到 1500px 宽、JPEG 82 的副本嵌入：截图原始尺寸是 2880px（DPR=2），
    # 直接嵌入会让 docx 接近 20MB，粘到在线文档里很慢。
    compact = ROOT / "_compact" / (pathlib.Path(name).stem + ".jpg")
    path = compact if compact.exists() else SHOTS / name
    if not path.exists():
        document.add_paragraph(f"[缺图：{name}]")
        return
    document.add_picture(str(path), width=Cm(15.5))
    last = document.paragraphs[-1]
    last.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption = document.add_paragraph(name.replace(".png", ""))
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.runs[0].font.size = Pt(9)


def build_docx() -> pathlib.Path:
    document = Document()
    style = document.styles["Normal"]
    style.font.name = "微软雅黑"
    style.font.size = Pt(10.5)

    document.add_heading("B1（UI 用户界面）验收记录", level=0)
    meta = document.add_paragraph()
    meta.add_run(
        f"验收日期：{DATE}　验收地址：{SITE}　部署版本：{DEPLOY}　验收账号：admin（管理员）/ testuser（学生）"
    ).font.size = Pt(9.5)

    document.add_heading("2026-12-13 复测闭环汇总（Run #49127301184 / commit 0a5c66c）", level=1)
    summary_table = document.add_table(rows=1, cols=5)
    summary_table.style = "Table Grid"
    for idx, label in enumerate(["缺陷编号", "需求项", "代码修复摘要", "线上 Playwright 实测结果", "结论"]):
        run = summary_table.rows[0].cells[idx].paragraphs[0].add_run(label)
        run.bold = True
        run.font.size = Pt(9)
    for row in RETEST_SUMMARY:
        cells = summary_table.add_row().cells
        for idx, value in enumerate(row):
            run = cells[idx].paragraphs[0].add_run(value)
            run.font.size = Pt(8.5)

    for requirement in REQUIREMENTS:
        document.add_heading(f"需求项 {requirement['id']}：{requirement['title']}", level=1)
        for index, item in enumerate(requirement["items"], start=1):
            document.add_heading(f"{index}、{item['name']}", level=2)
            document.add_paragraph(f"（1）前端页面：{item['page'][0]}")
            add_picture(document, item["page"][1])
            if item["ops"]:
                document.add_paragraph("（2）操作：")
                for op_index, (text, shot) in enumerate(item["ops"]):
                    letter = "ABCDEFG"[op_index]
                    document.add_paragraph(f"{letter}. {text}")
                    add_picture(document, shot)
            else:
                document.add_paragraph("（2）操作：无（本项为只读展示，见图）。")
            verdict = document.add_paragraph()
            verdict.add_run(f"（3）结论：{item['verdict']}").bold = True
            if item["note"]:
                document.add_paragraph(f"备注：{item['note']}")

    document.add_heading("缺陷清单", level=1)
    for defect in DEFECTS:
        document.add_heading(f"{defect['id']}（{defect['level']}）：{defect['title']}", level=2)
        document.add_paragraph(defect["detail"])
        for shot in defect["evidence"]:
            add_picture(document, shot)

    document.add_heading("未覆盖 / 待确认", level=1)
    for entry in UNCOVERED:
        document.add_paragraph(entry, style="List Bullet")

    target = ROOT / "B1-验收记录.docx"
    document.save(str(target))
    return target


if __name__ == "__main__":
    md = build_markdown()
    (ROOT / "B1-验收记录.md").write_text(md, encoding="utf-8")
    docx_path = build_docx()
    print("markdown:", ROOT / "B1-验收记录.md")
    print("docx:", docx_path, docx_path.stat().st_size, "bytes")
    print("screenshots used:", len(list(SHOTS.glob("*.png"))))
