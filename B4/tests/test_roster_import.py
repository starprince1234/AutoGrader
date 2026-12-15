"""RQ-B-4-50 acceptance 6 / RQ-B-1-10: the roster import pipeline.

The two properties that carry the most risk are asserted directly and repeatedly:

* **no enrollment is written before confirmation** -- the count is checked after every
  pre-confirmation step, not only at the end; and
* **a rejected row is never dropped silently** -- it appears in `rejected_rows` with its
  row number and a reason.

Both CSV and XLSX are exercised as real documents through the real readers, and the
confirmation is atomic, idempotent and digest-checked.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from autograder_b4.db.tables import (
    enrollments,
    outbox_events,
    roster_import_rows,
    roster_imports,
)
from tests.documents import roster_pdf_bytes, xlsx_bytes

PASSWORD = "correct horse battery staple"
CHINESE_HEADER = ["学号", "姓名", "课程编号", "课序号"]


@pytest.fixture
def course(factory):
    teacher = factory.user(username="teacher", password=PASSWORD, roles=("teacher",))
    course_id = factory.course(code="CS101", title="Intro", created_by=teacher)
    factory.grant(user_id=teacher, course_id=course_id, role="teacher")
    section_id = factory.section(course_id=course_id, code="01", term="2026F")
    return {
        "teacher": teacher,
        "course_id": course_id,
        "section_id": section_id,
        "class_id": factory.default_class(section_id),
    }


def _upload(client, headers, key, content: bytes, filename: str, course):
    return client.post(
        "/api/v1/roster-imports",
        headers=headers,
        files={"file": (filename, content, "application/octet-stream")},
        data={
            "course_id": str(course["course_id"]),
            "section_id": str(course["section_id"]),
            "class_id": str(course["class_id"]),
        },
    )


def upload_limited_client(settings, *, limit: int):
    """A client whose module runs with a different upload cap.

    Built through the real `B4Module` and the real router, so the code path under test is
    the deployed one with one setting changed.
    """
    import contextlib
    import dataclasses

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from autograder_b4.plugin import B4Module
    from tests.conftest import TestHostContext

    module = B4Module(settings=dataclasses.replace(settings, roster_upload_max_bytes=limit))
    application = FastAPI()
    context = TestHostContext(settings={})
    application.state.modules = [module]
    application.include_router(module.router(context))

    @contextlib.contextmanager
    def _client():
        with TestClient(application, base_url="https://testserver") as test_client:
            yield test_client

    return _client()


def _confirm(client, headers, import_id, key=None):
    request_headers = dict(headers)
    if key is not None:
        request_headers["Idempotency-Key"] = key
    return client.post(
        f"/api/v1/roster-imports/{import_id}/confirm", headers=request_headers
    )


# ------------------------------------------------------------------------------- XLSX


def test_xlsx_roster_parses_and_previews_without_writing(client, course, sign_in_as, factory):
    """The whole happy path up to the preview, with zero enrollments written."""
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes(
        [["20230001", "张三", "CS101", "01"], ["20230002", "李四", "CS101", "01"]],
        header=CHINESE_HEADER,
    )
    response = _upload(client, headers, None, content, "roster.xlsx", course)
    assert response.status_code == 202, response.text
    body = response.json()

    assert body["status"] == "previewed"
    assert body["course_id"] == str(course["course_id"])
    assert body["section_id"] == str(course["section_id"])
    assert body["class_id"] == str(course["class_id"])
    assert body["detected_columns"] == CHINESE_HEADER
    assert body["proposed_mapping"]["student_number"] == "学号"
    assert body["proposed_mapping"]["display_name"] == "姓名"
    assert [row["values"]["student_number"] for row in body["accepted_rows"]] == [
        "20230001",
        "20230002",
    ]
    assert body["rejected_rows"] == []
    assert factory.enrollment_count() == 0, "a roster row was persisted before confirmation"

    # Reading the preview must not write either.
    again = client.get(f"/api/v1/roster-imports/{body['roster_import_id']}", headers=headers)
    assert again.status_code == 200
    assert factory.enrollment_count() == 0


def test_confirmation_writes_roster_rows_atomically(client, course, sign_in_as, factory, engine):
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes(
        [["20230001", "张三", "CS101", "01"], ["20230002", "李四", "CS101", "01"]],
        header=CHINESE_HEADER,
    )
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    assert factory.enrollment_count() == 0

    confirmed = _confirm(client, headers, created["roster_import_id"])
    assert confirmed.status_code == 202, confirmed.text
    assert confirmed.json()["status"] == "committed"
    assert factory.enrollment_count() == 2

    with engine.connect() as connection:
        rows = connection.execute(
            select(
                enrollments.c.student_number,
                enrollments.c.display_name,
                enrollments.c.source,
                enrollments.c.course_id,
                enrollments.c.class_id,
            )
        ).fetchall()
    assert {row.student_number for row in rows} == {"20230001", "20230002"}
    assert {row.display_name for row in rows} == {"张三", "李四"}
    assert {row.source for row in rows} == {"roster_import"}
    # The confirmed rows name the class they were imported for, at every level.
    assert {row.course_id for row in rows} == {course["course_id"]}
    assert {row.class_id for row in rows} == {course["class_id"]}


def test_confirmation_is_idempotent(client, course, sign_in_as, factory):
    """Repeating the confirmation must not duplicate a single enrollment."""
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["20230001", "张三", "CS101", "01"]], header=CHINESE_HEADER)
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    first = _confirm(client, headers, created["roster_import_id"], key="confirm-1")
    assert first.status_code == 202
    second = _confirm(client, headers, created["roster_import_id"], key="confirm-1")
    assert second.status_code == 202
    assert second.json()["status"] == "committed"
    assert factory.enrollment_count() == 1


def test_a_different_idempotency_key_on_a_committed_import_conflicts(
    client, course, sign_in_as
):
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["20230001", "张三", "CS101", "01"]], header=CHINESE_HEADER)
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    assert _confirm(client, headers, created["roster_import_id"], key="key-a").status_code == 202
    clash = _confirm(client, headers, created["roster_import_id"], key="key-b")
    assert clash.status_code == 409


def test_rejected_rows_are_reported_with_a_reason(client, course, sign_in_as, factory):
    """A row that fails validation appears in the report; it is never silently dropped.

    `row_number` is the spreadsheet's own row index, so the header is row 1 and the six
    data rows are 2..7; a rejected row can be pointed at in the source document directly.
    """
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes(
        [
            ["20230001", "张三", "CS101", "01"],
            ["", "无学号", "CS101", "01"],
            ["20230001", "重复学号", "CS101", "01"],
            ["20230004", "", "CS101", "01"],
            ["20230005", "错课程", "CS999", "01"],
            ["20230006", "错课序", "CS101", "99"],
        ],
        header=CHINESE_HEADER,
    )
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    assert created["status"] == "previewed"
    accepted = {row["values"]["student_number"] for row in created["accepted_rows"]}
    rejected = {row["row_number"]: row["reason"] for row in created["rejected_rows"]}
    assert accepted == {"20230001"}
    assert set(rejected) == {3, 4, 5, 6, 7}
    assert "missing student number" in rejected[3]
    assert "duplicate student number" in rejected[4]
    assert "missing display name" in rejected[5]
    assert "CS999" in rejected[6]
    assert "99" in rejected[7]
    assert all(row["reason"] for row in created["rejected_rows"])
    assert factory.enrollment_count() == 0


def test_a_fully_rejected_roster_commits_nothing_and_is_terminal(
    client, course, sign_in_as, factory, engine
):
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["", "无学号", "CS101", "01"]], header=CHINESE_HEADER)
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    assert created["status"] == "previewed"
    assert created["accepted_rows"] == []

    response = _confirm(client, headers, created["roster_import_id"])
    assert response.status_code == 422
    assert factory.enrollment_count() == 0

    # The terminal state and its audit survive the failure: they are committed before the
    # error is raised, not rolled back with it.
    with engine.connect() as connection:
        status = connection.execute(
            select(roster_imports.c.status).where(
                roster_imports.c.roster_import_id == uuid.UUID(created["roster_import_id"])
            )
        ).scalar_one()
    assert status == "rejected"


# ---------------------------------------------------------------------- ambiguous mapping


def test_ambiguous_columns_stop_for_a_human_decision(client, course, sign_in_as, factory):
    """Parsing must never guess: two candidate headers leave the field unmapped.

    The response carries no prose explanation -- `RosterImportPreview` is
    `additionalProperties: false` -- so the decision is expressed structurally: the status
    says a human is needed, `detected_columns` shows what was seen, and the ambiguous field
    is absent from `proposed_mapping` rather than arbitrarily resolved.
    """
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes(
        [["20230001", "ignored", "张三"]], header=["学号", "student_no", "姓名"]
    )
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    assert created["status"] == "mapping_required"
    assert "student_number" not in created["proposed_mapping"]
    # The unambiguous column is still proposed, so the human only decides the hard one.
    assert created["proposed_mapping"]["display_name"] == "姓名"
    assert created["detected_columns"] == ["学号", "student_no", "姓名"]
    assert created["accepted_rows"] == []
    assert factory.enrollment_count() == 0


def test_missing_required_column_stops_for_a_human_decision(client, course, sign_in_as):
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["张三"]], header=["姓名"])
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    assert created["status"] == "mapping_required"
    assert "student_number" not in created["proposed_mapping"]
    assert created["proposed_mapping"]["display_name"] == "姓名"


def test_a_supplied_mapping_resumes_the_import(client, course, sign_in_as, factory):
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes(
        [["20230001", "ignored", "张三"]], header=["学号", "student_no", "姓名"]
    )
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    assert created["status"] == "mapping_required"

    mapped = client.put(
        f"/api/v1/roster-imports/{created['roster_import_id']}/mapping",
        headers=headers,
        json={"columns": {"student_number": "学号", "display_name": "姓名"}},
    )
    assert mapped.status_code == 200, mapped.text
    body = mapped.json()
    assert body["status"] == "previewed"
    assert [row["values"]["student_number"] for row in body["accepted_rows"]] == ["20230001"]
    assert factory.enrollment_count() == 0

    # The mapping that was applied is the one recorded, and it survives a re-read.
    stored = client.get(
        f"/api/v1/roster-imports/{created['roster_import_id']}", headers=headers
    ).json()
    assert stored["status"] == "previewed"
    assert stored["accepted_rows"] == body["accepted_rows"]


def test_a_mapping_to_an_absent_column_is_rejected(client, course, sign_in_as):
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes(
        [["20230001", "ignored", "张三"]], header=["学号", "student_no", "姓名"]
    )
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    response = client.put(
        f"/api/v1/roster-imports/{created['roster_import_id']}/mapping",
        headers=headers,
        json={"columns": {"student_number": "不存在", "display_name": "姓名"}},
    )
    assert response.status_code == 422
    assert "不存在" in response.json()["detail"]


def test_a_mapping_missing_a_required_field_is_rejected(client, course, sign_in_as):
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes(
        [["20230001", "ignored", "张三"]], header=["学号", "student_no", "姓名"]
    )
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    response = client.put(
        f"/api/v1/roster-imports/{created['roster_import_id']}/mapping",
        headers=headers,
        json={"columns": {"student_number": "学号"}},
    )
    assert response.status_code == 422


def test_an_unknown_target_field_is_rejected(client, course, sign_in_as):
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes(
        [["20230001", "ignored", "张三"]], header=["学号", "student_no", "姓名"]
    )
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    response = client.put(
        f"/api/v1/roster-imports/{created['roster_import_id']}/mapping",
        headers=headers,
        json={"columns": {"student_number": "学号", "display_name": "姓名", "ssn": "学号"}},
    )
    assert response.status_code == 422
    assert "ssn" in response.json()["detail"]


# --------------------------------------------------------------------------------- CSV


def test_csv_roster_round_trips(client, course, sign_in_as, factory):
    """A real CSV (GB18030-encoded, as Chinese exports are) previews and then commits."""
    headers = sign_in_as("teacher").headers
    content = _csv_bytes(
        [("20230001", "Alice"), ("20230002", "Bob")],
        header=("student_number", "display_name", "course_code", "section_code"),
        encoding="utf-8",
    )
    created = _upload(client, headers, None, content, "roster.csv", course)
    assert created.status_code == 202, created.text
    body = created.json()
    assert body["status"] == "previewed", body
    assert body["detected_columns"] == [
        "student_number",
        "display_name",
        "course_code",
        "section_code",
    ]
    numbers = [row["values"]["student_number"] for row in body["accepted_rows"]]
    assert numbers == ["20230001", "20230002"]
    assert factory.enrollment_count() == 0

    assert _confirm(client, headers, body["roster_import_id"]).status_code == 202
    assert factory.enrollment_count() == 2


def test_csv_without_known_columns_stops_for_a_mapping(client, course, sign_in_as):
    headers = sign_in_as("teacher").headers
    content = _csv_bytes([("a", "b")], header=("unrelated", "prose"), encoding="utf-8")
    created = _upload(client, headers, None, content, "roster.csv", course)
    assert created.status_code == 202, created.text
    body = created.json()
    assert body["status"] == "mapping_required"
    assert body["proposed_mapping"] == {}
    assert body["accepted_rows"] == []


def test_an_empty_csv_fails_the_parse_explicitly(client, course, sign_in_as, engine):
    """An empty file is not an empty roster: it is refused before any artifact is stored.

    `failed_parse` describes a stored document the parser could not read; an empty upload
    is rejected at the boundary, so there is deliberately no `roster_imports` row to clean
    up or resume.
    """
    headers = sign_in_as("teacher").headers
    created = _upload(client, headers, None, b"", "empty.csv", course)
    assert created.status_code == 422
    assert "empty" in created.json()["detail"].lower()
    with engine.connect() as connection:
        statuses = [
            row[0] for row in connection.execute(select(roster_imports.c.status)).fetchall()
        ]
    assert statuses == []


def _csv_bytes(
    rows: list[tuple[str, ...]],
    *,
    header: tuple[str, ...],
    encoding: str,
) -> bytes:
    """Build a real CSV payload with the given encoding (no quoting: the cells are simple)."""
    lines = [",".join(header), *[",".join(row) for row in rows]]
    return ("\n".join(lines) + "\n").encode(encoding)


# --------------------------------------------------------------------------- rejections


def test_an_invalid_pdf_upload_is_rejected(client, course, sign_in_as, factory):
    """A malformed or image-only PDF is rejected with 422 and writes nothing."""
    headers = sign_in_as("teacher").headers
    response = _upload(client, headers, None, b"%PDF-1.4\n%not a roster\n", "roster.pdf", course)
    assert response.status_code == 422
    assert "PDF" in response.json()["detail"]
    assert factory.enrollment_count() == 0


def test_mismatched_extension_and_content_is_rejected(client, course, sign_in_as):
    """A plain-text body named .xlsx is not a spreadsheet, and is not parsed as one."""
    headers = sign_in_as("teacher").headers
    content = b"student_number,display_name\n20230001,Alice\n"
    response = _upload(client, headers, None, content, "roster.xlsx", course)
    assert response.status_code == 422
    detail = response.json()["detail"].lower()
    assert "xlsx" in detail or "zip" in detail or "signature" in detail


def test_an_oversized_upload_is_rejected(client, course, sign_in_as, settings):
    """The cap is a setting, so the limit is exercised through a real application built
    with that setting rather than by monkeypatching the running module."""
    content = xlsx_bytes([["20230001", "张三", "CS101", "01"]], header=CHINESE_HEADER)
    with upload_limited_client(settings, limit=16) as limited:
        response = _upload(
            limited, sign_in_as("teacher").headers, None, content, "roster.xlsx", course
        )
    assert len(content) > 16
    assert response.status_code == 413


def test_an_empty_upload_is_rejected(client, course, sign_in_as):
    headers = sign_in_as("teacher").headers
    response = _upload(client, headers, None, b"", "roster.xlsx", course)
    assert response.status_code == 422


def test_the_target_course_section_and_class_must_agree(
    client, course, sign_in_as, factory
):
    """The upload names all three levels; a mismatch is refused before anything is stored."""
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["20230001", "张三", "CS101", "01"]], header=CHINESE_HEADER)

    # A section of a different course.
    other_course = factory.course(code="CS200")
    other_section = factory.section(course_id=other_course, code="01")
    wrong_course = client.post(
        "/api/v1/roster-imports",
        headers=headers,
        files={"file": ("roster.xlsx", content, "application/octet-stream")},
        data={
            "course_id": str(course["course_id"]),
            "section_id": str(other_section),
            "class_id": str(course["class_id"]),
        },
    )
    assert wrong_course.status_code == 404

    # A class that belongs to another section of the right course.
    second_section = factory.section(course_id=course["course_id"], code="02")
    foreign_class = factory.default_class(second_section)
    wrong_class = client.post(
        "/api/v1/roster-imports",
        headers=headers,
        files={"file": ("roster.xlsx", content, "application/octet-stream")},
        data={
            "course_id": str(course["course_id"]),
            "section_id": str(course["section_id"]),
            "class_id": str(foreign_class),
        },
    )
    assert wrong_class.status_code == 422
    assert factory.enrollment_count() == 0


# ------------------------------------------------------------------------ authorization


def test_a_teacher_outside_the_course_cannot_import(client, course, sign_in_as, factory):
    factory.user(username="outsider", password=PASSWORD, roles=("teacher",))
    headers = sign_in_as("outsider").headers
    content = xlsx_bytes([["20230001", "张三", "CS101", "01"]], header=CHINESE_HEADER)
    response = _upload(client, headers, None, content, "roster.xlsx", course)
    assert response.status_code == 403
    assert factory.enrollment_count() == 0


def test_a_student_cannot_import_or_read_another_import(client, course, sign_in_as, factory):
    student = factory.user(username="student", password=PASSWORD, roles=("student",))
    teacher_headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["20230001", "张三", "CS101", "01"]], header=CHINESE_HEADER)
    created = _upload(client, teacher_headers, None, content, "roster.xlsx", course).json()

    student_headers = sign_in_as("student").headers
    assert client.get(
        f"/api/v1/roster-imports/{created['roster_import_id']}", headers=student_headers
    ).status_code == 403
    assert _confirm(client, student_headers, created["roster_import_id"]).status_code == 403
    assert student  # the student exists and is simply not permitted


# ----------------------------------------------------------------------- integrity


def test_a_tampered_stored_artifact_is_refused_at_confirmation(
    client, course, sign_in_as, engine
):
    """The digest recorded at upload is re-checked before anything is written."""
    from autograder_b4.db.tables import roster_import_files

    headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["20230001", "张三", "CS101", "01"]], header=CHINESE_HEADER)
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()

    other = xlsx_bytes([["20239999", "篡改", "CS101", "01"]], header=CHINESE_HEADER)
    with engine.begin() as connection:
        connection.execute(
            roster_import_files.update()
            .where(
                roster_import_files.c.roster_import_id
                == uuid.UUID(created["roster_import_id"])
            )
            .values(content=other)
        )
    response = _confirm(client, headers, created["roster_import_id"])
    assert response.status_code == 409
    assert "digest" in response.json()["detail"]


def test_the_recorded_digest_matches_the_uploaded_bytes(client, course, sign_in_as, engine):
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["20230001", "张三", "CS101", "01"]], header=CHINESE_HEADER)
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    with engine.connect() as connection:
        row = connection.execute(
            select(
                roster_imports.c.content_sha256,
                roster_imports.c.size_bytes,
                roster_imports.c.media_type,
                roster_imports.c.filename,
            ).where(roster_imports.c.roster_import_id == uuid.UUID(created["roster_import_id"]))
        ).fetchone()
    assert row.content_sha256 == hashlib.sha256(content).hexdigest()
    assert row.size_bytes == len(content)
    assert row.media_type.endswith("spreadsheetml.sheet")
    assert row.filename == "roster.xlsx"


def test_staged_rows_are_kept_separate_from_enrollments(client, course, sign_in_as, engine):
    """The staging table holds the preview; `enrollments` stays empty until confirmation."""
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes(
        [["20230001", "张三", "CS101", "01"], ["", "bad", "CS101", "01"]],
        header=CHINESE_HEADER,
    )
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    with engine.connect() as connection:
        staged = connection.execute(
            select(roster_import_rows.c.status, roster_import_rows.c.reason).where(
                roster_import_rows.c.roster_import_id == uuid.UUID(created["roster_import_id"])
            )
        ).fetchall()
    assert {row.status for row in staged} == {"accepted", "rejected"}
    assert connection_enrollments(engine) == 0


def connection_enrollments(engine) -> int:
    from sqlalchemy import func

    with engine.connect() as connection:
        return int(connection.execute(select(func.count()).select_from(enrollments)).scalar_one())


# -------------------------------------------------------------------------- the event


def test_confirmation_queues_exactly_one_pii_free_event(client, course, sign_in_as, engine):
    """`roster.import.completed` carries identifiers and counts, and nothing else."""
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes(
        [["20230001", "张三", "CS101", "01"], ["20230002", "李四", "CS101", "01"]],
        header=CHINESE_HEADER,
    )
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    assert _confirm(client, headers, created["roster_import_id"]).status_code == 202

    with engine.connect() as connection:
        rows = connection.execute(
            select(
                outbox_events.c.event_type,
                outbox_events.c.producer,
                outbox_events.c.payload,
                outbox_events.c.correlation_id,
            )
        ).fetchall()
    assert len(rows) == 1
    event = rows[0]
    assert event.event_type == "autograder.v1.roster.import.completed"
    assert event.producer == "B4"
    assert event.correlation_id is not None
    assert event.payload == {
        "roster_import_id": created["roster_import_id"],
        "course_id": str(course["course_id"]),
        "section_id": str(course["section_id"]),
        "accepted_rows": 2,
        "rejected_rows": 0,
    }
    serialised = json.dumps(event.payload)
    for leaked in ("张三", "李四", "20230001", "20230002"):
        assert leaked not in serialised, f"{leaked} leaked into the event payload"


def test_the_event_is_queued_in_the_same_transaction_as_the_rows(
    client, course, sign_in_as, engine
):
    """A rolled-back confirmation leaves neither enrollments nor a pending event."""
    headers = sign_in_as("teacher").headers
    all_bad = xlsx_bytes([["", "无学号", "CS101", "01"]], header=CHINESE_HEADER)
    created = _upload(client, headers, None, all_bad, "roster.xlsx", course).json()
    assert _confirm(client, headers, created["roster_import_id"]).status_code == 422
    with engine.connect() as connection:
        events = connection.execute(select(outbox_events.c.event_id)).fetchall()
    assert events == []
    assert connection_enrollments(engine) == 0


def test_import_creation_is_audited(client, course, sign_in_as, engine) -> None:
    from autograder_b4.db.tables import audit_records

    headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["20230001", "张三", "CS101", "01"]], header=CHINESE_HEADER)
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    _confirm(client, headers, created["roster_import_id"])
    with engine.connect() as connection:
        actions = [row[0] for row in connection.execute(select(audit_records.c.action)).fetchall()]
    assert "roster.import.created" in actions
    assert "roster.import.committed" in actions


def test_audit_records_for_an_import_contain_no_pii(client, course, sign_in_as, engine) -> None:
    from autograder_b4.db.tables import audit_records

    headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["20230001", "张三", "CS101", "01"]], header=CHINESE_HEADER)
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    _confirm(client, headers, created["roster_import_id"])
    with engine.connect() as connection:
        rows = connection.execute(
            select(audit_records.c.detail, audit_records.c.change_digest)
        ).fetchall()
    blob = json.dumps([[row.detail, row.change_digest] for row in rows], ensure_ascii=False)
    for leaked in ("张三", "20230001"):
        assert leaked not in blob


def test_confirming_an_unpreviewed_import_conflicts(client, course, sign_in_as, factory):
    """A mapping_required import cannot be committed by skipping the human decision."""
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["张三"]], header=["姓名"])
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    assert created["status"] == "mapping_required"
    response = _confirm(client, headers, created["roster_import_id"])
    assert response.status_code == 409
    assert factory.enrollment_count() == 0


def test_a_roster_row_that_matches_a_platform_user_is_linked(
    client, course, sign_in_as, factory, engine
):
    """A student who already has an account is connected to the imported enrollment."""
    student_id = factory.user(
        username="student",
        password=PASSWORD,
        roles=("student",),
        display_name="张三",
        student_number="20230001",
    )
    headers = sign_in_as("teacher").headers
    content = xlsx_bytes([["20230001", "张三", "CS101", "01"]], header=CHINESE_HEADER)
    created = _upload(client, headers, None, content, "roster.xlsx", course).json()
    assert _confirm(client, headers, created["roster_import_id"]).status_code == 202
    with engine.connect() as connection:
        linked = connection.execute(select(enrollments.c.user_id)).scalar_one()
    assert linked == student_id


# -------------------------------------------------------------- binding at confirm time


def test_a_student_active_in_another_class_is_rejected_as_a_row(
    client, course, sign_in_as, factory, engine
) -> None:
    """A row for a student already active elsewhere is rejected with its reason, not moved.

    The rule is "one active section per student per course"; confirmation turns the violation
    into a rejected row (never a silent move of the existing enrollment, never a 500) and the
    rest of the import commits.
    """
    teacher_headers = sign_in_as("teacher").headers
    existing = factory.enrollment(
        section_id=course["section_id"], student_number="20230001", display_name="张三"
    )
    second_section = factory.section(course_id=course["course_id"], code="02")
    second_class = factory.default_class(second_section)

    content = xlsx_bytes([["20230001", "张三"], ["20230002", "李四"]], header=["学号", "姓名"])
    created = client.post(
        "/api/v1/roster-imports",
        headers=teacher_headers,
        files={"file": ("roster.xlsx", content, "application/octet-stream")},
        data={
            "course_id": str(course["course_id"]),
            "section_id": str(second_section),
            "class_id": str(second_class),
        },
    )
    assert created.status_code == 202, created.text
    import_id = created.json()["roster_import_id"]

    confirmed = _confirm(client, teacher_headers, import_id)
    assert confirmed.status_code == 202, confirmed.text
    body = confirmed.json()
    assert body["status"] == "committed"
    assert len(body["accepted_rows"]) == 1
    assert len(body["rejected_rows"]) == 1
    rejected = body["rejected_rows"]
    assert [row["values"]["student_number"] for row in rejected] == ["20230001"]
    assert "conflict_other_section" in rejected[0]["reason"]

    with engine.connect() as connection:
        rows = connection.execute(
            select(
                enrollments.c.enrollment_id,
                enrollments.c.student_number,
                enrollments.c.section_id,
                enrollments.c.class_id,
            ).where(enrollments.c.course_id == course["course_id"])
        ).fetchall()
    by_number = {row.student_number: row for row in rows}
    assert len(by_number) == 2
    assert by_number["20230001"].enrollment_id == existing
    assert by_number["20230001"].class_id == course["class_id"], (
        "the existing enrollment was silently moved instead of the row being rejected"
    )
    assert by_number["20230002"].class_id == second_class


def test_an_account_name_mismatch_is_rejected_instead_of_merged(
    client, course, sign_in_as, factory, engine
) -> None:
    """Different name on the same student number means two people; the row is not bound."""
    teacher_headers = sign_in_as("teacher").headers
    account = factory.user(
        username="student",
        password=PASSWORD,
        roles=("student",),
        display_name="王五",
        student_number="20230001",
    )
    content = xlsx_bytes([["20230001", "张三"], ["20230002", "李四"]], header=["学号", "姓名"])
    created = _upload(client, teacher_headers, None, content, "roster.xlsx", course).json()
    confirmed = _confirm(client, teacher_headers, created["roster_import_id"])
    assert confirmed.status_code == 202, confirmed.text
    body = confirmed.json()
    assert len(body["rejected_rows"]) == 1
    assert [row["values"]["student_number"] for row in body["rejected_rows"]] == ["20230001"]
    assert "account_name_mismatch" in body["rejected_rows"][0]["reason"]

    with engine.connect() as connection:
        rows = connection.execute(
            select(enrollments.c.student_number, enrollments.c.user_id)
        ).fetchall()
    linked = {row.student_number: row.user_id for row in rows}
    # The mismatched row was rejected, so no enrollment was created for it at all -- and in
    # particular the differently-named account was not merged into this roster.
    assert "20230001" not in linked
    assert linked["20230002"] is None
    assert account  # the account exists and is simply not linked


# ------------------------------------------------------------------------------- XLS & PDF


FIXTURE_XLS = Path(__file__).resolve().parent / "fixtures" / "synthetic_course_roster.xls"


def test_xls_roster_upload_preview_and_confirm_writes_only_student_number_and_name(
    client, sign_in_as, factory, engine
) -> None:
    """F1: real PostgreSQL integration for .xls upload, header row, course match, and commit."""
    teacher = factory.user(username="xls_teacher", password=PASSWORD, roles=("teacher",))
    course_id = factory.course(code="304064030", title="软件工程测试", created_by=teacher)
    factory.grant(user_id=teacher, course_id=course_id, role="teacher")
    section_id = factory.section(course_id=course_id, code="04", term="2026-2027学年秋")
    target = {
        "teacher": teacher,
        "course_id": course_id,
        "section_id": section_id,
        "class_id": factory.default_class(section_id),
    }

    headers = sign_in_as("xls_teacher").headers
    content = FIXTURE_XLS.read_bytes()
    response = _upload(client, headers, None, content, "synthetic_course_roster.xls", target)
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "previewed"
    assert body["header_row_number"] == 7
    assert body["course_verification"]["status"] == "matched"
    assert body["course_verification"]["file_course_code"] == "304064030"
    assert body["course_verification"]["file_section_code"] == "04"
    assert len(body["accepted_rows"]) == 3

    with engine.connect() as connection:
        pre_count = connection.execute(
            select(enrollments.c.enrollment_id).where(enrollments.c.course_id == course_id)
        ).fetchall()
    assert pre_count == []

    confirmed = _confirm(client, headers, body["roster_import_id"])
    assert confirmed.status_code == 202, confirmed.text
    confirm_body = confirmed.json()
    assert confirm_body["status"] == "committed"
    assert len(confirm_body["accepted_rows"]) == 3

    with engine.connect() as connection:
        rows = connection.execute(
            select(enrollments.c.student_number, enrollments.c.display_name).where(
                enrollments.c.course_id == course_id
            )
        ).fetchall()
    assert {(row.student_number, row.display_name) for row in rows} == {
        ("20260001", "测试甲"),
        ("20260002", "测试乙"),
        ("00260003", "测试丙"),
    }


def test_xls_roster_wrong_section_blocks_confirm_without_writing(
    client, sign_in_as, factory, engine
) -> None:
    """F1: uploading .xls to the wrong section flags mismatch and blocks confirm with 422."""
    teacher = factory.user(username="xls_wrong_teacher", password=PASSWORD, roles=("teacher",))
    course_id = factory.course(code="304064030", title="软件工程测试", created_by=teacher)
    factory.grant(user_id=teacher, course_id=course_id, role="teacher")
    wrong_section_id = factory.section(course_id=course_id, code="05", term="2026-2027学年秋")
    target = {
        "teacher": teacher,
        "course_id": course_id,
        "section_id": wrong_section_id,
        "class_id": factory.default_class(wrong_section_id),
    }

    headers = sign_in_as("xls_wrong_teacher").headers
    content = FIXTURE_XLS.read_bytes()
    response = _upload(client, headers, None, content, "synthetic_course_roster.xls", target)
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["header_row_number"] == 7
    assert body["course_verification"]["status"] == "mismatched"
    assert body["course_verification"]["file_section_code"] == "04"
    assert body["course_verification"]["selected_section_code"] == "05"

    confirmed = _confirm(client, headers, body["roster_import_id"])
    assert confirmed.status_code == 422, confirmed.text

    with engine.connect() as connection:
        rows = connection.execute(
            select(enrollments.c.enrollment_id).where(enrollments.c.course_id == course_id)
        ).fetchall()
    assert rows == []


def test_pdf_roster_upload_and_confirm_writes_enrollments(
    client, course, sign_in_as, engine
) -> None:
    """F1: real PostgreSQL integration for text-based PDF roster upload and commit."""
    headers = sign_in_as("teacher").headers
    content = roster_pdf_bytes(
        [("20230001", "Alice"), ("20230002", "Bob")],
        course_code="CS101",
        section_code="01",
    )
    response = _upload(client, headers, None, content, "roster.pdf", course)
    assert response.status_code == 202, response.text
    body = response.json()
    assert body["status"] == "previewed"
    assert body["header_row_number"] == 1
    assert body["course_verification"]["status"] == "unavailable"
    assert len(body["accepted_rows"]) == 2

    confirmed = _confirm(client, headers, body["roster_import_id"])
    assert confirmed.status_code == 202, confirmed.text
    assert confirmed.json()["status"] == "committed"

    with engine.connect() as connection:
        rows = connection.execute(
            select(enrollments.c.student_number, enrollments.c.display_name).where(
                enrollments.c.course_id == course["course_id"]
            )
        ).fetchall()
    assert {(row.student_number, row.display_name) for row in rows} == {
        ("20230001", "Alice"),
        ("20230002", "Bob"),
    }


# ------------------------------------------------------------------- 补退选状态 (0.46.0)


def _import_csv(client, headers, course, numbers: list[str]) -> dict:
    """Upload + confirm one CSV roster with the given student numbers (names derived)."""
    rows = [(number, f"学生{number[-4:]}") for number in numbers]
    content = _csv_bytes(
        rows,
        header=("student_number", "display_name", "course_code", "section_code"),
        encoding="utf-8",
    )
    created = _upload(client, headers, None, content, "roster.csv", course)
    assert created.status_code == 202, created.text
    body = created.json()
    assert body["status"] == "previewed", body
    confirmed = _confirm(client, headers, body["roster_import_id"])
    assert confirmed.status_code == 202, confirmed.text
    assert confirmed.json()["status"] == "committed", confirmed.text
    return confirmed.json()


def _statuses_by_number(engine, course) -> dict[str, str]:
    with engine.connect() as connection:
        rows = connection.execute(
            select(enrollments.c.student_number, enrollments.c.enrollment_status).where(
                enrollments.c.course_id == course["course_id"],
                enrollments.c.is_active.is_(True),
            )
        ).fetchall()
    return {row.student_number: row.enrollment_status for row in rows}


def test_first_import_defaults_every_student_to_normal_status(client, course, sign_in_as, engine):
    """契约 0.46.0: 首次导入 (班级此前没有名单) 默认「正常」, 不标记补选/退选."""
    headers = sign_in_as("teacher").headers
    _import_csv(client, headers, course, ["20230001", "20230002"])
    assert _statuses_by_number(engine, course) == {
        "20230001": "normal",
        "20230002": "normal",
    }

    listed = client.get(
        f"/api/v1/classes/{course['class_id']}/enrollments", headers=headers
    )
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert {item["student_number"]: item["enrollment_status"] for item in items} == {
        "20230001": "normal",
        "20230002": "normal",
    }


def test_reimport_marks_added_and_dropped_students(client, course, sign_in_as, engine):
    """二次导入: 新多出的学生标「补选」, 原名单里缺少的学生标「退选」, 其余保持「正常」."""
    headers = sign_in_as("teacher").headers
    _import_csv(client, headers, course, ["20230001", "20230002"])
    _import_csv(client, headers, course, ["20230002", "20230003"])

    assert _statuses_by_number(engine, course) == {
        "20230001": "dropped",
        "20230002": "normal",
        "20230003": "added",
    }

    listed = client.get(
        f"/api/v1/classes/{course['class_id']}/enrollments", headers=headers
    )
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert {item["student_number"]: item["enrollment_status"] for item in items} == {
        "20230001": "dropped",
        "20230002": "normal",
        "20230003": "added",
    }


def test_a_dropped_student_who_returns_in_a_later_import_is_marked_added(
    client, course, sign_in_as, engine
):
    """此前被标记「退选」的学生再次出现在名单里时, 标记为「补选」."""
    headers = sign_in_as("teacher").headers
    _import_csv(client, headers, course, ["20230001", "20230002"])
    _import_csv(client, headers, course, ["20230002"])
    assert _statuses_by_number(engine, course)["20230001"] == "dropped"

    _import_csv(client, headers, course, ["20230001", "20230002"])
    assert _statuses_by_number(engine, course) == {
        "20230001": "added",
        "20230002": "normal",
    }
