"""SQLAlchemy Core definitions for the `b4` schema.

Every table is schema-qualified: B4 owns `b4` and nothing else, and an unqualified name
would resolve through `search_path`, which is exactly the coupling the boundary rules
forbid. These definitions are checked against the live database by
`tests/test_schema_conformance.py`, so a migration and a query can never drift apart
silently.

Physical DDL authority remains `alembic/versions/**` (docs/README.md).
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Integer,
    LargeBinary,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID

SCHEMA = "b4"

#: `timestamptz` at millisecond precision, matching docs/database/table-standards.md §3.
TIMESTAMPTZ = DateTime(timezone=True)

metadata = MetaData(schema=SCHEMA)

users = Table(
    "users",
    metadata,
    Column("user_id", PGUUID(as_uuid=True), primary_key=True),
    Column("username", Text, nullable=False, unique=True),
    Column("display_name", Text, nullable=False),
    Column("student_number", Text, nullable=True, unique=True),
    Column("email", Text, nullable=True),
    Column("is_active", Boolean, nullable=False, server_default="true"),
    Column("deactivated_at", TIMESTAMPTZ, nullable=True),
    #: `admin` for accounts an administrator created; `self` for self-service registration.
    #: Operational only: it answers "where did this account come from" without a second table.
    Column("created_via", Text, nullable=False, server_default="admin"),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("updated_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

courses = Table(
    "courses",
    metadata,
    Column("course_id", PGUUID(as_uuid=True), primary_key=True),
    # Optional label: uniqueness applies only to the codes that exist, which is why the
    # database enforces it with a partial unique index instead of `unique=True` here.
    Column("course_code", Text, nullable=True),
    Column("title", Text, nullable=False),
    Column("created_by", PGUUID(as_uuid=True), nullable=True),
    Column("is_active", Boolean, nullable=False, server_default="true"),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("updated_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

sections = Table(
    "sections",
    metadata,
    Column("section_id", PGUUID(as_uuid=True), primary_key=True),
    Column("course_id", PGUUID(as_uuid=True), nullable=False),
    Column("section_code", Text, nullable=False),
    Column("term", Text, nullable=True),
    Column("created_by", PGUUID(as_uuid=True), nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("updated_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    UniqueConstraint("section_id", "course_id", name="uq_sections_section_id_course_id"),
)

#: A class (班级) inside a section (课序). The section/class split is what lets several
#: registered classes share one 课序; before this table existed one class *was* one section.
classes = Table(
    "classes",
    metadata,
    Column("class_id", PGUUID(as_uuid=True), primary_key=True),
    Column("section_id", PGUUID(as_uuid=True), nullable=False),
    Column("class_name", Text, nullable=False),
    #: `registered_class` (attached from an allowlist batch), `roster_import` (uploaded
    #: file) or `manual` (empty class created by hand / back-filled from a section code).
    Column("source", Text, nullable=False),
    Column("allowlist_batch_id", PGUUID(as_uuid=True), nullable=True),
    Column("created_by", PGUUID(as_uuid=True), nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("updated_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    UniqueConstraint("class_id", "section_id", name="uq_classes_class_id_section_id"),
    UniqueConstraint("section_id", "class_name", name="uq_classes_section_id_class_name"),
)

roles = Table(
    "roles",
    metadata,
    Column("role_id", PGUUID(as_uuid=True), primary_key=True),
    Column("user_id", PGUUID(as_uuid=True), nullable=False),
    Column("role", Text, nullable=False),
    Column("course_id", PGUUID(as_uuid=True), nullable=True),
    Column("granted_by", PGUUID(as_uuid=True), nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

credentials = Table(
    "credentials",
    metadata,
    Column("credential_id", PGUUID(as_uuid=True), primary_key=True),
    Column("user_id", PGUUID(as_uuid=True), nullable=False, unique=True),
    Column("password_hash", Text, nullable=False),
    Column("hash_algorithm", Text, nullable=False),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("updated_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

sessions = Table(
    "sessions",
    metadata,
    Column("session_id", PGUUID(as_uuid=True), primary_key=True),
    Column("user_id", PGUUID(as_uuid=True), nullable=False),
    Column("family_id", PGUUID(as_uuid=True), nullable=False),
    Column("refresh_token_hash", Text, nullable=False),
    Column("issued_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("expires_at", TIMESTAMPTZ, nullable=False),
    Column("rotated_at", TIMESTAMPTZ, nullable=True),
    Column("revoked_at", TIMESTAMPTZ, nullable=True),
    Column("replaced_by", PGUUID(as_uuid=True), nullable=True),
    Column("revoked_reason", Text, nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("updated_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

roster_imports = Table(
    "roster_imports",
    metadata,
    Column("roster_import_id", PGUUID(as_uuid=True), primary_key=True),
    Column("course_id", PGUUID(as_uuid=True), nullable=False),
    Column("section_id", PGUUID(as_uuid=True), nullable=False),
    Column("class_id", PGUUID(as_uuid=True), nullable=True),
    Column("status", Text, nullable=False),
    Column("filename", Text, nullable=False),
    Column("media_type", Text, nullable=False),
    Column("content_sha256", Text, nullable=False),
    Column("size_bytes", BigInteger, nullable=False),
    Column("detected_columns", JSONB, nullable=False, server_default="'[]'::jsonb"),
    Column("proposed_mapping", JSONB, nullable=False, server_default="'{}'::jsonb"),
    Column("confirmed_mapping", JSONB, nullable=True),
    Column("parse_detail", Text, nullable=True),
    Column("accepted_count", Integer, nullable=False, server_default="0"),
    Column("rejected_count", Integer, nullable=False, server_default="0"),
    Column("idempotency_key", Text, nullable=True),
    Column("created_by", PGUUID(as_uuid=True), nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("updated_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("committed_at", TIMESTAMPTZ, nullable=True),
)

roster_import_files = Table(
    "roster_import_files",
    metadata,
    Column("file_id", PGUUID(as_uuid=True), primary_key=True),
    Column("roster_import_id", PGUUID(as_uuid=True), nullable=False),
    Column("content", LargeBinary, nullable=False),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

roster_import_rows = Table(
    "roster_import_rows",
    metadata,
    Column("row_id", PGUUID(as_uuid=True), primary_key=True),
    Column("roster_import_id", PGUUID(as_uuid=True), nullable=False),
    Column("row_number", Integer, nullable=False),
    Column("status", Text, nullable=False),
    Column("row_values", JSONB, nullable=False),
    Column("reason", Text, nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

enrollments = Table(
    "enrollments",
    metadata,
    Column("enrollment_id", PGUUID(as_uuid=True), primary_key=True),
    Column("course_id", PGUUID(as_uuid=True), nullable=False),
    Column("section_id", PGUUID(as_uuid=True), nullable=False),
    Column("class_id", PGUUID(as_uuid=True), nullable=False),
    Column("user_id", PGUUID(as_uuid=True), nullable=True),
    Column("student_number", Text, nullable=False),
    Column("display_name", Text, nullable=False),
    Column("source", Text, nullable=False),
    Column("roster_import_id", PGUUID(as_uuid=True), nullable=True),
    Column("is_active", Boolean, nullable=False, server_default="true"),
    #: 补退选状态 (contract 0.46.0): `normal` (default / unchanged), `added` (补选),
    #: `dropped` (退选). Computed by the roster re-import diff; see
    #: `autograder_b4.roster_status.compute_enrollment_statuses`.
    Column("enrollment_status", Text, nullable=False, server_default="normal"),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("updated_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

#: One published assignment's notification campaign. B3 owns assignments; B4 owns the
#: roster and the mail channel, so B3 hands the facts over once and this row is keyed by
#: `assignment_id` for idempotency. Delivery status lives in the table below it.
assignment_notifications = Table(
    "assignment_notifications",
    metadata,
    Column("notification_id", PGUUID(as_uuid=True), primary_key=True),
    Column("assignment_id", PGUUID(as_uuid=True), nullable=False),
    Column("course_id", PGUUID(as_uuid=True), nullable=False),
    Column("title", Text, nullable=False),
    Column("due_at", TIMESTAMPTZ, nullable=True),
    Column("published_at", TIMESTAMPTZ, nullable=False),
    #: `publication` = the announcement sent when the assignment was published (one per
    #: assignment, enforced by a partial unique index); `reminder` = a teacher's later nudge
    #: to whoever has not submitted yet. They are separate campaigns because each campaign
    #: is the evidence of "I told this audience at this moment" -- merging them would make
    #: the delivery counts of two different messages indistinguishable.
    Column("kind", Text, nullable=False, server_default="publication"),
    #: Teacher free text for a reminder. The fixed prompt is composed by the server and is
    #: never stored here, so no client can omit it.
    Column("note", Text, nullable=True),
    #: `pending` (materialised, nothing attempted yet), `sending`, `completed`, `partial`,
    #: `failed` -- derived from the delivery rows by the sender, never guessed by the caller.
    Column("status", Text, nullable=False, server_default="pending"),
    Column("recipient_total", Integer, nullable=False, server_default="0"),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("updated_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

#: One intended recipient of an assignment notification. The roster fields are snapshots
#: taken when the assignment was published: the row must stay meaningful after the class
#: or enrollment is deleted, and deleting the enrollment must not erase the evidence that
#: a student was in the audience. `reason_code` distinguishes "not delivered" from "sent".
assignment_notification_deliveries = Table(
    "assignment_notification_deliveries",
    metadata,
    Column("delivery_id", PGUUID(as_uuid=True), primary_key=True),
    Column("notification_id", PGUUID(as_uuid=True), nullable=False),
    Column("enrollment_id", PGUUID(as_uuid=True), nullable=True),
    Column("student_number", Text, nullable=False),
    Column("display_name", Text, nullable=False),
    Column("section_id", PGUUID(as_uuid=True), nullable=False),
    Column("class_id", PGUUID(as_uuid=True), nullable=False),
    Column("user_id", PGUUID(as_uuid=True), nullable=True),
    #: pending | sending | sent | failed | skipped_unbound | skipped_no_contact |
    #: skipped_inactive.
    Column("status", Text, nullable=False, server_default="pending"),
    Column("reason_code", Text, nullable=True),
    Column("reason_detail", Text, nullable=True),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("next_attempt_at", TIMESTAMPTZ, nullable=True),
    Column("sent_at", TIMESTAMPTZ, nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("updated_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

audit_records = Table(
    "audit_records",
    metadata,
    Column("audit_id", PGUUID(as_uuid=True), primary_key=True),
    Column("occurred_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("actor_user_id", PGUUID(as_uuid=True), nullable=True),
    Column("actor_roles", ARRAY(Text), nullable=False, server_default="ARRAY[]::text[]"),
    Column("action", Text, nullable=False),
    Column("outcome", Text, nullable=False),
    Column("target_type", Text, nullable=True),
    Column("target_id", PGUUID(as_uuid=True), nullable=True),
    Column("course_id", PGUUID(as_uuid=True), nullable=True),
    Column("section_id", PGUUID(as_uuid=True), nullable=True),
    Column("request_id", Text, nullable=True),
    Column("correlation_id", Text, nullable=True),
    Column("change_digest", Text, nullable=True),
    Column("detail", Text, nullable=True),
)

outbox_events = Table(
    "outbox_events",
    metadata,
    Column("outbox_id", PGUUID(as_uuid=True), primary_key=True),
    Column("event_id", PGUUID(as_uuid=True), nullable=False, unique=True),
    Column("event_type", Text, nullable=False),
    Column("schema_version", Integer, nullable=False),
    Column("occurred_at", TIMESTAMPTZ, nullable=False),
    Column("correlation_id", PGUUID(as_uuid=True), nullable=False),
    Column("causation_id", PGUUID(as_uuid=True), nullable=True),
    Column("producer", Text, nullable=False),
    Column("payload", JSONB, nullable=False),
    Column("published_at", TIMESTAMPTZ, nullable=True),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("last_error", Text, nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

inbox_events = Table(
    "inbox_events",
    metadata,
    Column("inbox_id", PGUUID(as_uuid=True), primary_key=True),
    Column("consumer", Text, nullable=False),
    Column("event_id", PGUUID(as_uuid=True), nullable=False),
    Column("subject", Text, nullable=False),
    Column("received_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    UniqueConstraint("consumer", "event_id", name="uq_inbox_events_consumer_event_id"),
)

dlq_messages = Table(
    "dlq_messages",
    metadata,
    Column("dlq_id", PGUUID(as_uuid=True), primary_key=True),
    Column("original_stream", Text, nullable=False),
    Column("original_consumer", Text, nullable=True),
    Column("original_subject", Text, nullable=False),
    Column("original_sequence", BigInteger, nullable=True),
    Column("event_id", PGUUID(as_uuid=True), nullable=True),
    Column("reason", Text, nullable=False),
    Column("delivery_count", Integer, nullable=False, server_default="0"),
    Column("envelope", JSONB, nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    Column("replayed_at", TIMESTAMPTZ, nullable=True),
    Column("replay_attempts", Integer, nullable=False, server_default="0"),
)

login_attempts = Table(
    "login_attempts",
    metadata,
    Column("attempt_id", PGUUID(as_uuid=True), primary_key=True),
    Column("principal_key", Text, nullable=False),
    Column("client_key", Text, nullable=True),
    Column("succeeded", Boolean, nullable=False),
    Column("occurred_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

#: The version table Alembic owns, declared here so schema-conformance checks know it
#: is expected rather than an unmanaged hand-measured table.
alembic_version = Table(
    "alembic_version_b4",
    metadata,
    Column("version_num", Text, primary_key=True),
)

# ---------------------------------------------------------------------------- registration
#
# Self-service registration has no approval step, so the two things that would otherwise be
# approved by a human are made into data instead: an allowlist (who may register) and a
# verification code (which mailbox belongs to the claim). Neither table can hold a secret
# that would let an attacker act: the allowlist holds public roster fields, and the code
# row holds only a SHA-256 digest plus the intent it was issued for.

registration_allowlist_batches = Table(
    "registration_allowlist_batches",
    metadata,
    Column("batch_id", PGUUID(as_uuid=True), primary_key=True),
    Column("filename", Text, nullable=False),
    Column("content_sha256", Text, nullable=False),
    Column("row_count", Integer, nullable=False),
    Column("uploaded_by", PGUUID(as_uuid=True), nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

registration_allowlist = Table(
    "registration_allowlist",
    metadata,
    Column("entry_id", PGUUID(as_uuid=True), primary_key=True),
    Column("batch_id", PGUUID(as_uuid=True), nullable=False),
    Column("student_number", Text, nullable=False),
    Column("display_name", Text, nullable=False),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
    #: A student may be on the imported class lists of several courses (v0.32.0); the
    #: uniqueness that matters is "once per imported class", not "once globally".
    UniqueConstraint(
        "batch_id",
        "student_number",
        name="uq_registration_allowlist_batch_id_student_number",
    ),
)

registration_codes = Table(
    "registration_codes",
    metadata,
    Column("code_id", PGUUID(as_uuid=True), primary_key=True),
    Column("email", Text, nullable=False),
    Column("username", Text, nullable=False),
    Column("student_number", Text, nullable=False),
    Column("display_name", Text, nullable=False),
    Column("code_hash", Text, nullable=False),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("expires_at", TIMESTAMPTZ, nullable=False),
    Column("consumed_at", TIMESTAMPTZ, nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

password_reset_codes = Table(
    "password_reset_codes",
    metadata,
    Column("code_id", PGUUID(as_uuid=True), primary_key=True),
    Column("user_id", PGUUID(as_uuid=True), nullable=False),
    Column("email", Text, nullable=False),
    Column("code_hash", Text, nullable=False),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("expires_at", TIMESTAMPTZ, nullable=False),
    Column("consumed_at", TIMESTAMPTZ, nullable=True),
    Column("created_at", TIMESTAMPTZ, nullable=False, server_default=func.now()),
)

ALL_TABLES = (
    users,
    courses,
    sections,
    classes,
    roles,
    credentials,
    sessions,
    roster_imports,
    roster_import_files,
    roster_import_rows,
    enrollments,
    assignment_notifications,
    assignment_notification_deliveries,
    audit_records,
    outbox_events,
    inbox_events,
    dlq_messages,
    login_attempts,
    registration_allowlist_batches,
    registration_allowlist,
    registration_codes,
    password_reset_codes,
)
