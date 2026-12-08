"""Add the per-day statistics rollup used by windowed queries.

``RQ-B-3-30`` window queries (``from``/``to``) used to recompute by re-reading
every ``b3.event_inbox`` row in the window: 100k events / 30 days measured
23.7 s on the 1 vCPU host. The rollup keeps the same integer counters per
``(question_version_id, day)``, so a window is answered from the days it fully
covers and only the at most two partially covered edge days are re-read.

The backfill below is part of the migration on purpose: a window query that read
an incomplete rollup would silently return smaller numbers than the event scan,
which is the one failure mode this design must not have. Rows are streamed and
parsed with the same whitelist the consumer uses, so a row that somehow holds a
forbidden field cannot re-enter the aggregation through the backfill either.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261208_0016"
down_revision = "20261118_0015"
branch_labels = None
depends_on = None

SCHEMA = "b3"
BATCH_SIZE = 2_000


def upgrade() -> None:
    op.create_table(
        "question_version_daily_stats",
        sa.Column("question_version_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("attempt_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("pass_known_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("pass_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column(
            "unbucketed_attempt_count", sa.BigInteger(), nullable=False, server_default="0"
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("question_version_id", "day"),
        sa.CheckConstraint("attempt_count >= 0", name="ck_qv_daily_attempt_count"),
        sa.CheckConstraint("pass_known_count >= 0", name="ck_qv_daily_pass_known"),
        sa.CheckConstraint("pass_count >= 0", name="ck_qv_daily_pass_count"),
        sa.CheckConstraint("pass_count <= pass_known_count", name="ck_qv_daily_pass_le_known"),
        sa.CheckConstraint("unbucketed_attempt_count >= 0", name="ck_qv_daily_unbucketed"),
        schema=SCHEMA,
    )
    op.create_index(
        "idx_qv_daily_stats_day",
        "question_version_daily_stats",
        ["day"],
        schema=SCHEMA,
    )
    op.create_table(
        "question_version_daily_buckets",
        sa.Column("question_version_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=False),
        sa.Column("bucket_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("question_version_id", "day", "kind", "label"),
        sa.CheckConstraint("bucket_count >= 0", name="ck_qv_daily_bucket_count"),
        sa.CheckConstraint("kind IN ('score', 'failure')", name="ck_qv_daily_bucket_kind"),
        schema=SCHEMA,
    )

    _backfill()


def _backfill() -> None:
    """Warm the rollup from the durable inbox, streaming and batching."""
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from autograder_b3.events.whitelist import event_from_inbox_row
    from autograder_b3.stats.aggregator import write_daily_increment

    bind = op.get_bind()
    columns = (
        "event_id, event_type, schema_version, occurred_at, correlation_id, "
        "causation_id, producer, payload"
    )
    result = bind.execution_options(stream_results=True).execute(
        sa.text(f"SELECT {columns} FROM b3.event_inbox ORDER BY occurred_at, event_id")
    )
    now = datetime.now(UTC)
    batch: list = []
    total = 0
    for mapping in result.mappings():
        row = SimpleNamespace(
            event_id=mapping["event_id"],
            event_type=mapping["event_type"],
            schema_version=mapping["schema_version"],
            occurred_at=mapping["occurred_at"],
            correlation_id=mapping["correlation_id"],
            causation_id=mapping["causation_id"],
            producer=mapping["producer"],
            payload=mapping["payload"],
        )
        batch.append(event_from_inbox_row(row))
        if len(batch) >= BATCH_SIZE:
            total += len(batch)
            # Only the daily rollup is written here: the totals tables were already
            # correct before this migration, so incrementing them would double count.
            write_daily_increment(bind, batch, now=now)
            batch = []
    if batch:
        total += len(batch)
        write_daily_increment(bind, batch, now=now)
    if total:
        print(f"b3 daily statistics rollup: backfilled {total} events")


def downgrade() -> None:
    op.drop_table("question_version_daily_buckets", schema=SCHEMA)
    op.drop_index("idx_qv_daily_stats_day", table_name="question_version_daily_stats", schema=SCHEMA)
    op.drop_table("question_version_daily_stats", schema=SCHEMA)
