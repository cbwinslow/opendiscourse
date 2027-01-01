"""Typed SQLAlchemy contracts for ingestion evidence tables."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

ingest_cursor = SQLModel.metadata.tables.get("ingest.cursor")
if ingest_cursor is None:
    ingest_cursor = Table(
        "cursor",
        SQLModel.metadata,
        Column("plan_id", Text, ForeignKey("catalog.plan.plan_id"), primary_key=True),
        Column("cursor", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
        Column(
            "successful_run_id",
            PostgreSQLUUID(as_uuid=True),
            ForeignKey("ingest.run.run_id"),
        ),
        Column(
            "updated_at",
            DateTime(timezone=True),
            nullable=False,
            server_default=text("now()"),
        ),
        schema="ingest",
    )


def cursor_table():
    """Return the Alembic-adopted ingestion plan cursor table."""
    return ingest_cursor


ingest_run = SQLModel.metadata.tables.get("ingest.run")
if ingest_run is None:
    ingest_run = Table(
        "run",
        SQLModel.metadata,
        Column(
            "run_id",
            PostgreSQLUUID(as_uuid=True),
            primary_key=True,
            server_default=text("gen_random_uuid()"),
        ),
        Column("dataset_id", Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False),
        Column("mode", Text, nullable=False),
        Column("status", Text, nullable=False),
        Column(
            "started_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
        ),
        Column("finished_at", DateTime(timezone=True)),
        Column("parameters", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
        Column("record_count", BigInteger, nullable=False, server_default=text("0")),
        Column("error_message", Text),
        Column("code_version", Text),
        CheckConstraint(
            "mode IN ('backfill', 'incremental', 'manual', 'plan')",
            name="run_mode_check",
        ),
        CheckConstraint(
            "status IN ('running', 'succeeded', 'failed', 'partial')",
            name="run_status_check",
        ),
        schema="ingest",
    )


ingest_raw_payload = SQLModel.metadata.tables.get("ingest.raw_payload")
if ingest_raw_payload is None:
    ingest_raw_payload = Table(
        "raw_payload",
        SQLModel.metadata,
        Column(
            "payload_id",
            PostgreSQLUUID(as_uuid=True),
            primary_key=True,
            server_default=text("gen_random_uuid()"),
        ),
        Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
        Column(
            "source_url", Text, nullable=False
        ),
        Column(
            "fetched_at", DateTime(timezone=True), nullable=False, server_default=text("now()")
        ),
        Column("http_status", Integer),
        Column("content_type", Text),
        Column("checksum_sha256", Text, nullable=False),
        Column("payload", JSONB, nullable=False),
        UniqueConstraint("run_id", "checksum_sha256"),
        Index("raw_payload_run_idx", "run_id"),
        schema="ingest",
    )


def run_table():
    """Return the Alembic-adopted ingestion run table."""
    return ingest_run


ingest_run_target = Table(
    "run_target",
    SQLModel.metadata,
    Column(
        "run_target_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("target", Text, nullable=False),
    Column("coverage_key", Text, nullable=False, server_default=text("''")),
    Column("status", Text, nullable=False),
    Column("rows_inserted", BigInteger, nullable=False, server_default=text("0")),
    Column("rows_updated", BigInteger, nullable=False, server_default=text("0")),
    Column("rows_skipped", BigInteger, nullable=False, server_default=text("0")),
    # The original three counters describe writes.  Archive loads also need to
    # prove what was observed in the publisher member, including rows which
    # were already present on a resumable retry.
    Column("rows_parsed", BigInteger, nullable=False, server_default=text("0")),
    Column("rows_existing", BigInteger, nullable=False, server_default=text("0")),
    Column("rows_rejected", BigInteger, nullable=False, server_default=text("0")),
    Column("recorded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("status IN ('succeeded', 'partial', 'failed')", name="run_target_status_check"),
    CheckConstraint(
        "rows_inserted >= 0 AND rows_updated >= 0 AND rows_skipped >= 0 "
        "AND rows_parsed >= 0 AND rows_existing >= 0 AND rows_rejected >= 0",
        name="run_target_rows_check",
    ),
    UniqueConstraint("run_id", "target", "coverage_key", name="run_target_run_key_unique"),
    Index("run_target_lookup_idx", "target", "coverage_key"),
    schema="ingest",
)


def run_target_table():
    """Return the per-run, per-target ledger of what each ingest run wrote."""
    return ingest_run_target


def raw_payload_table():
    """Return the Alembic-adopted immutable raw-provider payload table."""
    return ingest_raw_payload


ingest_resume_cursor = Table(
    "resume_cursor",
    SQLModel.metadata,
    Column("dataset_id", Text, ForeignKey("catalog.dataset.dataset_id"), primary_key=True),
    Column("cursor_key", Text, primary_key=True),
    Column("cursor", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("last_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id")),
    Column("state", Text, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint(
        "state IN ('running', 'paused', 'complete')", name="resume_cursor_state_check"
    ),
    schema="ingest",
)


ingest_identity_exception = Table(
    "identity_exception",
    SQLModel.metadata,
    Column("identity_exception_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("dataset_id", Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("congress", Integer, nullable=False),
    Column("kind", Text, nullable=False),
    Column("namespace", Text, nullable=False),
    Column("external_id", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("reference_count", Integer, nullable=False, server_default=text("1")),
    Column("first_seen_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("last_seen_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("kind IN ('voter')", name="identity_exception_kind_check"),
    CheckConstraint(
        "reference_count > 0", name="identity_exception_reference_count_check"
    ),
    UniqueConstraint("run_id", "kind", "namespace", "external_id", "reason"),
    Index("identity_exception_lookup_idx", "congress", "namespace", "external_id"),
    schema="ingest",
)


ingest_identity_conflict = Table(
    "identity_conflict",
    SQLModel.metadata,
    Column("identity_conflict_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("dataset_id", Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id")),
    Column("kind", Text, nullable=False),
    Column("subject", Text, nullable=False),
    Column("person_ids", ARRAY(PostgreSQLUUID(as_uuid=True)), nullable=False),
    Column("identifiers", JSONB, nullable=False),
    Column("seen_count", Integer, nullable=False, server_default=text("1")),
    Column("first_seen_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("last_seen_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("resolved_at", DateTime(timezone=True)),
    Column("resolution", Text),
    CheckConstraint(
        "kind IN ('multiple_owners', 'bioguide_mismatch')", name="identity_conflict_kind_check"
    ),
    UniqueConstraint("dataset_id", "kind", "subject", "person_ids", name="identity_conflict_key"),
    schema="ingest",
)

ingest_person_merge = Table(
    "person_merge",
    SQLModel.metadata,
    Column("person_merge_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("exception_id", Text, nullable=False, unique=True),
    Column("survivor_person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id"), nullable=False),
    Column("duplicate_person_id", PostgreSQLUUID(as_uuid=True), nullable=False),
    Column("counts", JSONB, nullable=False),
    Column(
        "duplicate_record",
        JSONB,
        comment="The joined record as it was: its core.person row, its identifiers, and the name assertions that gave way to those of the kept record.",
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id")),
    Column("merged_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    schema="ingest",
)

ingest_person_merge_vote = Table(
    "person_merge_vote",
    SQLModel.metadata,
    Column("person_merge_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.person_merge.person_merge_id"), primary_key=True),
    Column("roll_call_id", PostgreSQLUUID(as_uuid=True), primary_key=True),
    Column("vote", JSONB, nullable=False),
    schema="ingest",
)


def resume_cursor_table():
    """Return Alembic-adopted OpenStates resume checkpoints."""
    return ingest_resume_cursor


def identity_exception_table():
    """Return Alembic-adopted unresolved identity exceptions."""
    return ingest_identity_exception


ingest_run_event = Table(
    "run_event",
    SQLModel.metadata,
    Column("event_id", BigInteger, Identity(always=False), primary_key=True),
    Column(
        "run_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.run.run_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("level", Text, nullable=False),
    Column("event", Text, nullable=False),
    Column("message", Text, nullable=False, server_default=text("''")),
    Column("fields", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint("level IN ('debug', 'info', 'warning', 'error')", name="run_event_level_check"),
    Index("run_event_run_idx", "run_id", "event_id"),
    Index("run_event_at_idx", "at"),
    schema="ingest",
)


def run_event_table():
    """Return the per-run telemetry event table."""
    return ingest_run_event


ingest_command_run = Table(
    "command_run",
    SQLModel.metadata,
    Column("command_id", Text, primary_key=True),
    Column("command", Text, nullable=False),
    Column("argv", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True), nullable=False),
    Column("seconds", Numeric(12, 3), nullable=False),
    Column("exit_code", Integer, nullable=False),
    Column("error", Text),
    Column("os", Text),
    Column("python", Text),
    Column(
        "code_version",
        Text,
        comment="Git commit of the checkout that ran the command (+edited when files had local changes), or the package version.",
    ),
    Index("command_run_started_idx", text("started_at DESC")),
    Index("command_run_command_idx", "command", text("started_at DESC")),
    schema="ingest",
)

ingest_data_check = Table(
    "data_check",
    SQLModel.metadata,
    Column("data_check_id", BigInteger, Identity(always=False), primary_key=True),
    Column("check_id", Text, nullable=False),
    Column("dataset_id", Text, nullable=False),
    Column("severity", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("problem_count", Integer, nullable=False, server_default=text("0")),
    Column("problems", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("seconds", Numeric(12, 3), nullable=False),
    Column("checked_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("command_id", Text),
    CheckConstraint("severity IN ('error', 'warning')", name="data_check_severity_check"),
    CheckConstraint("status IN ('pass', 'fail', 'could_not_run', 'not_loaded')", name="data_check_status_check"),
    Index("data_check_latest_idx", "check_id", text("checked_at DESC")),
    schema="ingest",
)

ingest_span = Table(
    "span",
    SQLModel.metadata,
    Column("span_id", BigInteger, Identity(always=False), primary_key=True),
    Column(
        "command_id",
        Text,
        ForeignKey("ingest.command_run.command_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("seq", Integer, nullable=False),
    Column("parent_seq", Integer),
    Column("kind", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("seconds", Numeric(12, 3), nullable=False),
    Column("status", Text, nullable=False),
    Column("run_id", PostgreSQLUUID(as_uuid=True)),
    Column("fields", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint("status IN ('ok', 'error')", name="span_status_check"),
    Index("span_command_idx", "command_id", "seq"),
    Index("span_slow_idx", "kind", text("seconds DESC")),
    schema="ingest",
)
