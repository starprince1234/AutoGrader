"""Window planning for statistics queries (``RQ-B-3-30``).

A windowed query answers from the per-day rollup for every day it fully covers,
and re-reads the inbox only for the days the window cuts in half. That keeps the
result identical to a full event scan while bounding the work: the number of
events read is at most two days' worth, regardless of how wide the window is.

The planning is a pure function so the day arithmetic (midnight boundaries, a
window that starts and ends inside the same day, an open-ended bound) can be
tested without a database.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, UTC

DAY = timedelta(days=1)
#: `inbox_rows_in_window` treats `to_at` as inclusive; an exclusive day end becomes
#: an inclusive instant one microsecond earlier, which no RFC 3339 millisecond
#: timestamp can sit inside.
LAST_INSTANT = timedelta(microseconds=1)
#: Contract timestamps carry millisecond precision (RFC 3339 with millis), so a
#: bound of 23:59:59.999 is the last instant a caller can name for that day and
#: means "the whole day". Anything coarser would send a full-day window down the
#: raw scan for no reason.
DAY_RESOLUTION = timedelta(milliseconds=1)


def day_start(day: date) -> datetime:
    """Midnight UTC of ``day`` — the boundary the rollup groups by."""
    return datetime.combine(day, time.min, tzinfo=UTC)


@dataclass(frozen=True)
class WindowPlan:
    """Which days to read from the rollup, and which sub-ranges to scan raw."""

    #: Inclusive day range answered by the rollup; ``None`` means no full days.
    #: Either end may be ``None`` when the corresponding bound is open.
    covered: tuple[date | None, date | None] | None
    #: Inclusive ``(from, to)`` instants that the window only partially covers.
    partial_ranges: tuple[tuple[datetime, datetime], ...]

    @property
    def reads_raw_events(self) -> bool:
        return bool(self.partial_ranges)


def plan_window(*, from_at: datetime | None, to_at: datetime | None) -> WindowPlan:
    """Split a window into fully covered days and partially covered edges."""
    if from_at is None and to_at is None:
        raise ValueError("plan_window needs at least one bound")
    start_bound = from_at.astimezone(UTC) if from_at is not None else None
    end_bound = to_at.astimezone(UTC) if to_at is not None else None
    if start_bound is not None and end_bound is not None and start_bound > end_bound:
        raise ValueError("from must not be later than to")

    # Both bounds inside one day: scan exactly the window unless it spans the whole
    # day at millisecond resolution (start at midnight, end at 23:59:59.999).
    if (
        start_bound is not None
        and end_bound is not None
        and start_bound.date() == end_bound.date()
    ):
        day = start_bound.date()
        if start_bound <= day_start(day) and end_bound >= day_start(day) + DAY - DAY_RESOLUTION:
            return WindowPlan(covered=(day, day), partial_ranges=())
        return WindowPlan(covered=None, partial_ranges=((start_bound, end_bound),))

    covered_from: date | None = None
    covered_to: date | None = None
    partial: list[tuple[datetime, datetime]] = []

    if start_bound is not None:
        day = start_bound.date()
        start = day_start(day)
        if start_bound <= start:
            covered_from = day
        else:
            partial.append((start_bound, start + DAY - LAST_INSTANT))
            covered_from = day + DAY
    if end_bound is not None:
        day = end_bound.date()
        start = day_start(day)
        if end_bound >= start + DAY - DAY_RESOLUTION:
            covered_to = day
        else:
            # `to` is inclusive, so the instant named by the bound is itself inside the
            # window: a bound at midnight still includes `day` 00:00:00.000 exactly,
            # which is why the edge range covers [day start, bound] and not less.
            covered_to = day - DAY
            partial.append((start, end_bound))

    if covered_from is not None and covered_to is not None and covered_from > covered_to:
        return WindowPlan(covered=None, partial_ranges=tuple(partial))
    return WindowPlan(covered=(covered_from, covered_to), partial_ranges=tuple(partial))
