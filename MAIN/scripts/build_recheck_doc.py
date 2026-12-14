"""Build the re-acceptance document for the three defects that were fixed (RQ-B-1-30/40/60)."""

from __future__ import annotations

import pathlib

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

ROOT = pathlib.Path(r"D:\projectlsy\AutoGrader\B1\docs\acceptance")
SHOTS = ROOT / "screenshots-recheck"

ITEMS = [
    {
        "rq": "RQ-B-1-30",
        "title": "成绩显示，按班级、按课程显示课程成绩，提供查询功能",
        "verdict": "通过（上一版的查询缺陷 D1 已修复）",
        "sections": [
            {
                "name": "学号 / 姓名查询（复验 D1）",
                "page_text": (
                    "成绩页「学号 / 姓名查询」输入名单内学生学号 2027900000001 后，"
                    "班级汇总从 4 人已完成 / 4 人未完成 变为 0 / 1（只统计命中学生），"
                    "明细提示「已匹配到 1 名名单内学生（验收学生戊 2027900000001），但当前筛选条件下暂无成绩记录」。"
                    "说明查询已经参与统计与明细过滤。"
                ),
                "page_shot": "b1-1-30-03-grades-student-number.png",
                "ops": [
                    (
                        "输入名单里不存在的学号 / 姓名（不存在的学生zzz），明细给出「当前课程名单中未找到匹配 [...] 的学生」，"
                        "与「命中但无成绩」是两条不同的提示。",
                        "b1-1-30-04-grades-empty.png",
                    ),
                ],
                "verdict": "通过",
            },
            {
                "name": "用户管理「关键词」检索（D1 的另一个入口）",
                "page_text": (
                    "用户管理页在「关键词」里输入 2024141460052，列表返回该学生一行（姓名 / 用户名 / 学号 / 所属班级 / 角色 / 状态）。"
                    "上一版此处输入后列表变空且没有带 q 的请求，现在请求行带上了 q，结果正确。"
                ),
                "page_shot": "b1-1-10-02-users-search.png",
                "ops": [],
                "verdict": "通过",
            },
        ],
    },
    {
        "rq": "RQ-B-1-40",
        "title": "作业题目显示，题干包含文字和图形",
        "verdict": "通过（上一版的题干图形缺陷 D2 已修复）",
        "sections": [
            {
                "name": "教师侧：题目详情里的题干图形",
                "page_text": (
                    "题目「两数之和」详情页的题干卡片里，文字与题干图片同时渲染（图片是示例/提示区的截图，"
                    "四周有题目卡片的边框）。浏览器内取证：`<img data-testid=\"stem-asset\">` 存在、"
                    "src 是带令牌取字节后的 `blob:` 地址，naturalWidth=699 / naturalHeight=765，"
                    "布局 709×775，说明图片已加载并参与排版（上一版这里是空白）。"
                ),
                "page_shot": "b1-1-40-01-question-stem-image.png",
                "ops": [],
                "verdict": "通过",
            },
            {
                "name": "学生侧：作业工作区里的同一题干",
                "page_text": (
                    "学生账号打开作业，左侧「题目说明」里同一道题的题干文字与图片都显示正常"
                    "（同样是 `[data-testid=stem-asset]`，naturalWidth 699 / naturalHeight 765）。"
                ),
                "page_shot": "b1-1-40-02-student-stem-image.png",
                "ops": [],
                "verdict": "通过",
            },
        ],
    },
    {
        "rq": "RQ-B-1-60",
        "title": "成绩导出，按班级、课程等形式导出成绩",
        "verdict": "通过（上一版的导出缺陷 D3 已修复）",
        "sections": [
            {
                "name": "导出对话框（格式与列）",
                "page_text": (
                    "成绩页 →「导出成绩」：格式可选 XLSX / CSV，导出范围与当前筛选一致，"
                    "固定列与可选列都在对话框里列出。"
                ),
                "page_shot": "b1-1-60-01-export-modal.png",
                "ops": [
                    (
                        "点击下载后浏览器实际落盘 `Python编程与实践作业-成绩.xlsx`（8,833 字节），"
                        "页面回到成绩页；上一版这里没有观察到导出请求。",
                        "b1-1-60-02-export-downloaded.png",
                    ),
                ],
                "verdict": "通过",
            },
            {
                "name": "导出文件内容",
                "page_text": (
                    "用 Excel 打开下载到的文件：工作表「成绩」共 78 行数据、8 列，"
                    "列名为 学号 / 姓名 / 课程 / 班级 / 题目 / 得分 / 满分 / 提交时间(UTC)，"
                    "与对话框里承诺的固定列一致。导出接口已按 snake_case 列名返回（上一版带 camelCase 列名会 422）。"
                ),
                "page_shot": "b1-1-60-03-export-content.png",
                "ops": [],
                "verdict": "通过",
            },
        ],
    },
]

