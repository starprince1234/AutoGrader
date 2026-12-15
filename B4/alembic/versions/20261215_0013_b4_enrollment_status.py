"""Add ``enrollment_status`` (补退选状态) to ``b4.enrollments``.

Revision ID: 20261215_0013
Revises: 20261118_0012
Create Date: 2026-12-15

Contract 0.46.0 adds ``enrollment_status`` to ``EnrollmentPublic``. The default is
``normal`` for existing rows and for a first import; a re-import of a class that already
has a roster computes the diff against the existing rows:

* a student who was not in the existing roster -> ``added`` (补选);
* an existing student missing from the new file -> ``dropped`` (退选, the row is kept);
* everyone else -> ``normal``.

The column is NOT NULL with a server default so every pre-existing row reads ``normal``
without a backfill; the CHECK constraint keeps a typo from silently becoming a status.
"""

from alembic import op

revision = "20261215_0013"
down_revision = "20261118_0012"
branch_labels = None
depends_on = None

SCHEMA = "b4"
TABLE = "enrollments"
COLUMN = "enrollment_status"
CONSTRAINT = "ck_enrollments_enrollment_status"
ALLOWED = "('normal', 'added', 'dropped')"


def upgrade() -> None:
    op.execute(
        f"ALTER TABLE {SCHEMA}.{TABLE} "
        f"ADD COLUMN IF NOT EXISTS {COLUMN} text NOT NULL DEFAULT 'normal'"
    )
    op.execute(f"ALTER TABLE {SCHEMA}.{TABLE} DROP CONSTRAINT IF EXISTS {CONSTRAINT}")
    op.execute(
        f"ALTER TABLE {SCHEMA}.{TABLE} "
        f"ADD CONSTRAINT {CONSTRAINT} CHECK ({COLUMN} IN {ALLOWED})"
    )


def downgrade() -> None:
    op.execute(f"ALTER TABLE {SCHEMA}.{TABLE} DROP CONSTRAINT IF EXISTS {CONSTRAINT}")
    op.execute(f"ALTER TABLE {SCHEMA}.{TABLE} DROP COLUMN IF EXISTS {COLUMN}")
