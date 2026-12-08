"""Window planning: which days a window fully covers and which edges stay raw.

The planner is the part of the windowed statistics design that can silently
double count or drop a day, so it is tested on its own — no database, no events.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, UTC

import pytest

from autograder_b3.stats.window import plan_window


def at(day: date, hour: int = 0, minute: int = 0, second: int = 0, micro: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, second, micro, tzinfo=UTC)


D1 = date(2026, 9, 15)
D2 = date(2026, 9, 16)
D3 = date(2026, 9, 17)


def test_a_window_inside_one_day_scans_only_that_window() -> None:
    plan = plan_window(from_at=at(D1, 9), to_at=at(D1, 11))
    assert plan.covered is None
    assert plan.partial_ranges == ((at(D1, 9), at(D1, 11)),)


def test_whole_days_are_answered_from_the_rollup() -> None:
    plan = plan_window(from_at=at(D1), to_at=at(D3, 23, 59, 59, 999999))
    assert plan.covered == (D1, D3)
    assert plan.partial_ranges == ()


def test_a_mid_day_start_leaves_only_the_first_day_raw() -> None:
    plan = plan_window(from_at=at(D1, 9), to_at=at(D3, 23, 59, 59, 999999))
    assert plan.covered == (D2, D3)
    assert plan.partial_ranges == ((at(D1, 9), at(D2) - timedelta(microseconds=1)),)


def test_a_mid_day_end_leaves_only_the_last_day_raw() -> None:
    plan = plan_window(from_at=at(D1), to_at=at(D3, 10))
    assert plan.covered == (D1, D2)
    assert plan.partial_ranges == ((at(D3), at(D3, 10)),)


def test_both_edges_partial_leaves_the_days_between_them_to_the_rollup() -> None:
    plan = plan_window(from_at=at(D1, 9), to_at=at(D3, 10))
    assert plan.covered == (D2, D2)
    assert plan.partial_ranges == (
        (at(D1, 9), at(D2) - timedelta(microseconds=1)),
        (at(D3), at(D3, 10)),
    )


def test_an_open_start_means_every_day_before_the_end_is_covered() -> None:
    plan = plan_window(from_at=None, to_at=at(D2, 10))
    assert plan.covered == (None, D1)
    assert plan.partial_ranges == ((at(D2), at(D2, 10)),)


def test_an_open_start_at_midnight_keeps_the_inclusive_bound_instant() -> None:
    plan = plan_window(from_at=None, to_at=at(D2))
    assert plan.covered == (None, D1)
    # `to` is inclusive: the single instant D2 00:00 is still inside the window.
    assert plan.partial_ranges == ((at(D2), at(D2)),)


def test_an_open_end_covers_every_day_after_the_start() -> None:
    plan = plan_window(from_at=at(D1), to_at=None)
    assert plan.covered == (D1, None)
    assert plan.partial_ranges == ()


def test_an_open_end_with_a_mid_day_start_leaves_one_partial_range() -> None:
    plan = plan_window(from_at=at(D1, 9), to_at=None)
    assert plan.covered == (D2, None)
    assert plan.partial_ranges == ((at(D1, 9), at(D2) - timedelta(microseconds=1)),)


def test_a_window_that_covers_one_full_day_plus_edges_of_the_neighbours() -> None:
    plan = plan_window(from_at=at(D1, 22), to_at=at(D3, 2))
    assert plan.covered == (D2, D2)
    assert plan.partial_ranges == (
        (at(D1, 22), at(D2) - timedelta(microseconds=1)),
        (at(D3), at(D3, 2)),
    )


def test_a_reversed_window_is_rejected() -> None:
    with pytest.raises(ValueError):
        plan_window(from_at=at(D2), to_at=at(D1))


def test_no_bounds_is_rejected() -> None:
    with pytest.raises(ValueError):
        plan_window(from_at=None, to_at=None)


def test_bounds_are_normalised_to_utc() -> None:
    from datetime import timezone

    tz8 = timezone(timedelta(hours=8))
    # 2026-09-16 02:00+08:00 is 2026-09-15 18:00Z, so the first covered day is D2.
    start = datetime(2026, 9, 16, 2, 0, tzinfo=tz8)
    plan = plan_window(from_at=start, to_at=at(D3, 23, 59, 59, 999999))
    assert plan.covered == (D2, D3)
    assert plan.partial_ranges[0][0] == datetime(2026, 9, 15, 18, 0, tzinfo=UTC)
