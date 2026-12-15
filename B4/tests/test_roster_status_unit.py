"""Pure unit tests for 补退选状态 (contract 0.46.0) — no database, no FastAPI app.

The rule is the diff between the class's existing roster and the rows of the new import:

* a first import (no existing roster) -> everyone ``normal``;
* a student new to the roster -> ``added`` (补选);
* a student who was in the roster but is missing from the new file -> ``dropped`` (退选);
* a student who was ``dropped`` and returns -> ``added`` again;
* an unchanged student -> ``normal``.
"""

from __future__ import annotations

from autograder_b4.roster_status import (
    ENROLLMENT_STATUS_ADDED,
    ENROLLMENT_STATUS_DROPPED,
    ENROLLMENT_STATUS_NORMAL,
    compute_enrollment_statuses,
)


def test_first_import_marks_everyone_normal() -> None:
    statuses = compute_enrollment_statuses({}, ["20260001", "20260002"])
    assert statuses == {"20260001": ENROLLMENT_STATUS_NORMAL, "20260002": ENROLLMENT_STATUS_NORMAL}


def test_reimport_marks_new_students_added_and_missing_students_dropped() -> None:
    existing = {"20260001": "normal", "20260002": "normal"}
    statuses = compute_enrollment_statuses(existing, ["20260002", "20260003"])
    assert statuses == {
        "20260002": ENROLLMENT_STATUS_NORMAL,
        "20260003": ENROLLMENT_STATUS_ADDED,
        "20260001": ENROLLMENT_STATUS_DROPPED,
    }


def test_unchanged_reimport_is_all_normal() -> None:
    existing = {"20260001": "normal", "20260002": "normal"}
    statuses = compute_enrollment_statuses(existing, ["20260001", "20260002"])
    assert statuses == {"20260001": ENROLLMENT_STATUS_NORMAL, "20260002": ENROLLMENT_STATUS_NORMAL}


def test_a_previously_dropped_student_returning_is_added() -> None:
    existing = {"20260001": "dropped", "20260002": "normal"}
    statuses = compute_enrollment_statuses(existing, ["20260001"])
    assert statuses == {
        "20260001": ENROLLMENT_STATUS_ADDED,
        "20260002": ENROLLMENT_STATUS_DROPPED,
    }


def test_a_still_missing_student_stays_dropped() -> None:
    existing = {"20260001": "dropped", "20260002": "normal"}
    statuses = compute_enrollment_statuses(existing, ["20260002"])
    assert statuses == {
        "20260002": ENROLLMENT_STATUS_NORMAL,
        "20260001": ENROLLMENT_STATUS_DROPPED,
    }


def test_duplicate_numbers_in_the_incoming_list_are_tolerated() -> None:
    statuses = compute_enrollment_statuses({}, ["20260001", "20260001"])
    assert statuses == {"20260001": ENROLLMENT_STATUS_NORMAL}


def test_an_not_previously_added_student_becomes_normal_on_a_later_unchanged_import() -> None:
    statuses = compute_enrollment_statuses({"20260001": "added"}, ["20260001"])
    assert statuses == {"20260001": ENROLLMENT_STATUS_NORMAL}
