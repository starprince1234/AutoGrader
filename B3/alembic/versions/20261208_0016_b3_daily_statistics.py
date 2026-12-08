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
        "ix_qv_daily_stats_day",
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
    _grant_privileges()


def _grant_privileges() -> None:
    """DML on the rollup tables for the two application roles, when they exist.

    ``0002`` grants only ``SELECT`` through the default privileges; the consumer and
    the rebuild write here, so the write privilege is issued explicitly for the new
    tables. Same guard as the earlier migrations: a database provisioned with other
    role names is skipped instead of failing.
    """
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'autograder_b3_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    b3.question_version_daily_stats,
                    b3.question_version_daily_buckets
                    TO autograder_b3_app;
            END IF;

            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'autograder_b3_internal') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON
                    b3.question_version_daily_stats,
                    b3.question_version_daily_buckets
                    TO autograder_b3_internal;
            END IF;
        END
        $$;
        """
    )


def _backfill() -> None:
    """Warm the rollup from the durable inbox, page by page.

    Deliberately *not* ``stream_results``: that execution option sticks to the
    connection, and the next statement on it (Alembic's own version update) would be
    issued as ``DECLARE CURSOR FOR UPDATE ...``. Keyset pagination reads the table in
    bounded batches without touching the connection's execution options.
    """
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from autograder_b3.events.whitelist import event_from_inbox_row
    from autograder_b3.stats.aggregator import write_daily_increment

    bind = op.get_bind()
    columns = (
        "event_id, event_type, schema_version, occurred_at, correlation_id, "
        "causation_id, producer, payload"
    )
    now = datetime.now(UTC)
    total = 0
    cursor: tuple[object, object] | None = None
    while True:
        where = ""
        params: dict[str, object] = {"limit": BATCH_SIZE}
        if cursor is not None:
            where = "WHERE (occurred_at, event_id) > (:last_at, :last_id)"
            params["last_at"] = cursor[0]
            params["last_id"] = cursor[1]
        statement = sa.text(
            f"SELECT {columns} FROM b3.event_inbox {where} "
            "ORDER BY occurred_at, event_id LIMIT :limit"
        )
        rows = list(bind.execute(statement, params).mappings())
        if not rows:
            break
        events = [
            event_from_inbox_row(
                SimpleNamespace(
                    event_id=mapping["event_id"],
                    event_type=mapping["event_type"],
                    schema_version=mapping["schema_version"],
                    occurred_at=mapping["occurred_at"],
                    correlation_id=mapping["correlation_id"],
                    causation_id=mapping["causation_id"],
                    producer=mapping["producer"],
                    payload=mapping["payload"],
                )
            )
            for mapping in rows
        ]
        total += len(events)
        # Only the daily rollup is written here: the totals tables were already
        # correct before this migration, so incrementing them would double count.
        write_daily_increment(bind, events, now=now)
        last = rows[-1]
        cursor = (last["occurred_at"], last["event_id"])
    if total:
        print(f"b3 daily statistics rollup: backfilled {total} events")


def downgrade() -> None:
    op.drop_table("question_version_daily_buckets", schema=SCHEMA)
    op.drop_index("ix_qv_daily_stats_day", table_name="question_version_daily_stats", schema=SCHEMA)
    op.drop_table("question_version_daily_stats", schema=SCHEMA)