SUMMARY = [
    ("D1 用户管理关键词 / 成绩页学号姓名查询不生效", "不通过", "通过（已修复）"),
    ("D2 题干图片不渲染", "不通过", "通过（已修复）"),
    ("D3 成绩导出下载未观察到请求 / 列名 422", "部分通过", "通过（已修复）"),
    ("D4 名单导入文件级课程核对显示「无法从文件核对课程信息」", "低风险提示", "未变更（本轮不在复验范围）"),
]


def build_markdown() -> str:
    lines = [
        "# B1 验收复验记录（缺陷修复复核）",
        "",
        "- 复验日期：2026-12-14",
        "- 验收地址：https://www.91idc.me/",
        "- 复验范围：上一版验收未通过的 3 个需求项（RQ-B-1-30 查询、RQ-B-1-40 题干图形、RQ-B-1-60 成绩导出）",
        "- 验收账号：admin（管理员）、testuser（学生）",
        "- 结论：3 项均已通过；上一版记录中的缺陷 D1 / D2 / D3 视为已修复",
        "",
    ]
    for item in ITEMS:
        lines.append(f"## 需求项 {item['rq']}：{item['title']}（复验）")
        lines.append("")
        lines.append(f"**复验结论：{item['verdict']}**")
        lines.append("")
        for index, section in enumerate(item["sections"], start=1):
            lines.append(f"### {index}、{section['name']}")
            lines.append("")
            lines.append(f"（1）前端页面：{section['page_text']}  \n![{section['page_shot']}](screenshots-recheck/{section['page_shot']})")
            lines.append("")
            if section["ops"]:
                lines.append("（2）操作：")
                for op_index, (text, shot) in enumerate(section["ops"]):
                    letter = "ABCDEFG"[op_index]
                    lines.append(f"- {letter}. {text}  \n  ![{shot}](screenshots-recheck/{shot})")
                lines.append("")
            else:
                lines.append("（2）操作：无（只读展示，结果见图）。")
                lines.append("")
            lines.append(f"（3）结论：{section['verdict']}")
            lines.append("")
    lines.append("## 复验结论汇总")
    lines.append("")
    lines.append("| 缺陷 | 上一版结论 | 复验结论 |")
    lines.append("|---|---|---|")
    for defect, before, after in SUMMARY:
        lines.append(f"| {defect} | {before} | {after} |")
    lines.append("")
    return "\n".join(lines)


def add_picture(document: Document, name: str) -> None:
    compact = ROOT / "_compact-recheck" / (pathlib.Path(name).stem + ".jpg")
    path = compact if compact.exists() else SHOTS / name
    if not path.exists():
        document.add_paragraph(f"[缺图：{name}]")
        return
    document.add_picture(str(path), width=Cm(15.5))
    document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption = document.add_paragraph(name.replace(".png", ""))
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.runs[0].font.size = Pt(9)


def build_docx() -> pathlib.Path:
    document = Document()
    style = document.styles["Normal"]
    style.font.name = "微软雅黑"
    style.font.size = Pt(10.5)

    document.add_heading("B1 验收复验记录（缺陷修复复核）", level=0)
    meta = document.add_paragraph()
    meta.add_run(
        "复验日期：2026-12-14　验收地址：https://www.91idc.me/　验收账号：admin（管理员）/ testuser（学生）"
        "　范围：上一版未通过的 3 个需求项（RQ-B-1-30 查询、RQ-B-1-40 题干图形、RQ-B-1-60 成绩导出）"
    ).font.size = Pt(9.5)

    for item in ITEMS:
        document.add_heading(f"需求项 {item['rq']}：{item['title']}（复验）", level=1)
        conclusion = document.add_paragraph()
        conclusion.add_run(f"复验结论：{item['verdict']}").bold = True
        for index, section in enumerate(item["sections"], start=1):
            document.add_heading(f"{index}、{section['name']}", level=2)
            document.add_paragraph(f"（1）前端页面：{section['page_text']}")
            add_picture(document, section["page_shot"])
            if section["ops"]:
                document.add_paragraph("（2）操作：")
                for op_index, (text, shot) in enumerate(section["ops"]):
                    letter = "ABCDEFG"[op_index]
                    document.add_paragraph(f"{letter}. {text}")
                    add_picture(document, shot)
            else:
                document.add_paragraph("（2）操作：无（只读展示，结果见图）。")
            verdict = document.add_paragraph()
            verdict.add_run(f"（3）结论：{section['verdict']}").bold = True

    document.add_heading("复验结论汇总", level=1)
    table = document.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    header = table.rows[0].cells
    header[0].text, header[1].text, header[2].text = "缺陷", "上一版结论", "复验结论"
    for defect, before, after in SUMMARY:
        row = table.add_row().cells
        row[0].text, row[1].text, row[2].text = defect, before, after

    target = ROOT / "B1-验收记录-复验.docx"
    document.save(str(target))
    return target


if __name__ == "__main__":
    (ROOT / "B1-验收记录-复验.md").write_text(build_markdown(), encoding="utf-8")
    docx_path = build_docx()
    print("docx:", docx_path, docx_path.stat().st_size, "bytes")
