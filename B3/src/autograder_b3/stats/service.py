"""Statistics service: consumption, rebuild-by-replay and query.

Three entry points, all sharing ``stats.aggregator``'s accounting:

* :func:`apply_consumed_event` - incremental, called by the event consumer after
  the inbox claims the event;
* :func:`rebuild_statistics` - clear the pre-aggregated tables and recompute from
  the durable inbox, in ``occurred_at`` order. This is the "从事件重放重建统计"
  acceptance (``RQ-B-3-30``);
* :func:`question_statistics` - read model. Without a time window it reads the
  pre-aggregated totals (fast path, suitable for 100k+ events); with
  ``from``/``to`` it recomputes from the inbox rows in that window, paging through
  them so a wide window costs bounded memory instead of loading every row, so a
  filtered answer can never disagree with a full replay.

Statistics are also readable straight from the event stream, which is what makes
"replay yields the same numbers" testable without a second data path.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from collections.abc import Mapping, Sequence
from uuid import UUID

from sqlalchemy.orm import Session

from ..dto.internal import EvaluationCompletedEvent
from ..errors import EventRejected
from ..events.whitelist import event_from_inbox_row
from ..infra.repositories import EventStoreRepository
from .aggregator import (
    Accumulator,
    RebuildReport,
    accumulate,
    apply_event_increment,
    read_daily_totals,
    read_totals,
    write_absolute_daily,
    write_absolute_totals,
)
from .window import plan_window

@dataclass(frozen=True)
class StatisticsResult:
    """Aggregate view for one question (or one version of it)."""

    question_id: UUID
    question_version_id: UUID | None
    attempt_count: int
    pass_rate: float
    pass_known_count: int
    score_distribution: Mapping[str, int]
    failure_category_distribution: Mapping[str, int]
    unbucketed_attempt_count: int
    computed_at: datetime

    def as_dict(self) -> dict[str, object]:
        return {
            "question_id": str(self.question_id),
            "question_version_id": (
                None if self.question_version_id is None else str(self.question_version_id)
            ),
            "attempt_count": self.attempt_count,
            "pass_rate": self.pass_rate,
            "pass_known_count": self.pass_known_count,
            "score_distribution": dict(self.score_distribution),
            "failure_category_distribution": dict(self.failure_category_distribution),
            "unbucketed_attempt_count": self.unbucketed_attempt_count,
        }


def apply_consumed_event(
    session: Session, event: EvaluationCompletedEvent, *, now: datetime
) -> None:
    apply_event_increment(session, event, now=now)


def rebuild_statistics(session: Session, *, now: datetime) -> RebuildReport:
    """Rebuild every aggregate from the durable inbox (idempotent by construction)."""
    store = EventStoreRepository(session)
    rows = store.inbox_rows_in_order()
    events = [event_from_inbox_row(row) for row in rows]
    totals = accumulate(events)
    store.clear_statistics()
    write_absolute_totals(session, totals, now=now)
    write_absolute_daily(session, events, now=now)
    return RebuildReport(event_count=len(events), version_count=len(totals), totals=totals)


def statistics_for_versions(
    session: Session,
    *,
    version_ids: Sequence[UUID],
    from_at: datetime | None = None,
    to_at: datetime | None = None,
) -> Accumulator:
    """Aggregate over ``version_ids``; windowed queries use the per-day rollup.

    A window is answered from ``question_version_daily_stats`` for every day it
    fully covers, plus a raw inbox scan for the at most two days the window cuts in
    half. The counts are the same integers a full scan would produce, so the fast
    path cannot disagree with a replay; what changes is how many rows get read — a
    30-day window reads ~30 rollup rows per version instead of every event in it.
    """
    if from_at is not None or to_at is not None:
        return _windowed_statistics(
            session, version_ids=version_ids, from_at=from_at, to_at=to_at
        )
    totals = read_totals(session, version_ids)
    merged = Accumulator()
    for accumulator in totals.values():
        _merge(merged, accumulator)
    return merged


def _windowed_statistics(
    session: Session,
    *,
    version_ids: Sequence[UUID],
    from_at: datetime | None,
    to_at: datetime | None,
) -> Accumulator:
    plan = plan_window(from_at=from_at, to_at=to_at)
    merged = Accumulator()
    if plan.covered is not None:
        covered_from, covered_to = plan.covered
        for accumulator in read_daily_totals(
            session, version_ids, from_day=covered_from, to_day=covered_to
        ).values():
            _merge(merged, accumulator)
    if plan.partial_ranges:
        store = EventStoreRepository(session)
        for edge_from, edge_to in plan.partial_ranges:
            totals: dict[UUID, Accumulator] = {}
            for row in store.inbox_rows_in_window(
                version_ids=list(version_ids), from_at=edge_from, to_at=edge_to
            ):
                event = event_from_inbox_row(row)
                totals.setdefault(event.question_version_id, Accumulator()).add(event)
            for accumulator in totals.values():
                _merge(merged, accumulator)
    return merged


def build_result(
    *,
    question_id: UUID,
    question_version_id: UUID | None,
    accumulator: Accumulator,
    computed_at: datetime,
) -> StatisticsResult:
    return StatisticsResult(
        question_id=question_id,
        question_version_id=question_version_id,
        attempt_count=accumulator.attempt_count,
        pass_rate=_clamp_pass_rate(accumulator.pass_rate),
        pass_known_count=accumulator.pass_known_count,
        score_distribution=dict(sorted(accumulator.score_buckets.items())),
        failure_category_distribution=dict(sorted(accumulator.failure_categories.items())),
        unbucketed_attempt_count=accumulator.unbucketed_attempt_count,
        computed_at=computed_at,
    )


def _merge(target: Accumulator, source: Accumulator) -> None:
    target.attempt_count += source.attempt_count
    target.pass_known_count += source.pass_known_count
    target.pass_count += source.pass_count
    target.unbucketed_attempt_count += source.unbucketed_attempt_count
    target.score_buckets.update(source.score_buckets)
    target.failure_categories.update(source.failure_categories)
    for attribute in ("first_occurred_at", "last_occurred_at"):
        candidate = getattr(source, attribute)
        if candidate is None:
            continue
        current = getattr(target, attribute)
        if current is None:
            setattr(target, attribute, candidate)
        elif attribute == "first_occurred_at" and candidate < current:
            setattr(target, attribute, candidate)
        elif attribute == "last_occurred_at" and candidate > current:
            setattr(target, attribute, candidate)


def _clamp_pass_rate(value: float) -> float:
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def replay_from_envelopes(
    session: Session, envelopes: Sequence[Mapping[str, object]], *, now: datetime
) -> RebuildReport:
    """Test/ops helper: rebuild from raw envelopes instead of the inbox.

    Uses the same validation and accounting as consumption, so it doubles as the
    "replay is stable" evidence: feeding the same envelopes twice gives the same
    numbers, whichever path is used.
    """
    from ..events.whitelist import parse_evaluation_completed

    events = []
    for envelope in envelopes:
        parsed = parse_evaluation_completed(envelope)
        if parsed is None:  # pragma: no cover - parse never returns None
            raise EventRejected("event could not be parsed")
        events.append(parsed)
    totals = accumulate(events)
    EventStoreRepository(session).clear_statistics()
    write_absolute_totals(session, totals, now=now)
    write_absolute_daily(session, events, now=now)
    return RebuildReport(event_count=len(events), version_count=len(totals), totals=totals)
