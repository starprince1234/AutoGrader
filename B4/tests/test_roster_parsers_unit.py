"""Pure unit tests for B4 roster parsing, header location, course verification, and PII."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from pypdf import PdfWriter

from autograder_b4.registration import AllowlistError, class_name_of, parse_allowlist_file
from autograder_b4.roster.mapping import propose_mapping
from autograder_b4.roster.parsers import (
    MAX_PDF_PAGES,
    MEDIA_TYPE_CSV,
    MEDIA_TYPE_PDF,
    MEDIA_TYPE_XLS,
    MEDIA_TYPE_XLSX,
    UnsupportedDocument,
    _extract_document_metadata,
    _parse_pdf_card_grid_lines,
    _parse_pdf_lines,
    detect_media_type,
    parse_roster,
)
from autograder_b4.roster.pdf_ocr import (
    OcrBox,
    reconstruct_card_grid,
    reconstruct_tabular_lines,
)
from autograder_b4.roster.table import MAX_COLUMNS, MAX_ROWS, RosterParseError
from autograder_b4.roster.validation import (
    NUMERIC_STUDENT_NUMBER_WARNING,
    VERIFICATION_MATCHED,
    VERIFICATION_MISMATCHED,
    VERIFICATION_UNAVAILABLE,
    collect_mapping_warnings,
    validate_rows,
    verify_course_metadata,
)
from tests.documents import multi_page_pdf_bytes, simple_pdf_bytes, xlsx_bytes

FIXTURE_XLS = Path(__file__).parent / "fixtures" / "synthetic_course_roster.xls"

SYNTHETIC_PREAMBLE = [
    ["2026-2027学年秋选课学生名单"],
    [""],
    ["课程信息\uff1a软件工程测试\uff08双语\uff09(304064030-04)"],
    ["上课时间\uff1a周二 1-2节"],
    ["上课地点\uff1a测试楼101    任课教师\uff1a测试教师"],
    [""],
]
SYNTHETIC_HEADER = [
    "序号",
    "学号",
    "姓名",
    "性别",
    "院系",
    "专业",
    "班级",
    "QQ号",
    "Email",
    "手机号",
    "修读方式",
    "课程属性",
    "备注",
    "",
]
SYNTHETIC_DATA_ROWS = [
    [
        1, "20260001", "测试甲", "男", "计算机学院", "软件工程", "软工2601",
        "100001", "jia@example.edu", "13800000001", "正常", "必修", "", "",
    ],
    [
        2, "20260002", "测试乙", "女", "计算机学院", "软件工程", "软工2601",
        "", "yi@example.edu", "13800000002", "正常", "必修", "", "",
    ],
    [
        3, "00260003", "测试丙", "男", "计算机学院", "软件工程", "软工2602",
        "", "", "", "重修", "选修", "旁听", "",
    ],
]


def _csv_bytes_from_rows(rows: list[list[object]]) -> bytes:
    lines = [",".join("" if cell is None else str(cell) for cell in row) for row in rows]
    return "\n".join(lines).encode("utf-8")


def test_four_formats_produce_equivalent_students_and_metadata():
    xls_content = FIXTURE_XLS.read_bytes()
    combined = [*SYNTHETIC_PREAMBLE, SYNTHETIC_HEADER, *SYNTHETIC_DATA_ROWS]
    xlsx_content = xlsx_bytes(combined)
    csv_content = _csv_bytes_from_rows(combined)
    pdf_content = simple_pdf_bytes(
        [
            "2026-2027 Fall Roster",
            " ",
            "Course: Software Engineering (304064030-04)",
            "Time: Tue 1-2",
            "Room: 101    Teacher: Tester",
            " ",
            "No  student_number  display_name  gender  phone",
            "1  20260001  Alice  F  13800000001",
            "2  20260002  Bob  M  13800000002",
            "3  00260003  Carol  F  13800000003",
        ]
    )

    zh_students = [("20260001", "测试甲"), ("20260002", "测试乙"), ("00260003", "测试丙")]
    en_students = [("20260001", "Alice"), ("20260002", "Bob"), ("00260003", "Carol")]
    for filename, content, expected_media, expected_students in (
        ("roster.xls", xls_content, MEDIA_TYPE_XLS, zh_students),
        ("roster.xlsx", xlsx_content, MEDIA_TYPE_XLSX, zh_students),
        ("roster.csv", csv_content, MEDIA_TYPE_CSV, zh_students),
        ("roster.pdf", pdf_content, MEDIA_TYPE_PDF, en_students),
    ):
        media_type = detect_media_type(filename, content)
        assert media_type == expected_media
        table = parse_roster(content, media_type)
        assert table.header_row_number == 7
        proposal = propose_mapping(table)
        assert proposal.is_complete, proposal.detail
        validated = validate_rows(
            table, proposal.mapping, course_code="304064030", section_code="04"
        )
        assert [
            (item.values["student_number"], item.values["display_name"])
            for item in validated
            if item.accepted
        ] == expected_students
        # Minimal PII: validated row values contain ONLY student_number and display_name.
        for item in validated:
            assert set(item.values.keys()) == {"student_number", "display_name"}
            serialized = repr(item.values)
            for forbidden in ("13800000001", "jia@example.edu", "100001", "计算机学院", "旁听"):
                assert forbidden not in serialized


def test_course_metadata_verification_matched_mismatched_and_unavailable():
    xls_content = FIXTURE_XLS.read_bytes()
    table = parse_roster(xls_content, MEDIA_TYPE_XLS)
    assert table.metadata is not None
    assert table.metadata.course_code == "304064030"
    assert table.metadata.section_code == "04"
    assert table.metadata.course_name == "软件工程测试\uff08双语\uff09"
    assert table.metadata.instructor == "测试教师"

    # Normalized match: "04" == "4"
    matched = verify_course_metadata(table.metadata, course_code="304064030", section_code="4")
    assert matched.status == VERIFICATION_MATCHED

    # Mismatch blocks confirmation
    mismatched = verify_course_metadata(table.metadata, course_code="304064030", section_code="03")
    assert mismatched.status == VERIFICATION_MISMATCHED
    assert "304064030" in mismatched.message and "04" in mismatched.message

    # Unavailable does not block
    unavailable = verify_course_metadata(None, course_code="304064030", section_code="04")
    assert unavailable.status == VERIFICATION_UNAVAILABLE


def test_numeric_student_number_normalization_and_non_integer_rejection():
    # Fixture .xls row 8 has numeric float 20260001.0
    xls_table = parse_roster(FIXTURE_XLS.read_bytes(), MEDIA_TYPE_XLS)
    xls_proposal = propose_mapping(xls_table)
    warnings = collect_mapping_warnings(xls_table, xls_proposal.mapping)
    assert warnings == (NUMERIC_STUDENT_NUMBER_WARNING,)

    # XLSX with non-integer numeric student number -> row rejected
    xlsx_content = xlsx_bytes(
        [[20260001.5, "测试小数"], [20260002.0, "测试整数"]],
        header=["学号", "姓名"],
    )
    xlsx_table = parse_roster(xlsx_content, MEDIA_TYPE_XLSX)
    xlsx_proposal = propose_mapping(xlsx_table)
    validated = validate_rows(
        xlsx_table, xlsx_proposal.mapping, course_code="CS101", section_code="01"
    )
    assert not validated[0].accepted
    assert "non-integer" in (validated[0].reason or "")
    assert validated[1].accepted
    assert validated[1].values["student_number"] == "20260002"
    assert collect_mapping_warnings(xlsx_table, xlsx_proposal.mapping) == (
        NUMERIC_STUDENT_NUMBER_WARNING,
    )


def test_header_not_found_falls_back_to_mapping_required():
    csv_content = _csv_bytes_from_rows([["col_a", "col_b"], ["20260001", "Alice"]])
    table = parse_roster(csv_content, MEDIA_TYPE_CSV)
    proposal = propose_mapping(table)
    assert not proposal.is_complete
    assert "student_number" in proposal.missing_fields
    assert "display_name" in proposal.missing_fields


def test_duplicate_student_number_and_missing_fields_are_rejected():
    csv_content = _csv_bytes_from_rows(
        [
            ["学号", "姓名"],
            ["20260001", "张三"],
            ["20260001", "张三重复"],
            ["", "无学号"],
            ["20260002", ""],
        ]
    )
    table = parse_roster(csv_content, MEDIA_TYPE_CSV)
    proposal = propose_mapping(table)
    validated = validate_rows(table, proposal.mapping, course_code="CS101", section_code="01")
    assert validated[0].accepted
    assert not validated[1].accepted and "duplicate" in (validated[1].reason or "")
    assert not validated[2].accepted and "missing student number" in (validated[2].reason or "")
    assert not validated[3].accepted and "missing display name" in (validated[3].reason or "")


def test_spoofed_extensions_are_rejected():
    xls_bytes = FIXTURE_XLS.read_bytes()
    xlsx_data = xlsx_bytes([["20260001", "Alice"]], header=["学号", "姓名"])
    pdf_data = simple_pdf_bytes(["student_number  display_name", "20260001  Alice"])

    with pytest.raises(UnsupportedDocument):
        detect_media_type("fake.xlsx", xls_bytes)
    with pytest.raises(UnsupportedDocument):
        detect_media_type("fake.xls", xlsx_data)
    with pytest.raises(UnsupportedDocument):
        detect_media_type("fake.csv", pdf_data)
    with pytest.raises(UnsupportedDocument):
        detect_media_type("fake.pdf", b"plain text not pdf")


def test_bounds_and_pdf_security_rejections():
    # Too many columns
    wide_csv = (",".join(f"c{i}" for i in range(MAX_COLUMNS + 1)) + "\n").encode("utf-8")
    with pytest.raises(RosterParseError, match="columns"):
        parse_roster(wide_csv, MEDIA_TYPE_CSV)

    # Too many rows
    many_rows = ["学号,姓名"] + [f"2026{i:04d},Student{i}" for i in range(MAX_ROWS + 1)]
    with pytest.raises(RosterParseError, match="rows"):
        parse_roster("\n".join(many_rows).encode("utf-8"), MEDIA_TYPE_CSV)

    # Zip bomb XLSX
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("huge.xml", b"0" * (65 * 1024 * 1024))
    with pytest.raises(RosterParseError, match="limit"):
        parse_roster(buf.getvalue(), MEDIA_TYPE_XLSX)

    # Encrypted PDF
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("secret")
    enc_buf = io.BytesIO()
    writer.write(enc_buf)
    with pytest.raises(RosterParseError, match="encrypted"):
        parse_roster(enc_buf.getvalue(), MEDIA_TYPE_PDF)

    # Blank / scanned PDF (no extractable text)
    blank_writer = PdfWriter()
    blank_writer.add_blank_page(width=200, height=200)
    blank_buf = io.BytesIO()
    blank_writer.write(blank_buf)
    with pytest.raises(RosterParseError, match=r"scanned|no extractable text"):
        parse_roster(blank_buf.getvalue(), MEDIA_TYPE_PDF)

    # Too many PDF pages
    page_writer = PdfWriter()
    for _ in range(MAX_PDF_PAGES + 1):
        page_writer.add_blank_page(width=200, height=200)
    page_buf = io.BytesIO()
    page_writer.write(page_buf)
    with pytest.raises(RosterParseError, match="pages"):
        parse_roster(page_buf.getvalue(), MEDIA_TYPE_PDF)


def test_multipage_pdf_skips_footers_and_repeated_headers():
    pdf = multi_page_pdf_bytes(
        [
            [
                "student_number  display_name  remarks",
                "2024141460192  Alice  normal",
                "2024141460193  Bob  normal",
                "Page 1 of 2",
            ],
            [
                "student_number  display_name  remarks",
                "2024141460194 Carol normal",
                "Page 2 of 2",
            ],
        ]
    )
    table = parse_roster(pdf, MEDIA_TYPE_PDF)
    assert [(r.cells["student_number"], r.cells["display_name"]) for r in table.rows] == [
        ("2024141460192", "Alice"),
        ("2024141460193", "Bob"),
        ("2024141460194", "Carol"),
    ]


def test_multipage_chinese_pdf_layout_and_trailing_fragments(monkeypatch):
    pages_text = [
        "\n".join(
            [
                "2026-2027学年秋选课学生名单",
                "课程信息\uff1a现代软件工程\uff08双语\uff09(304064030-04)",
                "上课地点\uff1a望江基教楼A座A406    任课教师\uff1a杨凯",
                "序号 学号 姓名 性别 备注",
                "1  2023141460730  毛文  女  正常",
                "2  2024141411189  周刚妍  女  正常",
                "2023级人工智能2班",
                "QQ号",
                "第 1 页 / 共 2 页",
            ]
        ),
        "\n".join(
            [
                "序号 学号 姓名 性别 备注",
                "3 2025141437849 卢春俊 男 正常",
                "课程信息\uff1a现代软件工程\uff08双语\uff09(304064030-04)",
                "第 2 页 / 共 2 页",
            ]
        ),
    ]

    class _FakePage:
        def __init__(self, text: str) -> None:
            self._text = text

        def __contains__(self, key: object) -> bool:
            return key == "/Contents"

        def extract_text(self, extraction_mode: str | None = None) -> str:
            return self._text

    class _FakeReader:
        def __init__(self) -> None:
            self.is_encrypted = False
            self.pages = [_FakePage(text) for text in pages_text]

    monkeypatch.setattr("autograder_b4.roster.parsers.PdfReader", lambda _bio: _FakeReader())

    table = parse_roster(b"%PDF-1.4\n", MEDIA_TYPE_PDF)
    assert table.metadata is not None
    assert table.metadata.course_code == "304064030"
    assert table.metadata.section_code == "04"
    assert table.metadata.semester == "2026-2027学年秋"
    assert table.metadata.instructor == "杨凯"
    assert [(r.cells["学号"], r.cells["姓名"]) for r in table.rows] == [
        ("2023141460730", "毛文"),
        ("2024141411189", "周刚妍"),
        ("2025141437849", "卢春俊"),
    ]

    rows = parse_allowlist_file(filename="软工04班.pdf", content=b"%PDF-1.4\n")
    assert [(r.student_number, r.display_name) for r in rows] == [
        ("2023141460730", "毛文"),
        ("2024141411189", "周刚妍"),
        ("2025141437849", "卢春俊"),
    ]


def test_pdf_urp_card_grid_text_layer_pairs_cards_across_pages(monkeypatch):
    pages_text = [
        "\n".join(
            [
                "12/16/26, 6:03 PM     URP综合教务系统-选课学\u2f63名单",
                "选课学\u2f63名单",
                "课程\uff1a   现代软件\u2f2f程\uff08双语\uff09\uff08304064030_04\uff09"
                "     上课教师\uff1a    测试教师",
                "\u2fa6小明       \u2ee2小红",
                "2026000000001   2026000000002",
                "zhjwjs.scu.edu.cn/index    1/2",
            ]
        ),
        "\n".join(
            [
                "12/16/26, 6:03 PM     URP综合教务系统-选课学\u2f63名单",
                "\u2ee9小刚",
                "2026000000003",
                "zhjwjs.scu.edu.cn/index    2/2",
            ]
        ),
    ]

    class _FakePage:
        def __init__(self, text: str) -> None:
            self._text = text

        def __contains__(self, key: object) -> bool:
            return key == "/Contents"

        def extract_text(self, extraction_mode: str | None = None) -> str:
            return self._text

    class _FakeReader:
        def __init__(self) -> None:
            self.is_encrypted = False
            self.pages = [_FakePage(text) for text in pages_text]

    monkeypatch.setattr("autograder_b4.roster.parsers.PdfReader", lambda _bio: _FakeReader())

    table = parse_roster(b"%PDF-1.4\n", MEDIA_TYPE_PDF)
    assert table.columns == ("学号", "姓名")
    assert table.header_row_number is None
    assert table.metadata is not None
    assert table.metadata.course_code == "304064030"
    assert table.metadata.section_code == "04"
    assert table.metadata.instructor == "测试教师"
    assert [(r.cells["姓名"], r.cells["学号"]) for r in table.rows] == [
        ("金小明", "2026000000001"),
        ("马小红", "2026000000002"),
        ("黄小刚", "2026000000003"),
    ]

    proposal = propose_mapping(table)
    assert proposal.is_complete
    assert proposal.mapping == {"student_number": "学号", "display_name": "姓名"}
    validated = validate_rows(
        table, proposal.mapping, course_code="304064030", section_code="04"
    )
    assert all(item.accepted for item in validated)
    assert "card-grid" in table.notes[0]


def test_pdf_card_grid_rule_defers_to_a_real_table_header():
    lines = [
        "2026-2027学年秋选课学生名单",
        "序号 学号 姓名",
        "1 2026000000001 张三",
    ]
    assert _parse_pdf_card_grid_lines(lines) is None


def test_pdf_urp_five_column_card_grid_and_long_dotted_name(monkeypatch):
    pages_text = [
        "\n".join(
            [
                "12/29/26, 4:00 PM     URP综合教务系统-选课学生名单",
                "选课学生名单",
                "课程\uff1a现代软件工程\uff08双语\uff09\uff08304064030_04\uff09"
                "     上课教师\uff1a测试教师",
                "测试甲    测试乙    测试丙    测试丁    阿不都热依木·买买提明",
                "2026000000001  2026000000002  2026000000003  2026000000004  2026000000005",
                "zhjwjs.scu.edu.cn/index    1/2",
            ]
        ),
        "\n".join(
            [
                "12/29/26, 4:00 PM     URP综合教务系统-选课学生名单",
                "测试己    测试庚",
                "2026000000006  2026000000007",
                "zhjwjs.scu.edu.cn/index    2/2",
            ]
        ),
    ]

    class _FakePage:
        def __init__(self, text: str) -> None:
            self._text = text

        def __contains__(self, key: object) -> bool:
            return key == "/Contents"

        def extract_text(self, extraction_mode: str | None = None) -> str:
            return self._text

    class _FakeReader:
        def __init__(self) -> None:
            self.is_encrypted = False
            self.pages = [_FakePage(text) for text in pages_text]

    monkeypatch.setattr("autograder_b4.roster.parsers.PdfReader", lambda _bio: _FakeReader())

    table = parse_roster(b"%PDF-1.4\n", MEDIA_TYPE_PDF)
    assert table.columns == ("学号", "姓名")
    assert table.metadata is not None
    assert table.metadata.course_code == "304064030"
    assert table.metadata.section_code == "04"
    assert table.metadata.instructor == "测试教师"
    verification = verify_course_metadata(
        table.metadata, course_code="304064030", section_code="04"
    )
    assert verification.status == VERIFICATION_MATCHED
    assert [(r.cells["姓名"], r.cells["学号"]) for r in table.rows] == [
        ("测试甲", "2026000000001"),
        ("测试乙", "2026000000002"),
        ("测试丙", "2026000000003"),
        ("测试丁", "2026000000004"),
        ("阿不都热依木·买买提明", "2026000000005"),
        ("测试己", "2026000000006"),
        ("测试庚", "2026000000007"),
    ]
    proposal = propose_mapping(table)
    assert proposal.is_complete
    validated = validate_rows(
        table, proposal.mapping, course_code="304064030", section_code="04"
    )
    assert all(item.accepted for item in validated)


def test_parse_allowlist_file_formats_and_class_name():
    assert class_name_of("软工01班.csv") == "软工01班"
    assert class_name_of("软工01班.XLSX") == "软工01班"
    assert class_name_of("courseStudentList.xls") == "courseStudentList"
    assert class_name_of("folder\\软工04班.PDF") == "软工04班"

    csv_bytes = (
        "2026-2027选课名单\n序号,学号(13位),姓名\n1,2024141460192,黄俊杰\n"
    ).encode("gb18030")
    csv_rows = parse_allowlist_file(filename="a.csv", content=csv_bytes)
    assert [(r.student_number, r.display_name) for r in csv_rows] == [
        ("2024141460192", "黄俊杰")
    ]

    xlsx = xlsx_bytes(
        [["学号(13位)", "姓名"], ["2024141460192", "黄俊杰"], [2024141460472, "付明煜"]]
    )
    xlsx_rows = parse_allowlist_file(filename="a.xlsx", content=xlsx)
    assert [(r.student_number, r.display_name) for r in xlsx_rows] == [
        ("2024141460192", "黄俊杰"),
        ("2024141460472", "付明煜"),
    ]

    # Spoofed extension is rejected cleanly
    with pytest.raises(AllowlistError, match="CSV、XLSX、XLS、PDF"):
        parse_allowlist_file(filename="名单.xlsx", content=FIXTURE_XLS.read_bytes())

    # Real BIFF XLS is parsed cleanly (and rejects non-13-digit student numbers cleanly)
    with pytest.raises(AllowlistError, match="13 位数字"):
        parse_allowlist_file(filename="synthetic.xls", content=FIXTURE_XLS.read_bytes())


def test_extract_metadata_supports_urp_course_and_underscore():
    meta = _extract_document_metadata(
        [["课程\uff1a现代软件工程 (双语) (304064030_04)  上课教师\uff1a杨凯"]]
    )
    assert meta is not None
    assert meta.course_name == "现代软件工程 (双语)"
    assert meta.course_code == "304064030"
    assert meta.section_code == "04"
    assert meta.instructor == "杨凯"


def _box(page: int, x0: float, y0: float, w: float, h: float, text: str) -> OcrBox:
    return OcrBox(
        page=page,
        x0=x0,
        y0=y0,
        x1=x0 + w,
        y1=y0 + h,
        cx=x0 + w / 2.0,
        cy=y0 + h / 2.0,
        width=w,
        height=h,
        text=text,
    )


def test_ocr_card_grid_ignores_photo_stamps_and_orders_cards():
    boxes = [
        _box(1, 100, 120, 320, 24, "课程\uff1a现代软件工程 (双语) (304064030_04)"),
        _box(1, 600, 120, 160, 24, "上课教师\uff1a杨凯"),
        # Portrait watermark stamped ABOVE student 1's name must NOT be paired.
        _box(1, 110, 280, 110, 18, "23512107160854"),
        _box(1, 120, 320, 80, 24, "王远贵"),
        _box(1, 100, 360, 130, 20, "2023141460359"),
        _box(1, 320, 320, 80, 24, "金智超"),
        _box(1, 300, 360, 130, 20, "2024141460017"),
        _box(2, 120, 180, 80, 24, "吉国荣"),
        _box(2, 100, 220, 130, 20, "2024141460564"),
    ]
    table = reconstruct_card_grid(boxes, extract_metadata=_extract_document_metadata)
    assert table is not None
    assert table.metadata is not None
    assert table.metadata.course_code == "304064030"
    assert table.metadata.section_code == "04"
    assert table.metadata.instructor == "杨凯"
    assert [(r.cells["姓名"], r.cells["学号"]) for r in table.rows] == [
        ("王远贵", "2023141460359"),
        ("金智超", "2024141460017"),
        ("吉国荣", "2024141460564"),
    ]


def test_ocr_tabular_reconstruction_parses_headers_and_rows():
    boxes = [
        _box(1, 60, 40, 240, 20, "课程信息\uff1aPython(08-1)"),
        _box(1, 60, 90, 50, 20, "序号"),
        _box(1, 160, 90, 60, 20, "学号"),
        _box(1, 280, 90, 60, 20, "姓名"),
        _box(1, 60, 130, 30, 20, "1"),
        _box(1, 150, 130, 110, 20, "2024141460192"),
        _box(1, 280, 130, 60, 20, "黄俊杰"),
    ]
    lines = reconstruct_tabular_lines(boxes)
    table = _parse_pdf_lines(lines)
    assert table.metadata is not None
    assert table.metadata.course_code == "08"
    assert [(r.cells["学号"], r.cells["姓名"]) for r in table.rows] == [
        ("2024141460192", "黄俊杰")
    ]


def test_collect_mapping_warnings_flags_mixed_clipped_student_numbers():
    clipped_csv = (
        "学号,姓名\n2024141460192,黄俊杰\n20241414600,于天名\n20241414604,郭三媛\n"
    ).encode()
    clipped_table = parse_roster(clipped_csv, MEDIA_TYPE_CSV)
    clipped_map = propose_mapping(clipped_table).mapping
    warnings = collect_mapping_warnings(clipped_table, clipped_map)
    assert any("不足 13 位" in w for w in warnings)

    uniform_short_csv = "学号,姓名\n20260001,Alice\n20260002,Bob\n".encode()
    uniform_table = parse_roster(uniform_short_csv, MEDIA_TYPE_CSV)
    uniform_map = propose_mapping(uniform_table).mapping
    assert collect_mapping_warnings(uniform_table, uniform_map) == ()
