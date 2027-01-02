"""Typed SQLAlchemy contracts for canonical core and fact tables."""

from __future__ import annotations

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, REAL
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

core_geography = Table(
    "geography",
    SQLModel.metadata,
    Column("geography_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("geography_type", Text, nullable=False),
    Column("geoid", Text, nullable=False),
    Column("name", Text),
    Column("parent_geoid", Text),
    Column("state_fips", Text),
    Column("county_fips", Text),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    # The assertion that won; `name` and this pointer are written only by the resolver.
    Column(
        "name_source_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography_name_source.geography_name_source_id", name="geography_name_source_fk", use_alter=True),
    ),
    UniqueConstraint("geography_type", "geoid"),
    Index("geography_name_source_pointer_idx", "name_source_id", postgresql_where=text("name_source_id IS NOT NULL")),
    schema="core",
)


housing_archive_release_table = Table(
    "housing_archive_release",
    SQLModel.metadata,
    Column("housing_archive_release_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("dataset_id", Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False),
    Column("product", Text, nullable=False),
    Column("period", Text, nullable=False),
    Column("component", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    UniqueConstraint("dataset_id", "product", "period", "component", "source_artifact_id"),
    CheckConstraint("status IN ('standard', 'nonstandard', 'gap')", name="housing_archive_release_status_check"),
    schema="core",
    comment="Empty on purpose: releases of the housing survey archive. Filled only by the older archive loader (ingestion/acs_archive.py), which is run by hand. The Census survey records themselves are in fact.acs_pums_person, fact.acs_pums_housing and fact.ahs_record.",
)


housing_microdata_projection_table = Table(
    "housing_microdata_projection",
    SQLModel.metadata,
    Column("artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), primary_key=True),
    Column("source_member", Text, primary_key=True),
    Column("source_ordinal", BigInteger, primary_key=True),
    Column("product", Text, nullable=False),
    Column("period", Text, nullable=False),
    Column("component", Text, nullable=False),
    Column("record_type", Text, nullable=False),
    Column("puma", Text),
    Column("weight", Float),
    Column("age", Integer),
    Column("sex", Text),
    Column("race", Text),
    Column("ethnicity", Text),
    Column("income", Numeric),
    Column("poverty_ratio", Numeric),
    Column("education", Text),
    Column("employment_status", Text),
    Column("tenure", Text),
    Column("rent", Numeric),
    Column("gross_rent", Numeric),
    Column("property_value", Numeric),
    Column("year_built", Integer),
    CheckConstraint("record_type IN ('housing', 'person', 'unit')", name="housing_projection_record_type_check"),
    schema="core",
    comment="Empty on purpose: a short selection of housing survey columns. Filled only by the older archive loader (ingestion/acs_archive.py), which is run by hand. The Census survey records themselves are in fact.acs_pums_person, fact.acs_pums_housing and fact.ahs_record.",
)


fact_measurement = Table(
    "measurement",
    SQLModel.metadata,
    Column("measurement_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("dataset_id", Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False),
    Column("field_id", Text, nullable=False),
    Column("geography_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.geography.geography_id")),
    Column("period_start", Date, nullable=False),
    Column("period_end", Date),
    Column("vintage_date", Date),
    Column("value_numeric", Numeric),
    Column("value_text", Text),
    Column("unit", Text),
    Column("margin_of_error", Numeric),
    Column("flags", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("source_payload_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.raw_payload.payload_id"), nullable=False),
    UniqueConstraint(
        "dataset_id", "field_id", "geography_id", "period_start", "period_end", "vintage_date",
        postgresql_nulls_not_distinct=True,
    ),
    Index("measurement_lookup_idx", "dataset_id", "field_id", "period_start"),
    schema="fact",
)


def geography_table():
    """Return the Alembic-adopted canonical geography table."""
    return core_geography


def measurement_table():
    """Return the Alembic-adopted canonical measurement table."""
    return fact_measurement


core_geography_boundary = Table(
    "geography_boundary",
    SQLModel.metadata,
    Column("boundary_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("geography_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.geography.geography_id"), nullable=False),
    Column("boundary_vintage", Integer, nullable=False),
    Column("valid_from", Date),
    Column("valid_to", Date),
    Column("geom", Geometry("GEOMETRY", srid=4326, spatial_index=False), nullable=False),
    Column("source_payload_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.raw_payload.payload_id")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    UniqueConstraint("geography_id", "boundary_vintage"),
    CheckConstraint(
        "source_artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="geography_boundary_check",
    ),
    Index("geography_boundary_geom_idx", "geom", postgresql_using="gist"),
    schema="core",
)


def geography_boundary_table():
    """Return the Alembic-adopted canonical PostGIS boundary table."""
    return core_geography_boundary


core_division_boundary = Table(
    "division_boundary",
    SQLModel.metadata,
    Column("division_boundary_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("division_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.division.division_id"), nullable=False),
    Column("boundary_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.geography_boundary.boundary_id"), nullable=False),
    Column("valid_from", Date),
    Column("valid_to", Date),
    Column("congress", Integer),
    Column("legislative_year", Integer),
    Column("relationship_kind", Text, nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    UniqueConstraint("division_id", "boundary_id", name="division_boundary_pair_key"),
    CheckConstraint(
        "valid_to IS NULL OR valid_from IS NULL OR valid_from < valid_to",
        name="division_boundary_validity_check",
    ),
    Index("division_boundary_division_validity_idx", "division_id", "valid_from", "valid_to"),
    Index("division_boundary_boundary_idx", "boundary_id"),
    Index("division_boundary_congress_idx", "congress", postgresql_where=text("congress IS NOT NULL")),
    schema="core",
)


def division_boundary_table():
    """Return the Alembic-adopted division-to-boundary link table (ADR-0006)."""
    return core_division_boundary


CROSSWALK_WEIGHT_TYPES = (
    "none",
    "assignment",
    "population",
    "housing_unit",
    "household",
    "employment",
    "area",
    "address_ratio",
)

core_geography_crosswalk = Table(
    "geography_crosswalk",
    SQLModel.metadata,
    Column("geography_crosswalk_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("from_geography_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.geography.geography_id"), nullable=False),
    Column("to_geography_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.geography.geography_id"), nullable=False),
    Column("from_vintage", Integer, nullable=False),
    Column("to_vintage", Integer, nullable=False),
    Column("method", Text, nullable=False),
    Column("weight_type", Text, nullable=False),
    Column("weight", Float),
    Column("numerator", Float),
    Column("denominator", Float),
    Column("coverage_ratio", Float),
    Column("quality_flag", Text),
    Column("valid_from", Date),
    Column("valid_to", Date),
    Column("source_dataset_id", Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("source_ordinal", BigInteger),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint(
        "weight_type IN ('none','assignment','population','housing_unit','household','employment','area','address_ratio')",
        name="geography_crosswalk_weight_type_check",
    ),
    CheckConstraint(
        "(weight_type = 'none' AND weight IS NULL) OR (weight_type <> 'none' AND weight IS NOT NULL)",
        name="geography_crosswalk_weight_presence_check",
    ),
    CheckConstraint("weight IS NULL OR (weight >= 0 AND weight <= 1)", name="geography_crosswalk_weight_range_check"),
    CheckConstraint(
        "coverage_ratio IS NULL OR (coverage_ratio >= 0 AND coverage_ratio <= 1)",
        name="geography_crosswalk_coverage_ratio_range_check",
    ),
    CheckConstraint(
        "valid_to IS NULL OR valid_from IS NULL OR valid_from < valid_to",
        name="geography_crosswalk_validity_check",
    ),
    UniqueConstraint(
        "from_geography_id",
        "to_geography_id",
        "from_vintage",
        "to_vintage",
        "method",
        "weight_type",
        "source_artifact_id",
        "source_ordinal",
        name="geography_crosswalk_source_key",
        postgresql_nulls_not_distinct=True,
    ),
    Index("geography_crosswalk_from_idx", "from_geography_id", "from_vintage"),
    Index("geography_crosswalk_to_idx", "to_geography_id", "to_vintage"),
    schema="core",
)


def geography_crosswalk_table():
    """Return the Alembic-adopted cross-geography relationship/weight table (ADR-0006)."""
    return core_geography_crosswalk


core_jurisdiction = Table(
    "jurisdiction",
    SQLModel.metadata,
    Column("jurisdiction_id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("classification", Text, nullable=False),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    schema="core",
)


core_legislative_session = Table(
    "legislative_session",
    SQLModel.metadata,
    Column("legislative_session_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("jurisdiction_id", Text, ForeignKey("core.jurisdiction.jurisdiction_id"), nullable=False),
    Column("identifier", Text, nullable=False),
    Column("name", Text),
    Column("classification", Text),
    Column("starts_on", Date),
    Column("ends_on", Date),
    Column("active", Boolean),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("source_payload_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.raw_payload.payload_id")),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    UniqueConstraint("jurisdiction_id", "identifier"),
    CheckConstraint(
        "source_artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="legislative_session_check",
    ),
    schema="core",
)


def jurisdiction_table():
    """Return the Alembic-adopted canonical jurisdiction table."""
    return core_jurisdiction


def legislative_session_table():
    """Return the Alembic-adopted canonical legislative-session table."""
    return core_legislative_session


core_bill = Table(
    "bill",
    SQLModel.metadata,
    Column("bill_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("jurisdiction", Text, nullable=False),
    Column("legislative_session", Text, nullable=False),
    Column("bill_type", Text, nullable=False),
    Column("bill_number", Text, nullable=False),
    Column("title", Text),
    Column("introduced_date", Date),
    Column("latest_action_date", Date),
    Column("latest_action", Text),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("legislative_session_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.legislative_session.legislative_session_id")),
    Column("ocd_id", Text),
    UniqueConstraint("jurisdiction", "legislative_session", "bill_type", "bill_number"),
    Index("bill_ocd_id_idx", "ocd_id", unique=True, postgresql_where=text("ocd_id IS NOT NULL")),
    schema="core",
)


core_bill_identifier = Table(
    "bill_identifier",
    SQLModel.metadata,
    Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id"), nullable=False),
    Column("namespace", Text, primary_key=True),
    Column("external_id", Text, primary_key=True),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("source_payload_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.raw_payload.payload_id")),
    Column("source_url", Text),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint(
        "source_artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="bill_identifier_check",
    ),
    Index("bill_identifier_bill_idx", "bill_id"),
    schema="core",
)


def bill_table():
    """Return the Alembic-adopted canonical bill table."""
    return core_bill


def bill_identifier_table():
    """Return the Alembic-adopted bill-identifier provenance table."""
    return core_bill_identifier


core_person_identifier = Table(
    "person_identifier",
    SQLModel.metadata,
    Column("person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id"), nullable=False),
    Column("namespace", Text, primary_key=True),
    Column("external_id", Text, primary_key=True),
    Column("valid_from", Date),
    Column("valid_to", Date),
    # Nullable: identifiers seeded before evidence was recorded stay NULL.
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id")),
    Index("person_identifier_source_artifact_idx", "source_artifact_id"),
    schema="core",
)


core_person = Table(
    "person",
    SQLModel.metadata,
    Column("person_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("full_name", Text, nullable=False),
    Column("given_name", Text),
    Column("family_name", Text),
    Column("birthday", Date),
    Column("gender", Text),
    CheckConstraint("gender IS NULL OR btrim(gender) <> ''", name="person_gender_check"),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    # The assertion that won; the three name columns and this pointer are written only by the resolver.
    Column(
        "name_source_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.person_name_source.person_name_source_id", name="person_name_source_fk", use_alter=True),
    ),
    Index("person_name_source_pointer_idx", "name_source_id", postgresql_where=text("name_source_id IS NOT NULL")),
    schema="core",
)


# Vintages are ordered as text by the resolver, so only zero-padded ISO forms are allowed.
_VINTAGE_CHECK = "source_vintage ~ '^[0-9]{4}(-[0-9]{2}(-[0-9]{2})?)?$'"


def _evidence_columns() -> list[Column]:
    """Columns every name assertion carries: dataset, vintage, artifact OR payload, and run."""
    return [
        Column("dataset_id", Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False),
        Column("source_vintage", Text, nullable=False),
        Column("artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
        Column("payload_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.raw_payload.payload_id")),
        Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
        Column("updated_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    ]


core_person_name_source = Table(
    "person_name_source",
    SQLModel.metadata,
    Column("person_name_source_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id", ondelete="CASCADE"), nullable=False),
    Column("name_kind", Text, nullable=False),
    Column("full_name", Text, nullable=False),
    Column("given_name", Text),
    Column("family_name", Text),
    *_evidence_columns(),
    CheckConstraint(
        "name_kind IN ('official', 'common', 'roster', 'voteview', 'middle', 'suffix', 'nickname', 'former')",
        name="person_name_source_kind_check",
    ),
    CheckConstraint("artifact_id IS NOT NULL OR payload_id IS NOT NULL", name="person_name_source_evidence"),
    CheckConstraint("btrim(full_name) <> ''", name="person_name_source_name_check"),
    CheckConstraint(_VINTAGE_CHECK, name="person_name_source_vintage_check"),
    UniqueConstraint(
        "person_id", "name_kind", "dataset_id", "source_vintage",
        name="person_name_source_key", postgresql_nulls_not_distinct=True,
    ),
    Index("person_name_source_dataset_idx", "dataset_id"),
    schema="core",
)


core_geography_name_source = Table(
    "geography_name_source",
    SQLModel.metadata,
    Column("geography_name_source_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("geography_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.geography.geography_id", ondelete="CASCADE"), nullable=False),
    Column("name_kind", Text, nullable=False),
    Column("name", Text, nullable=False),
    *_evidence_columns(),
    CheckConstraint("name_kind IN ('short', 'full')", name="geography_name_source_kind_check"),
    CheckConstraint("artifact_id IS NOT NULL OR payload_id IS NOT NULL", name="geography_name_source_evidence"),
    CheckConstraint("btrim(name) <> ''", name="geography_name_source_name_check"),
    CheckConstraint(_VINTAGE_CHECK, name="geography_name_source_vintage_check"),
    UniqueConstraint(
        "geography_id", "name_kind", "dataset_id", "source_vintage",
        name="geography_name_source_key", postgresql_nulls_not_distinct=True,
    ),
    Index("geography_name_source_dataset_idx", "dataset_id"),
    schema="core",
)


core_bill_action = Table(
    "bill_action",
    SQLModel.metadata,
    Column("bill_action_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id"), nullable=False),
    Column("action_date", DateTime(timezone=True)),
    Column("description", Text, nullable=False),
    Column("classification", ARRAY(Text)),
    Column("source_payload_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.raw_payload.payload_id")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("source_member", Text),
    Column("source_ordinal", Integer),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint(
        "source_artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="bill_action_source_evidence",
    ),
    Index(
        "bill_action_source_member_idx",
        "bill_id",
        "source_artifact_id",
        "source_member",
        "source_ordinal",
        unique=True,
        postgresql_where=text("source_artifact_id IS NOT NULL"),
    ),
    schema="core",
)


core_bill_sponsorship = Table(
    "bill_sponsorship",
    SQLModel.metadata,
    Column("bill_sponsorship_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id"), nullable=False),
    Column("person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id")),
    Column("member_namespace", Text, nullable=False, server_default=text("'bioguide'")),
    Column("member_external_id", Text, nullable=False),
    Column("role", Text, nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("source_payload_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.raw_payload.payload_id")),
    Column("source_member", Text),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint(
        "role IN ('sponsor', 'cosponsor')", name="bill_sponsorship_role_check"
    ),
    CheckConstraint(
        "source_artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="bill_sponsorship_check",
    ),
    UniqueConstraint(
        "bill_id",
        "member_namespace",
        "member_external_id",
        "role",
        "source_artifact_id",
        "source_member",
        postgresql_nulls_not_distinct=True,
    ),
    Index("bill_sponsorship_person_idx", "person_id"),
    Index("bill_sponsorship_sponsor_idx", "person_id", "bill_id", postgresql_where=text("role = 'sponsor'")),
    schema="core",
)


core_bill_committee = Table(
    "bill_committee",
    SQLModel.metadata,
    Column("bill_committee_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id"), nullable=False),
    Column("namespace", Text, nullable=False, server_default=text("'congress.gov.committee'")),
    Column("external_id", Text, nullable=False),
    Column("name", Text),
    Column("chamber", Text),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("source_payload_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.raw_payload.payload_id")),
    Column("source_member", Text),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint(
        "source_artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="bill_committee_check",
    ),
    UniqueConstraint(
        "bill_id",
        "namespace",
        "external_id",
        "source_artifact_id",
        "source_member",
        postgresql_nulls_not_distinct=True,
    ),
    schema="core",
)


core_bill_subject = Table(
    "bill_subject",
    SQLModel.metadata,
    Column("bill_subject_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id"), nullable=False),
    Column("namespace", Text, nullable=False, server_default=text("'congress.gov.subject'")),
    Column("external_id", Text, nullable=False),
    Column("label", Text, nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("source_payload_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.raw_payload.payload_id")),
    Column("source_member", Text),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint(
        "source_artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="bill_subject_check",
    ),
    UniqueConstraint(
        "bill_id",
        "namespace",
        "external_id",
        "source_artifact_id",
        "source_member",
        postgresql_nulls_not_distinct=True,
    ),
    schema="core",
)


core_document = Table(
    "document",
    SQLModel.metadata,
    Column("document_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("document_type", Text, nullable=False),
    Column("source_key", Text, nullable=False),
    Column("title", Text),
    Column("published_at", DateTime(timezone=True)),
    Column("language", Text, nullable=False, server_default=text("'en'")),
    Column("canonical_url", Text),
    Column("checksum_sha256", Text),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("source_payload_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.raw_payload.payload_id")),
    Column("artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    # Version identity for GovInfo BILLS text (Story 11.3). Nullable so BILLSTATUS link rows stay valid.
    Column("version_code", Text),
    Column("congress", Integer),
    Column("session", Integer),
    Column("bill_type", Text),
    Column("bill_number", Text),
    Column("source_member", Text),
    UniqueConstraint("document_type", "source_key"),
    CheckConstraint(
        "artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="document_check",
    ),
    Index(
        "document_bill_version_idx",
        "congress",
        "bill_type",
        "bill_number",
        "version_code",
        postgresql_where=text("version_code IS NOT NULL"),
    ),
    schema="core",
)


core_bill_document = Table(
    "bill_document",
    SQLModel.metadata,
    Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id"), primary_key=True),
    Column("document_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.document.document_id"), primary_key=True),
    Column("relation", Text, primary_key=True, server_default=text("'text'")),
    Index("bill_document_document_idx", "document_id"),
    schema="core",
)


def _bill_source_columns() -> list[Column]:
    """Evidence columns shared by the tables promoted out of a BILLSTATUS file (Story 9.5b)."""
    return [
        Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id"), nullable=False),
        Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
        Column("source_member", Text, nullable=False),
        Column("source_ordinal", Integer, nullable=False),
    ]


core_bill_source_record = Table(
    "bill_source_record",
    SQLModel.metadata,
    Column("bill_source_record_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id"), nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("source_member", Text, nullable=False),
    Column("record", JSONB, nullable=False),
    Column("record_sha256", Text, nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    UniqueConstraint("source_artifact_id", "source_member"),
    Index("bill_source_record_bill_idx", "bill_id"),
    schema="core",
)


core_bill_summary = Table(
    "bill_summary",
    SQLModel.metadata,
    Column("bill_summary_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    *_bill_source_columns(),
    Column("version_code", Text),
    Column("action_date", Date),
    Column("action_description", Text),
    Column("update_date", DateTime(timezone=True)),
    Column("text", Text),
    UniqueConstraint("bill_id", "source_artifact_id", "source_member", "source_ordinal"),
    schema="core",
)


core_bill_law = Table(
    "bill_law",
    SQLModel.metadata,
    Column("bill_law_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    *_bill_source_columns(),
    Column("law_type", Text),
    Column("law_number", Text, nullable=False),
    UniqueConstraint("bill_id", "source_artifact_id", "source_member", "source_ordinal"),
    Index("bill_law_number_idx", "law_number"),
    schema="core",
)


core_bill_related_bill = Table(
    "bill_related_bill",
    SQLModel.metadata,
    Column("bill_related_bill_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    *_bill_source_columns(),
    Column("related_congress", Integer, nullable=False),
    Column("related_bill_type", Text, nullable=False),
    Column("related_bill_number", Text, nullable=False),
    Column("title", Text),
    Column("latest_action_date", Date),
    Column("latest_action_text", Text),
    Column("relationships", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    UniqueConstraint("bill_id", "source_artifact_id", "source_member", "source_ordinal"),
    Index("bill_related_bill_target_idx", "related_congress", "related_bill_type", "related_bill_number"),
    schema="core",
)


core_bill_amendment = Table(
    "bill_amendment",
    SQLModel.metadata,
    Column("bill_amendment_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    # An amendment changes a bill or, in the Senate, a treaty (core.treaty, by number: treaties load separately).
    Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id")),
    *_bill_source_columns()[1:],
    Column("amendment_congress", Integer, nullable=False),
    Column("amendment_type", Text, nullable=False),
    Column("amendment_number", Text, nullable=False),
    Column("chamber", Text),
    Column("purpose", Text),
    Column("description", Text),
    Column("submitted_at", DateTime(timezone=True)),
    Column("proposed_at", DateTime(timezone=True)),
    Column("update_date", DateTime(timezone=True)),
    Column("latest_action_date", Date),
    Column("latest_action_text", Text),
    Column("sponsor_bioguide_id", Text),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("treaty_congress", Integer),
    Column("treaty_number", Integer),
    CheckConstraint("bill_id IS NOT NULL OR (treaty_congress IS NOT NULL AND treaty_number IS NOT NULL) OR metadata ? 'names_no_bill'", name="bill_amendment_changes_something"),
    UniqueConstraint("bill_id", "source_artifact_id", "source_member", "source_ordinal"),
    Index("bill_amendment_identity_idx", "amendment_congress", "amendment_type", "amendment_number"),
    Index("bill_amendment_sponsor_idx", "sponsor_bioguide_id"),
    schema="core",
)


core_bill_cbo_cost_estimate = Table(
    "bill_cbo_cost_estimate",
    SQLModel.metadata,
    Column("bill_cbo_cost_estimate_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    *_bill_source_columns(),
    Column("published_at", DateTime(timezone=True)),
    Column("title", Text),
    Column("source_url", Text),
    Column("description", Text),
    UniqueConstraint("bill_id", "source_artifact_id", "source_member", "source_ordinal"),
    Index("bill_cbo_cost_estimate_published_at_idx", "published_at"),
    schema="core",
)


def person_identifier_table():
    """Return the Alembic-adopted canonical person-identifier table."""
    return core_person_identifier


def person_table():
    """Return the Alembic-adopted canonical people table."""
    return core_person


def person_name_source_table():
    """Return the per-source person name assertions the resolver chooses from."""
    return core_person_name_source


def geography_name_source_table():
    """Return the per-source geography name assertions the resolver chooses from."""
    return core_geography_name_source


def bill_action_table():
    """Return the Alembic-adopted canonical bill-action table."""
    return core_bill_action


def bill_sponsorship_table():
    """Return the Alembic-adopted canonical bill-sponsorship table."""
    return core_bill_sponsorship


def bill_committee_table():
    """Return the Alembic-adopted canonical bill-committee table."""
    return core_bill_committee


def bill_subject_table():
    """Return the Alembic-adopted canonical bill-subject table."""
    return core_bill_subject


def document_table():
    """Return the Alembic-adopted canonical document table."""
    return core_document


def bill_document_table():
    """Return the Alembic-adopted canonical bill-document table."""
    return core_bill_document


core_bill_text_source_record = Table(
    "bill_text_source_record",
    SQLModel.metadata,
    Column(
        "bill_text_source_record_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id")),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("source_member", Text, nullable=False),
    Column("congress", Integer, nullable=False),
    Column("session", Integer, nullable=False),
    Column("bill_type", Text, nullable=False),
    Column("bill_number", Text, nullable=False),
    Column("version_code", Text, nullable=False),
    Column("record", JSONB, nullable=False),
    Column("record_sha256", Text, nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    UniqueConstraint("source_artifact_id", "source_member"),
    Index("bill_text_source_record_bill_idx", "bill_id"),
    Index(
        "bill_text_source_record_identity_idx",
        "congress",
        "session",
        "bill_type",
        "bill_number",
        "version_code",
        unique=True,
    ),
    schema="core",
)


def bill_text_source_record_table():
    """Return the lossless GovInfo BILLS version record table."""
    return core_bill_text_source_record


core_organization = Table(
    "organization",
    SQLModel.metadata,
    Column("organization_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("organization_type", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("jurisdiction_geoid", Text),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    schema="core",
)


core_organization_identifier = Table(
    "organization_identifier",
    SQLModel.metadata,
    Column(
        "organization_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.organization.organization_id"),
        nullable=False,
    ),
    Column("namespace", Text, primary_key=True),
    Column("external_id", Text, primary_key=True),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    schema="core",
)


core_division = Table(
    "division",
    SQLModel.metadata,
    Column(
        "division_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("ocd_division_id", Text),
    Column("label", Text, nullable=False),
    Column("classification", Text, nullable=False),
    Column("valid_from", Date),
    Column("valid_to", Date),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
    ),
    Column(
        "source_payload_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.raw_payload.payload_id"),
    ),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint(
        "source_artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="division_check",
    ),
    Index(
        "division_ocd_division_id_idx",
        "ocd_division_id",
        unique=True,
        postgresql_where=text("ocd_division_id IS NOT NULL"),
    ),
    schema="core",
)


core_post = Table(
    "post",
    SQLModel.metadata,
    Column(
        "post_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column(
        "organization_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.organization.organization_id"),
        nullable=False,
    ),
    Column(
        "division_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.division.division_id"),
    ),
    Column("ocd_id", Text),
    Column("label", Text, nullable=False),
    Column("role", Text),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
    ),
    Column(
        "source_payload_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.raw_payload.payload_id"),
    ),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint(
        "source_artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="post_check",
    ),
    UniqueConstraint("post_id", "organization_id", name="post_id_organization_id_key"),
    Index("post_organization_idx", "organization_id"),
    Index("post_division_idx", "division_id"),
    Index("post_organization_division_label_key", "organization_id", "division_id", "label", unique=True),
    Index(
        "post_ocd_id_idx",
        "ocd_id",
        unique=True,
        postgresql_where=text("ocd_id IS NOT NULL"),
    ),
    schema="core",
)


core_membership = Table(
    "membership",
    SQLModel.metadata,
    Column(
        "membership_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column(
        "person_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.person.person_id"),
        nullable=False,
    ),
    Column(
        "organization_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.organization.organization_id"),
        nullable=False,
    ),
    Column(
        "post_id",
        PostgreSQLUUID(as_uuid=True),
    ),
    Column(
        "legislative_session_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.legislative_session.legislative_session_id"),
    ),
    Column("role", Text, nullable=False),
    Column("start_date", Date),
    Column("end_date", Date),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
    ),
    Column(
        "source_payload_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.raw_payload.payload_id"),
    ),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    # Washington office printed on this term. Empty when the file has none.
    Column("office", Text),
    Column("address", Text),
    Column("phone", Text),
    Column("fax", Text),
    Column("contact_form", Text),
    Column("url", Text),
    Column("rss_url", Text),
    CheckConstraint(
        "source_artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="membership_check",
    ),
    ForeignKeyConstraint(
        ["post_id", "organization_id"],
        ["core.post.post_id", "core.post.organization_id"],
        name="membership_post_organization_fkey",
    ),
    Index("membership_person_idx", "person_id"),
    Index(
        "membership_term_key",
        "person_id",
        "organization_id",
        "role",
        "start_date",
        unique=True,
        postgresql_where=text("source_artifact_id IS NOT NULL"),
    ),
    Index("membership_organization_idx", "organization_id"),
    Index("membership_post_idx", "post_id"),
    schema="core",
)


core_roll_call = Table(
    "roll_call",
    SQLModel.metadata,
    Column("roll_call_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("jurisdiction", Text, nullable=False),
    Column("legislative_session", Text, nullable=False),
    Column("chamber", Text),
    Column("external_id", Text, nullable=False),
    Column("occurred_at", DateTime(timezone=True)),
    Column("question", Text),
    Column("result", Text),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("bill_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.bill.bill_id")),
    Column("legislative_session_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.legislative_session.legislative_session_id")),
    Column("organization_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.organization.organization_id")),
    Column("ocd_id", Text),
    # From the House Clerk's official XML (Story 11.1); null on rows only OpenStates has described.
    Column("roll_number", Integer),
    Column("roll_year", Integer),
    Column("congress_session", Text),
    Column("legislative_number", Text),
    Column("vote_type", Text),
    Column("vote_result", Text),
    Column("majority_party", Text),
    Column("vote_description", Text),
    Column("amendment_number", Text),
    Column("amendment_author", Text),
    Column("action_date", Date),
    Column("action_time_etz", Text),
    Column("yea_total", Integer),
    Column("nay_total", Integer),
    Column("present_total", Integer),
    Column("not_voting_total", Integer),
    # From the Senate's official XML (Story 11.2); null on House and OpenStates-only rows.
    Column("vote_question_text", Text),
    Column("vote_document_text", Text),
    Column("vote_result_text", Text),
    Column("vote_title", Text),
    Column("majority_requirement", Text),
    Column("modified_at", DateTime(timezone=True)),
    Column("document_congress", Integer),
    Column("document_type", Text),
    Column("document_number", Text),
    Column("document_name", Text),
    Column("document_title", Text),
    Column("document_short_title", Text),
    Column("amendment_to_amendment_number", Text),
    Column("amendment_to_amendment_to_amendment_number", Text),
    Column("amendment_to_document_number", Text),
    Column("amendment_to_document_short_title", Text),
    Column("amendment_purpose", Text),
    Column("tie_breaker_by", Text),
    Column("tie_breaker_vote", Text),
    Column("vote_kind", Text),
    Column("vote_kind_version", Text),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    CheckConstraint(
        "vote_kind IS NULL OR vote_kind IN ('passage', 'amendment', 'procedural', 'nomination', 'treaty', 'election', 'other')",
        name="roll_call_vote_kind_check",
    ),
    UniqueConstraint("jurisdiction", "legislative_session", "external_id"),
    Index("roll_call_ocd_id_idx", "ocd_id", unique=True, postgresql_where=text("ocd_id IS NOT NULL")),
    Index("roll_call_bill_idx", "bill_id"),
    schema="core",
)


core_roll_call_source_record = Table(
    "roll_call_source_record",
    SQLModel.metadata,
    Column("roll_call_source_record_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("roll_call_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.roll_call.roll_call_id"), nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("record", JSONB, nullable=False),
    Column("record_sha256", Text, nullable=False),
    Column("entry_count", Integer, nullable=False, server_default=text("0")),
    Column("typed_count", Integer, nullable=False, server_default=text("0")),
    Column("entries_without_id", Integer, nullable=False, server_default=text("0")),
    # BioGuide ids (House) or LIS member ids (Senate) the warehouse could not resolve; the column keeps its
    # Story 11.1 name so no merged migration or House query changes.
    Column(
        "unresolved_bioguide_ids",
        ARRAY(Text),
        nullable=False,
        server_default=text("'{}'::text[]"),
        comment=(
            "Ids of the file's entries the warehouse could not resolve: BioGuide ids for the House, LIS member ids "
            "(or a marker for an entry with no id) for the Senate. A rerun tries them again."
        ),
    ),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    UniqueConstraint("source_artifact_id"),
    Index("roll_call_source_record_roll_idx", "roll_call_id"),
    schema="core",
)


core_roll_call_party_total = Table(
    "roll_call_party_total",
    SQLModel.metadata,
    Column("roll_call_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.roll_call.roll_call_id"), primary_key=True),
    Column("party", Text, primary_key=True),
    Column("yea_total", Integer),
    Column("nay_total", Integer),
    Column("present_total", Integer),
    Column("not_voting_total", Integer),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    schema="core",
)


fact_member_vote = Table(
    "member_vote",
    SQLModel.metadata,
    Column("roll_call_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.roll_call.roll_call_id"), primary_key=True),
    Column("person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id"), primary_key=True),
    Column("position", Text, nullable=False),
    Column("source_payload_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.raw_payload.payload_id")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    # As the House Clerk printed them at the vote (Story 11.1); null on OpenStates-only rows.
    Column("position_raw", Text),
    Column("party_at_vote", Text),
    Column("state_at_vote", Text),
    Column("name_at_vote", Text),
    Column("sort_name_at_vote", Text),
    Column("unaccented_name_at_vote", Text),
    Column("role_at_vote", Text),
    # As the Senate printed them at the vote (Story 11.2); null on House and OpenStates-only rows.
    Column("last_name_at_vote", Text),
    Column("first_name_at_vote", Text),
    Column("lis_member_id_at_vote", Text),
    CheckConstraint(
        "source_artifact_id IS NOT NULL OR source_payload_id IS NOT NULL",
        name="member_vote_source_evidence",
    ),
    Index("member_vote_person_idx", "person_id", "roll_call_id", postgresql_include=["position"]),
    schema="fact",
)


def organization_table():
    """Return the Alembic-adopted canonical organization table."""
    return core_organization


def organization_identifier_table():
    """Return Alembic-adopted stable organization identifiers."""
    return core_organization_identifier


def division_table():
    """Return the Alembic-adopted canonical political-division table."""
    return core_division


def post_table():
    """Return the Alembic-adopted canonical organization-post table."""
    return core_post


def membership_table():
    """Return the Alembic-adopted canonical membership table."""
    return core_membership


core_committee_source_record = Table(
    "committee_source_record",
    SQLModel.metadata,
    Column(
        "committee_source_record_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("source_file", Text, nullable=False),
    Column("thomas_key", Text, nullable=False),
    Column("bioguide", Text, nullable=False, server_default=text("''")),
    Column("record", JSONB, nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("btrim(source_file) <> ''", name="committee_source_record_file_check"),
    CheckConstraint("btrim(thomas_key) <> ''", name="committee_source_record_key_check"),
    UniqueConstraint(
        "source_file", "thomas_key", "bioguide", name="committee_source_record_identity_key"
    ),
    schema="core",
)


core_committee = Table(
    "committee",
    SQLModel.metadata,
    Column(
        "committee_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    # Membership-file key. A subcommittee is parent thomas id plus its short code.
    Column("thomas_key", Text, nullable=False),
    Column("parent_thomas_key", Text),
    Column("kind", Text, nullable=False),
    Column("chamber", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("url", Text),
    Column("minority_url", Text),
    Column("house_committee_id", Text),
    Column("senate_committee_id", Text),
    Column("address", Text),
    Column("phone", Text),
    Column("rss_url", Text),
    Column("minority_rss_url", Text),
    Column("jurisdiction", Text),
    Column("jurisdiction_source", Text),
    Column("wikipedia", Text),
    Column("youtube_id", Text),
    Column(
        "congresses",
        ARRAY(Integer),
        nullable=False,
        server_default=text("'{}'::integer[]"),
    ),
    Column("former_names", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    # Set when a historical file also describes this key. Congresses and former
    # names come from that file; the other columns come from source_artifact_id.
    Column(
        "history_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("btrim(thomas_key) <> ''", name="committee_thomas_key_check"),
    CheckConstraint("btrim(name) <> ''", name="committee_name_check"),
    CheckConstraint("chamber IN ('house', 'senate', 'joint')", name="committee_chamber_check"),
    CheckConstraint(
        "(kind = 'committee' AND parent_thomas_key IS NULL) "
        "OR (kind = 'subcommittee' AND parent_thomas_key IS NOT NULL "
        "AND btrim(parent_thomas_key) <> '')",
        name="committee_kind_parent_check",
    ),
    UniqueConstraint("thomas_key", name="committee_thomas_key_key"),
    Index("committee_parent_idx", "parent_thomas_key"),
    schema="core",
)


core_committee_assignment = Table(
    "committee_assignment",
    SQLModel.metadata,
    Column(
        "committee_assignment_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column(
        "committee_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.committee.committee_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id")),
    Column("bioguide", Text, nullable=False),
    Column("party", Text, nullable=False),
    Column("rank", Integer, nullable=False),
    Column("title", Text),
    Column("stated_name", Text, nullable=False),
    Column("chamber", Text),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("btrim(bioguide) <> ''", name="committee_assignment_bioguide_check"),
    CheckConstraint("btrim(stated_name) <> ''", name="committee_assignment_name_check"),
    CheckConstraint("party IN ('majority', 'minority')", name="committee_assignment_party_check"),
    CheckConstraint(
        "chamber IS NULL OR chamber IN ('house', 'senate')",
        name="committee_assignment_chamber_check",
    ),
    UniqueConstraint(
        "committee_id", "bioguide", name="committee_assignment_committee_bioguide_key"
    ),
    Index("committee_assignment_person_idx", "person_id"),
    schema="core",
)


core_voteview_member = Table(
    "voteview_member",
    SQLModel.metadata,
    Column(
        "voteview_member_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("congress", Integer, nullable=False),
    Column("chamber", Text, nullable=False),
    Column("icpsr", Text, nullable=False),
    Column("state_icpsr", Integer),
    Column("district_code", Integer),
    Column("state_abbrev", Text),
    Column("party_code", Integer, nullable=False),
    Column("occupancy", Integer),
    Column("last_means", Integer),
    Column("bioname", Text, nullable=False),
    Column("bioguide", Text),
    Column("born", Float),
    Column("died", Float),
    Column("nominate_dim1", Float),
    Column("nominate_dim2", Float),
    Column("nominate_log_likelihood", Float),
    Column("nominate_geo_mean_probability", Float),
    Column("nominate_number_of_votes", Integer),
    Column("nominate_number_of_errors", Integer),
    Column("conditional", Text),
    Column("nokken_poole_dim1", Float),
    Column("nokken_poole_dim2", Float),
    Column("person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id")),
    Column("record", JSONB, nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("congress > 0", name="voteview_member_congress_check"),
    CheckConstraint(
        "chamber IN ('house', 'senate', 'president')", name="voteview_member_chamber_check"
    ),
    CheckConstraint("btrim(icpsr) <> ''", name="voteview_member_icpsr_check"),
    CheckConstraint("btrim(bioname) <> ''", name="voteview_member_bioname_check"),
    UniqueConstraint("congress", "chamber", "icpsr", name="voteview_member_identity_key"),
    Index("voteview_member_person_idx", "person_id"),
    schema="core",
)


core_voteview_roll_call = Table(
    "voteview_roll_call",
    SQLModel.metadata,
    Column(
        "voteview_roll_call_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("congress", Integer, nullable=False),
    Column("chamber", Text, nullable=False),
    Column("rollnumber", Integer, nullable=False),
    Column("session", Integer),
    Column("clerk_rollnumber", Integer),
    Column("vote_date", Date),
    Column("majority_requirement", Text),
    Column("yea_count", Integer),
    Column("nay_count", Integer),
    Column("nominate_mid_1", Float),
    Column("nominate_mid_2", Float),
    Column("nominate_spread_1", Float),
    Column("nominate_spread_2", Float),
    Column("nominate_log_likelihood", Float),
    Column("bill_number", Text),
    Column("vote_result", Text),
    Column("vote_desc", Text),
    Column("vote_question", Text),
    Column("dtl_desc", Text),
    Column("issue_codes", JSONB),
    Column("peltzman_codes", JSONB),
    Column("clausen_codes", JSONB),
    Column("crs_policy_area", Text),
    Column("crs_subjects", JSONB),
    Column("congress_url", Text),
    Column("source_documents", JSONB),
    Column("roll_call_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.roll_call.roll_call_id")),
    Column("record", JSONB, nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("congress > 0", name="voteview_roll_call_congress_check"),
    CheckConstraint("rollnumber > 0", name="voteview_roll_call_number_check"),
    CheckConstraint("chamber IN ('house', 'senate')", name="voteview_roll_call_chamber_check"),
    UniqueConstraint(
        "congress", "chamber", "rollnumber", name="voteview_roll_call_identity_key"
    ),
    Index("voteview_roll_call_link_idx", "roll_call_id"),
    schema="core",
)


core_voteview_party = Table(
    "voteview_party",
    SQLModel.metadata,
    Column(
        "voteview_party_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("congress", Integer, nullable=False),
    Column("chamber", Text, nullable=False),
    Column("party_code", Integer, nullable=False),
    Column("party_name", Text, nullable=False),
    Column("n_members", Integer),
    Column("nominate_dim1_median", Float),
    Column("nominate_dim2_median", Float),
    Column("nominate_dim1_mean", Float),
    Column("nominate_dim2_mean", Float),
    Column("record", JSONB, nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("congress > 0", name="voteview_party_congress_check"),
    CheckConstraint(
        "chamber IN ('house', 'senate', 'president')", name="voteview_party_chamber_check"
    ),
    CheckConstraint("btrim(party_name) <> ''", name="voteview_party_name_check"),
    UniqueConstraint(
        "congress", "chamber", "party_code", name="voteview_party_identity_key"
    ),
    schema="core",
)


core_legislator_source_record = Table(
    "legislator_source_record",
    SQLModel.metadata,
    Column(
        "legislator_source_record_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("source_file", Text, nullable=False),
    Column("member_key", Text, nullable=False),
    Column("bioguide", Text, nullable=False),
    Column("record", JSONB, nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("btrim(source_file) <> ''", name="legislator_source_record_file_check"),
    CheckConstraint("btrim(member_key) <> ''", name="legislator_source_record_key_check"),
    CheckConstraint("btrim(bioguide) <> ''", name="legislator_source_record_bioguide_check"),
    UniqueConstraint(
        "source_file", "member_key", "bioguide", name="legislator_source_record_identity_key"
    ),
    schema="core",
)


core_person_leadership = Table(
    "person_leadership",
    SQLModel.metadata,
    Column(
        "person_leadership_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column(
        "person_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.person.person_id", ondelete="CASCADE"),
    ),
    Column("bioguide", Text, nullable=False),
    Column("chamber", Text, nullable=False),
    Column("title", Text, nullable=False),
    Column("start_date", Date, nullable=False),
    Column("end_date", Date),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("btrim(bioguide) <> ''", name="person_leadership_bioguide_check"),
    CheckConstraint("btrim(title) <> ''", name="person_leadership_title_check"),
    CheckConstraint("chamber IN ('house', 'senate')", name="person_leadership_chamber_check"),
    UniqueConstraint(
        "bioguide", "chamber", "title", "start_date", name="person_leadership_identity_key"
    ),
    Index("person_leadership_person_idx", "person_id"),
    schema="core",
)


core_person_social_account = Table(
    "person_social_account",
    SQLModel.metadata,
    Column(
        "person_social_account_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column(
        "person_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.person.person_id", ondelete="CASCADE"),
    ),
    Column("bioguide", Text, nullable=False),
    Column("network", Text, nullable=False),
    Column("handle", Text),
    Column("external_id", Text),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("btrim(bioguide) <> ''", name="person_social_account_bioguide_check"),
    CheckConstraint(
        "network IN ('twitter', 'facebook', 'instagram', 'youtube', 'mastodon', "
        "'threads', 'bluesky', 'substack', 'linkedin', 'tiktok', 'medium', 'rumble', 'flickr')",
        name="person_social_account_network_check",
    ),
    CheckConstraint(
        "handle IS NOT NULL OR external_id IS NOT NULL",
        name="person_social_account_value_check",
    ),
    UniqueConstraint("bioguide", "network", name="person_social_account_identity_key"),
    Index("person_social_account_person_idx", "person_id"),
    schema="core",
)

core_person_social_account_history = Table(
    "person_social_account_history",
    SQLModel.metadata,
    Column(
        "person_social_account_history_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id", ondelete="CASCADE")),
    Column("bioguide", Text, nullable=False),
    Column("network", Text, nullable=False),
    Column("handle", Text),
    Column("external_id", Text),
    Column("first_seen_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("last_seen_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("retired_at", DateTime(timezone=True)),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    CheckConstraint("btrim(bioguide) <> ''", name="person_social_account_history_bioguide_check"),
    CheckConstraint("btrim(network) <> ''", name="person_social_account_history_network_check"),
    CheckConstraint(
        "handle IS NOT NULL OR external_id IS NOT NULL",
        name="person_social_account_history_value_check",
    ),
    Index(
        "person_social_account_history_identity_idx",
        "bioguide",
        "network",
        "handle",
        "external_id",
        unique=True,
        postgresql_nulls_not_distinct=True,
    ),
    Index("person_social_account_history_person_idx", "person_id"),
    schema="core",
)


core_district_office = Table(
    "district_office",
    SQLModel.metadata,
    Column(
        "district_office_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column(
        "person_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.person.person_id", ondelete="CASCADE"),
    ),
    Column("bioguide", Text, nullable=False),
    Column("office_key", Text, nullable=False),
    Column("address", Text),
    Column("building", Text),
    Column("suite", Text),
    Column("city", Text),
    Column("state", Text),
    Column("zip", Text),
    Column("phone", Text),
    Column("fax", Text),
    Column("hours", Text),
    Column("latitude", Float),
    Column("longitude", Float),
    Column("location", Geometry("POINT", srid=4326, spatial_index=False)),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("btrim(bioguide) <> ''", name="district_office_bioguide_check"),
    CheckConstraint("btrim(office_key) <> ''", name="district_office_key_check"),
    CheckConstraint(
        "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)",
        name="district_office_coordinates_check",
    ),
    UniqueConstraint("office_key", name="district_office_key_key"),
    Index("district_office_person_idx", "person_id"),
    schema="core",
)


def committee_source_record_table():
    """Return the whole-file-row record for committee YAML."""
    return core_committee_source_record


def committee_table():
    """Return the committee body keyed by the membership-file id."""
    return core_committee


def committee_assignment_table():
    """Return the current committee-assignment snapshot."""
    return core_committee_assignment


def legislator_source_record_table():
    """Return the safety copy of a member, social, or district-office file entry."""
    return core_legislator_source_record


def person_leadership_table():
    """Return one leadership role."""
    return core_person_leadership


def person_social_account_table():
    """Return one current social account."""
    return core_person_social_account


def district_office_table():
    """Return one current district office."""
    return core_district_office


def voteview_member_table():
    """Return Voteview's member-Congress ideology rows."""
    return core_voteview_member


def voteview_roll_call_table():
    """Return Voteview's roll-call index."""
    return core_voteview_roll_call


def voteview_party_table():
    """Return Voteview's party medians."""
    return core_voteview_party


def roll_call_table():
    """Return the Alembic-adopted canonical roll-call table."""
    return core_roll_call


def member_vote_table():
    """Return the Alembic-adopted canonical member-vote table."""
    return fact_member_vote


fact_population_estimate = Table(
    "population_estimate",
    SQLModel.metadata,
    Column(
        "population_estimate_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("release_vintage", Integer, nullable=False),
    Column("estimate_year", Integer, nullable=False),
    Column(
        "geography_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography.geography_id"),
        nullable=False,
    ),
    Column("population", BigInteger, nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("source_member", Text, nullable=False),
    Column("source_ordinal", BigInteger, nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    UniqueConstraint(
        "source_artifact_id", "source_member", "source_ordinal", "estimate_year"
    ),
    Index("population_estimate_lookup_idx", "release_vintage", "estimate_year", "geography_id"),
    schema="fact",
)


def population_estimate_table():
    """Return the Alembic-adopted PEP population-estimate fact table."""
    return fact_population_estimate


fact_business_pattern = Table(
    "business_pattern",
    SQLModel.metadata,
    Column(
        "business_pattern_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("release_year", Integer, nullable=False),
    Column(
        "geography_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography.geography_id"),
        nullable=False,
    ),
    Column("naics", Text, nullable=False),
    Column("legal_form", Text, nullable=False, server_default=text("''")),
    Column("establishments", BigInteger),
    Column("employment", BigInteger),
    Column("first_quarter_payroll", Numeric),
    Column("annual_payroll", Numeric),
    Column("flags", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("source_member", Text, nullable=False),
    Column("source_ordinal", BigInteger, nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    UniqueConstraint("source_artifact_id", "source_member", "source_ordinal"),
    Index("business_pattern_lookup_idx", "release_year", "geography_id", "naics"),
    Index("business_pattern_geography_idx", "geography_id"),
    schema="fact",
)


def business_pattern_table():
    """Return the Alembic-adopted CBP business-pattern fact table."""
    return fact_business_pattern


fact_acs_table_row = Table(
    "acs_table_row",
    SQLModel.metadata,
    Column("release_year", SmallInteger, primary_key=True),
    Column("period_start", Date, nullable=False),
    Column("period_end", Date, nullable=False),
    Column("survey_window_years", SmallInteger, nullable=False),
    Column(
        "geography_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography.geography_id"),
        primary_key=True,
    ),
    Column(
        "boundary_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography_boundary.boundary_id"),
    ),
    Column("table_id", Text, primary_key=True),
    Column("field_count", SmallInteger, nullable=False),
    Column("field_order_sha256", Text, nullable=False),
    Column("estimates", ARRAY(Float(precision=53)), nullable=False),
    Column("margins_of_error", ARRAY(Float(precision=53)), nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("source_ordinal", BigInteger, nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("field_count > 0", name="acs_table_row_field_count_check"),
    CheckConstraint("cardinality(estimates) = field_count", name="acs_table_row_estimates_len_check"),
    CheckConstraint("cardinality(margins_of_error) = field_count", name="acs_table_row_moe_len_check"),
    CheckConstraint("period_start < period_end", name="acs_table_row_period_check"),
    Index("acs_table_row_geo_idx", "geography_id", "table_id"),
    schema="fact",
    postgresql_partition_by="LIST (release_year)",
)


fact_cvap_estimate = Table(
    "cvap_estimate",
    SQLModel.metadata,
    Column("release_year", SmallInteger, primary_key=True),
    Column("period_start", Date, nullable=False),
    Column("period_end", Date, nullable=False),
    Column(
        "geography_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography.geography_id"),
        primary_key=True,
    ),
    Column(
        "boundary_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography_boundary.boundary_id"),
    ),
    Column("line_number", SmallInteger, primary_key=True),
    Column("line_title", Text, nullable=False),
    Column("total_estimate", Float(precision=53)),
    Column("total_moe", Float(precision=53)),
    Column("voting_age_estimate", Float(precision=53)),
    Column("voting_age_moe", Float(precision=53)),
    Column("citizen_estimate", Float(precision=53)),
    Column("citizen_moe", Float(precision=53)),
    Column("cvap_estimate", Float(precision=53)),
    Column("cvap_moe", Float(precision=53)),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("source_member", Text, nullable=False),
    Column("source_ordinal", BigInteger, nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("line_number BETWEEN 1 AND 13", name="cvap_estimate_line_check"),
    CheckConstraint("period_start < period_end", name="cvap_estimate_period_check"),
    Index("cvap_estimate_boundary_idx", "boundary_id"),
    schema="fact",
)


def cvap_estimate_table():
    """Return the CVAP estimate fact table."""
    return fact_cvap_estimate


fact_cbp_district_estimate = Table(
    "cbp_district_estimate",
    SQLModel.metadata,
    Column("reference_year", SmallInteger, primary_key=True),
    Column("congress", SmallInteger, nullable=False),
    Column(
        "geography_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography.geography_id"),
        primary_key=True,
    ),
    Column(
        "boundary_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography_boundary.boundary_id"),
    ),
    Column("naics_code", Text, primary_key=True),
    Column("naics_vintage", SmallInteger, nullable=False),
    Column("naics_description", Text, nullable=False),
    Column("establishments", Integer, nullable=False),
    Column("employment", Integer, nullable=False),
    Column("employment_noise_flag", Text, nullable=False),
    Column("q1_payroll_thousands", BigInteger, nullable=False),
    Column("q1_payroll_noise_flag", Text, nullable=False),
    Column("annual_payroll_thousands", BigInteger, nullable=False),
    Column("annual_payroll_noise_flag", Text, nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("source_ordinal", BigInteger, nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint(
        "employment_noise_flag IN ('G','H','J') AND q1_payroll_noise_flag IN ('G','H','J') "
        "AND annual_payroll_noise_flag IN ('G','H','J')",
        name="cbp_district_noise_check",
    ),
    Index("cbp_district_boundary_idx", "boundary_id"),
    schema="fact",
)


def cbp_district_estimate_table():
    """Return the CBP congressional-district estimate fact table."""
    return fact_cbp_district_estimate


fact_irs_soi_district_value = Table(
    "irs_soi_district_value",
    SQLModel.metadata,
    Column("tax_year", SmallInteger, primary_key=True),
    Column("congress", SmallInteger, nullable=False),
    Column("state_fips", Text, primary_key=True),
    Column("district_code", Text, primary_key=True),
    Column("row_kind", Text, nullable=False),
    Column("agi_stub", SmallInteger, primary_key=True),
    Column("variable", Text, primary_key=True),
    Column("value", Float(precision=53), nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("source_ordinal", BigInteger, nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("row_kind IN ('national', 'state_total', 'district')", name="irs_soi_row_kind_check"),
    CheckConstraint("agi_stub BETWEEN 0 AND 10", name="irs_soi_agi_stub_check"),
    Index("irs_soi_district_kind_idx", "tax_year", "row_kind", "state_fips"),
    schema="fact",
)


def irs_soi_district_value_table():
    """Return the IRS SOI congressional-district value fact table."""
    return fact_irs_soi_district_value


fact_lodes_district_measure = Table(
    "lodes_district_measure",
    SQLModel.metadata,
    Column("lodes_year", SmallInteger, primary_key=True),
    Column(
        "geography_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography.geography_id"),
        primary_key=True,
    ),
    Column(
        "boundary_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography_boundary.boundary_id"),
    ),
    Column("side", Text, primary_key=True),
    Column("measure", Text, primary_key=True),
    Column("jobs", BigInteger, nullable=False),
    Column("blocks", Integer, nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("side IN ('workplace', 'residence')", name="lodes_measure_side_check"),
    Index("lodes_district_measure_geography_idx", "geography_id"),
    schema="fact",
)

fact_lodes_district_flow = Table(
    "lodes_district_flow",
    SQLModel.metadata,
    Column("lodes_year", SmallInteger, primary_key=True),
    Column(
        "home_geography_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography.geography_id"),
        primary_key=True,
    ),
    Column(
        "work_geography_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography.geography_id"),
        primary_key=True,
    ),
    Column("measure", Text, primary_key=True),
    Column("jobs", BigInteger, nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Index("lodes_district_flow_home_idx", "home_geography_id"),
    Index("lodes_district_flow_work_idx", "work_geography_id"),
    schema="fact",
)


def lodes_district_tables():
    """Return the LODES district measure and flow fact tables."""
    return fact_lodes_district_measure, fact_lodes_district_flow


fact_award_district_total = Table(
    "award_district_total",
    SQLModel.metadata,
    Column("fiscal_year", SmallInteger, primary_key=True),
    Column("award_group", Text, primary_key=True),
    Column("snapshot_date", Date, primary_key=True),
    Column(
        "geography_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography.geography_id"),
        primary_key=True,
    ),
    Column(
        "boundary_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography_boundary.boundary_id"),
    ),
    Column("scope", Text, primary_key=True),
    Column("spending_level", Text, nullable=False),
    Column("obligated_amount", Numeric(20, 2), nullable=False),
    Column("outlay_amount", Numeric(20, 2)),
    Column("district_basis", Text, nullable=False),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint(
        "scope IN ('place_of_performance', 'recipient_location')", name="award_district_scope_check"
    ),
    CheckConstraint("district_basis = 'publisher_direct'", name="award_district_basis_check"),
    Index("award_district_boundary_idx", "boundary_id"),
    schema="fact",
)


fact_federal_award_agency = Table(
    "federal_award_agency",
    SQLModel.metadata,
    Column("agency_code", Text, primary_key=True),
    Column("sub_agency_code", Text, primary_key=True),
    Column("agency_name", Text),
    Column("sub_agency_name", Text),
    schema="fact",
)

fact_federal_award_year = Table(
    "federal_award_year",
    SQLModel.metadata,
    Column("fiscal_year", SmallInteger, primary_key=True),
    Column("award_key", Text, primary_key=True),
    Column("award_group", Text, nullable=False),
    Column("award_type_code", Text),
    Column("award_id", Text),
    Column("recipient_uei", Text),
    Column("recipient_organization_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.organization.organization_id")),
    Column("parent_uei", Text),
    Column("recipient_name", Text),
    Column("recipient_county_geoid", Text),
    Column("recipient_district_geoid", Text),
    Column("place_state_fips", Text),
    Column("place_county_geoid", Text),
    Column("place_district_geoid", Text),
    Column("place_country_code", Text),
    Column("agency_code", Text),
    Column("sub_agency_code", Text),
    Column("program_code", Text),
    Column("product_code", Text),
    Column("competition_code", Text),
    Column("description", Text),
    Column("obligated_amount", Numeric(20, 2), nullable=False),
    Column("loan_face_value", Numeric(20, 2)),
    Column("transaction_count", Integer, nullable=False),
    Column("first_action_date", Date),
    Column("last_action_date", Date),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("modification_number", Text),
    Column("total_outlayed_amount_for_overall_award", Numeric(20, 2)),
    Column("disaster_emergency_fund_codes_for_overall_award", Text),
    Column("outlayed_amount_from_covid_19_supplementals_for_overall_award", Numeric(20, 2)),
    Column("obligated_amount_from_covid_19_supplementals_for_overall_award", Numeric(20, 2)),
    Column("outlayed_amount_from_iija_supplemental_for_overall_award", Numeric(20, 2)),
    Column("obligated_amount_from_iija_supplemental_for_overall_award", Numeric(20, 2)),
    Column("period_of_performance_start_date", Date),
    Column("period_of_performance_current_end_date", Date),
    Column("awarding_office_code", Text),
    Column("funding_agency_code", Text),
    Column("funding_sub_agency_code", Text),
    Column("funding_office_code", Text),
    Column("treasury_accounts_funding_this_award", Text),
    Column("federal_accounts_funding_this_award", Text),
    Column("object_classes_funding_this_award", Text),
    Column("program_activities_funding_this_award", Text),
    Column("recipient_country_code", Text),
    Column("recipient_city_name", Text),
    Column("prime_award_transaction_recipient_cd_original", Text),
    Column("primary_place_of_performance_city_name", Text),
    Column("primary_place_of_performance_zip_4", Text),
    Column("prime_award_transaction_place_of_performance_cd_original", Text),
    Column("action_type_code", Text),
    Column("prime_award_base_transaction_description", Text),
    Column("initial_report_date", DateTime(timezone=True)),
    Column("last_modified_date", DateTime(timezone=True)),
    Column("transaction_number", Text),
    Column("parent_award_agency_id", Text),
    Column("parent_award_id_piid", Text),
    Column("parent_award_modification_number", Text),
    Column("total_dollars_obligated", Numeric(20, 2)),
    Column("base_and_exercised_options_value", Numeric(20, 2)),
    Column("current_total_value_of_award", Numeric(20, 2)),
    Column("base_and_all_options_value", Numeric(20, 2)),
    Column("potential_total_value_of_award", Numeric(20, 2)),
    Column("period_of_performance_potential_end_date", Date),
    Column("ordering_period_end_date", Date),
    Column("solicitation_date", Date),
    Column("foreign_funding", Text),
    Column("sam_exception", Text),
    Column("recipient_zip_4_code", Text),
    Column("award_or_idv_flag", Text),
    Column("multiple_or_single_award_idv_code", Text),
    Column("type_of_idc_code", Text),
    Column("type_of_contract_pricing_code", Text),
    Column("solicitation_identifier", Text),
    Column("number_of_actions", Integer),
    Column("inherently_governmental_functions", Text),
    Column("contract_bundling_code", Text),
    Column("dod_claimant_program_code", Text),
    Column("recovered_materials_sustainability_code", Text),
    Column("domestic_or_foreign_entity_code", Text),
    Column("dod_acquisition_program_code", Text),
    Column("information_technology_commercial_item_category_code", Text),
    Column("epa_designated_product_code", Text),
    Column("country_of_product_or_service_origin_code", Text),
    Column("place_of_manufacture_code", Text),
    Column("subcontracting_plan_code", Text),
    Column("solicitation_procedures_code", Text),
    Column("type_of_set_aside_code", Text),
    Column("evaluated_preference_code", Text),
    Column("research_code", Text),
    Column("fair_opportunity_limited_sources_code", Text),
    Column("other_than_full_and_open_competition_code", Text),
    Column("number_of_offers_received", Integer),
    Column("commercial_item_acquisition_procedures_code", Text),
    Column("small_business_competitiveness_demonstration_program", Text),
    Column("simplified_procedures_for_certain_commercial_items_code", Text),
    Column("a76_fair_act_action_code", Text),
    Column("fed_biz_opps_code", Text),
    Column("local_area_set_aside_code", Text),
    Column("price_evaluation_adjustment_preference_percent_difference", Text),
    Column("clinger_cohen_act_planning_code", Text),
    Column("materials_supplies_articles_equipment_code", Text),
    Column("labor_standards_code", Text),
    Column("construction_wage_rate_requirements_code", Text),
    Column("interagency_contracting_authority_code", Text),
    Column("other_statutory_authority", Text),
    Column("program_acronym", Text),
    Column("parent_award_type_code", Text),
    Column("parent_award_single_or_multiple_code", Text),
    Column("major_program", Text),
    Column("national_interest_action_code", Text),
    Column("cost_or_pricing_data_code", Text),
    Column("cost_accounting_standards_clause_code", Text),
    Column("government_furnished_property_code", Text),
    Column("sea_transportation_code", Text),
    Column("undefinitized_action_code", Text),
    Column("consolidated_contract_code", Text),
    Column("performance_based_service_acquisition_code", Text),
    Column("multi_year_contract_code", Text),
    Column("contract_financing_code", Text),
    Column("purchase_card_as_payment_method_code", Text),
    Column("contingency_humanitarian_or_peacekeeping_operation_code", Text),
    Column("contracting_officers_determination_of_business_size_code", Text),
    Column("award_id_uri", Text),
    Column("sai_number", Text),
    Column("total_obligated_amount", Numeric(20, 2)),
    Column("indirect_cost_federal_share_amount", Numeric(20, 2)),
    Column("non_federal_funding_amount", Numeric(20, 2)),
    Column("total_non_federal_funding_amount", Numeric(20, 2)),
    Column("original_loan_subsidy_cost", Numeric(20, 2)),
    Column("total_face_value_of_loan", Numeric(20, 2)),
    Column("total_loan_subsidy_cost", Numeric(20, 2)),
    Column("generated_pragmatic_obligations", Numeric(20, 2)),
    Column("recipient_city_code", Text),
    Column("recipient_zip_code", Text),
    Column("recipient_zip_last_4_code", Text),
    Column("recipient_foreign_city_name", Text),
    Column("recipient_foreign_province_name", Text),
    Column("recipient_foreign_postal_code", Text),
    Column("primary_place_of_performance_scope", Text),
    Column("primary_place_of_performance_code", Text),
    Column("primary_place_of_performance_foreign_location", Text),
    Column("funding_opportunity_number", Text),
    Column("funding_opportunity_goals_text", Text),
    Column("award_amount_basis_code", Text),
    Column("award_recipient_basis_code", Text),
    Column("business_funds_indicator_code", Text),
    Column("business_types_code", Text),
    Column("correction_delete_indicator_code", Text),
    Column("record_type_code", Text),
    CheckConstraint(
        "award_group IN ('contracts', 'contract_vehicles', 'grants', 'direct_payments', 'loans', 'other', 'unspecified')",
        name="federal_award_year_group_check",
    ),
    CheckConstraint("transaction_count > 0", name="federal_award_year_transactions_check"),
    Index("federal_award_year_recipient_idx", "recipient_organization_id"),
    Index("federal_award_year_place_idx", "place_district_geoid", "fiscal_year"),
    schema="fact",
    postgresql_partition_by="LIST (fiscal_year)",
)


fact_federal_award_recipient_year = Table(
    "federal_award_recipient_year",
    SQLModel.metadata,
    Column("fiscal_year", SmallInteger, primary_key=True),
    Column("family", Text, primary_key=True),
    Column("recipient_uei", Text, primary_key=True),
    Column("recipient_organization_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.organization.organization_id")),
    Column("recipient_name", Text),
    Column("recipient_name_raw", Text),
    Column("recipient_doing_business_as_name", Text),
    Column("cage_code", Text),
    Column("recipient_parent_uei", Text),
    Column("recipient_parent_name", Text),
    Column("recipient_parent_name_raw", Text),
    Column("recipient_country_code", Text),
    Column("recipient_address_line_1", Text),
    Column("recipient_address_line_2", Text),
    Column("recipient_city_name", Text),
    Column("recipient_state_code", Text),
    Column("recipient_zip", Text),
    Column("organizational_type", Text),
    Column("recipient_county_geoid", Text),
    Column("business_kinds", ARRAY(Text)),
    Column("officers", JSONB),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    CheckConstraint("family IN ('contracts', 'assistance')", name="federal_award_recipient_year_family_check"),
    Index("federal_award_recipient_year_org_idx", "recipient_organization_id"),
    schema="fact",
)

fact_federal_award_code = Table(
    "federal_award_code",
    SQLModel.metadata,
    Column("family", Text, primary_key=True),
    Column("field", Text, primary_key=True),
    Column("code", Text, primary_key=True),
    Column("label", Text, nullable=False),
    Column("last_seen_year", SmallInteger, nullable=False),
    schema="fact",
)


fact_house_trade_report = Table(
    "house_trade_report",
    SQLModel.metadata,
    Column("document_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.document.document_id", ondelete="CASCADE"), primary_key=True),
    Column("doc_id", Text, nullable=False, unique=True),
    Column("filing_year", SmallInteger, nullable=False),
    Column("filed_on", Date),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("read_status", Text, nullable=False),
    Column("filer_status", Text),
    Column("seat", Text),
    Column("signed_on", Date),
    Column("trades_expected", SmallInteger, nullable=False, server_default=text("0")),
    Column("report_text", Text),
    Column("person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id")),
    Column("link_status", Text, nullable=False, server_default=text("'not_checked'::text")),
    CheckConstraint("read_status IN ('read', 'count_mismatch', 'no_trades', 'scanned', 'not_published')", name="house_trade_report_read_status_check"),
    CheckConstraint(
        "link_status IN ('linked', 'not_checked', 'not_a_member_filing', 'seat_differs', 'no_sitting_member', 'several_members', 'name_conflict')",
        name="house_trade_report_link_status_check",
    ),
    CheckConstraint("(person_id IS NOT NULL) = (link_status = 'linked')", name="house_trade_report_check"),
    Index("house_trade_report_person_idx", "person_id", "filed_on", postgresql_where=text("person_id IS NOT NULL")),
    schema="fact",
    comment="One House periodic transaction report. person_id is set only where the reviewed seat rule finds exactly one member; see link_status.",
)

fact_house_trade = Table(
    "house_trade",
    SQLModel.metadata,
    Column("document_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.house_trade_report.document_id", ondelete="CASCADE"), primary_key=True),
    Column("line_number", SmallInteger, primary_key=True),
    Column("transaction_id", Text),
    Column("owner_code", Text),
    Column("asset", Text, nullable=False),
    Column("ticker", Text),
    Column("asset_type_code", Text),
    Column("transaction_type", Text, nullable=False),
    Column("is_partial_sale", Boolean, nullable=False),
    Column("traded_on", Date, comment="Null when the filer typed an impossible date; report_text keeps what was printed."),
    Column("notified_on", Date),
    Column("amount_text", Text, nullable=False),
    Column("amount_low", Numeric(14, 2)),
    Column("amount_high", Numeric(14, 2), comment="Null when the form gives no upper limit (Over $50,000,000)."),
    Column("gain_over_200", Boolean, comment="Null where the check box cannot be read from the file."),
    Column("filing_status", Text),
    Column("held_in", Text),
    Column("description", Text),
    Column("location", Text),
    Column("comments", Text),
    CheckConstraint("owner_code IN ('SP', 'DC', 'JT')", name="house_trade_owner_code_check"),
    CheckConstraint("transaction_type IN ('purchase', 'sale', 'exchange')", name="house_trade_transaction_type_check"),
    Index("house_trade_ticker_idx", "ticker", "traded_on", postgresql_where=text("ticker IS NOT NULL")),
    schema="fact",
    comment="One trade as printed. The House publishes amount ranges, never exact amounts.",
)

fact_senate_trade_report = Table(
    "senate_trade_report",
    SQLModel.metadata,
    Column("report_id", Text, primary_key=True),
    Column("report_kind", Text, nullable=False),
    Column("filing_year", SmallInteger, nullable=False),
    Column("filed_on", Date),
    Column("filed_on_text", Text),
    Column("report_title", Text),
    Column("report_url", Text, nullable=False),
    Column("is_amendment", Boolean, nullable=False, server_default=text("false")),
    Column("first_name", Text),
    Column("last_name", Text),
    Column("office", Text),
    Column("heading_name", Text),
    Column("read_status", Text, nullable=False),
    Column("trades_expected", SmallInteger, nullable=False, server_default=text("0")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id")),
    Column("person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id")),
    Column("link_status", Text, nullable=False, server_default=text("'no_official_id'::text")),
    Column("raw_record", JSONB, nullable=False),
    CheckConstraint("report_kind IN ('electronic', 'paper')", name="senate_trade_report_report_kind_check"),
    CheckConstraint("read_status IN ('read', 'empty', 'paper', 'no_table', 'not_published')", name="senate_trade_report_read_status_check"),
    CheckConstraint("link_status IN ('no_official_id', 'linked')", name="senate_trade_report_link_status_check"),
    CheckConstraint("(person_id IS NOT NULL) = (link_status = 'linked')", name="senate_trade_report_check"),
    Index("senate_trade_report_year_idx", "filing_year", "filed_on"),
    Index("senate_trade_report_person_idx", "person_id", "filed_on", postgresql_where=text("person_id IS NOT NULL")),
    schema="fact",
    comment="One Senate periodic transaction report from efdsearch.senate.gov (2012-present). eFD publishes no BioGuide/LIS ID, so person_id stays NULL until a reviewed linking rule is approved.",
)

fact_senate_trade = Table(
    "senate_trade",
    SQLModel.metadata,
    Column("report_id", Text, ForeignKey("fact.senate_trade_report.report_id", ondelete="CASCADE"), primary_key=True),
    Column("line_number", SmallInteger, primary_key=True),
    Column("published_row_number", Text),
    Column("traded_on", Date),
    Column("traded_on_text", Text),
    Column("owner", Text),
    Column("ticker", Text),
    Column("ticker_text", Text),
    Column("asset_name", Text),
    Column("asset_type", Text),
    Column("transaction_type", Text, nullable=False),
    Column("transaction_type_text", Text),
    Column("is_partial_sale", Boolean, nullable=False, server_default=text("false")),
    Column("amount_text", Text),
    Column("amount_low", Numeric(14, 2)),
    Column("amount_high", Numeric(14, 2), comment="Null when the report gives no upper limit (e.g. Over $50,000,000 or $50,000,001 -)."),
    Column("comment", Text),
    Column("raw_record", JSONB, nullable=False),
    CheckConstraint("transaction_type IN ('purchase', 'sale', 'exchange', 'other')", name="senate_trade_transaction_type_check"),
    Index("senate_trade_ticker_idx", "ticker", "traded_on", postgresql_where=text("ticker IS NOT NULL")),
    schema="fact",
    comment="One trade row from a Senate electronic PTR HTML table, preserving every published column including comment and raw_record. Amounts are published ranges, never exact figures.",
)


fact_member_misconduct = Table(
    "member_misconduct",
    SQLModel.metadata,
    Column("misconduct_key", Text, primary_key=True),
    Column("govtrack_id", Integer, nullable=False),
    Column("person_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.person.person_id")),
    Column("link_status", Text, nullable=False),
    Column("published_name", Text, nullable=False),
    Column("allegation", Text, nullable=False),
    Column("summary_text", Text),
    Column("tags_text", Text),
    Column("tags", ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")),
    Column("is_resolved", Boolean),
    Column("first_action_year", SmallInteger),
    Column("last_action_year", SmallInteger),
    Column("consequence_count", SmallInteger, nullable=False, server_default=text("0")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("raw_record", JSONB, nullable=False),
    CheckConstraint("link_status IN ('linked', 'unmatched_govtrack_id')", name="member_misconduct_link_status_check"),
    CheckConstraint("(person_id IS NOT NULL) = (link_status = 'linked')", name="member_misconduct_check"),
    Index("member_misconduct_person_idx", "person_id", "last_action_year", postgresql_where=text("person_id IS NOT NULL")),
    Index("member_misconduct_govtrack_idx", "govtrack_id"),
    Index("member_misconduct_tags_gin_idx", "tags", postgresql_using="gin"),
    schema="fact",
    comment="Congressional ethics investigations, censures, expulsions, and other misconduct cases from govtrack/misconduct (CC0-1.0), linked strictly by GovTrack ID.",
)

fact_member_misconduct_consequence = Table(
    "member_misconduct_consequence",
    SQLModel.metadata,
    Column("misconduct_key", Text, ForeignKey("fact.member_misconduct.misconduct_key", ondelete="CASCADE"), primary_key=True),
    Column("ordinal", SmallInteger, primary_key=True),
    Column("action_date", Date, comment="Populated only when the source gives a full YYYY-MM-DD date; partial dates (YYYY or YYYY-MM) stay in action_date_text and action_year."),
    Column("action_year", SmallInteger),
    Column("action_date_text", Text),
    Column("body", Text),
    Column("action", Text),
    Column("detail_text", Text),
    Column("link", Text),
    Column("tags_text", Text),
    Column("tags", ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")),
    Column("raw_record", JSONB, nullable=False),
    Index("member_misconduct_consequence_year_idx", "action_year", postgresql_where=text("action_year IS NOT NULL")),
    schema="fact",
    comment="Dated institutional actions and outcomes for each misconduct case, retaining official committee/ethics links.",
)

fact_cdc_places_release = Table(
    "cdc_places_release",
    SQLModel.metadata,
    Column("release_year", SmallInteger, primary_key=True),
    Column("geography_level", Text, primary_key=True),
    Column("socrata_id", Text, nullable=False),
    Column("source_url", Text, nullable=False),
    Column("row_count", Integer, nullable=False, server_default=text("0")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    CheckConstraint("geography_level IN ('county', 'place', 'tract', 'zcta')", name="cdc_places_release_geography_level_check"),
    schema="fact",
    comment="One downloaded CDC PLACES bulk CSV release per year and geography level (county, place, tract, zcta).",
)

fact_cdc_places_measure = Table(
    "cdc_places_measure",
    SQLModel.metadata,
    Column("measure_id", Text, primary_key=True),
    Column("data_value_type_id", Text, primary_key=True),
    Column("category_id", Text, nullable=False),
    Column("category", Text, nullable=False),
    Column("measure", Text, nullable=False),
    Column("data_value_unit", Text),
    Column("data_value_type", Text, nullable=False),
    Column("short_question_text", Text),
    Column("datasource", Text),
    schema="fact",
    comment="Deduplicated CDC PLACES measure dictionary keyed by (measure_id, data_value_type_id).",
)

fact_cdc_places_estimate = Table(
    "cdc_places_estimate",
    SQLModel.metadata,
    Column("release_year", SmallInteger, primary_key=True),
    Column("geography_level", Text, primary_key=True),
    Column("location_id", Text, primary_key=True),
    Column("measure_id", Text, primary_key=True),
    Column("data_value_type_id", Text, primary_key=True),
    Column("data_year", SmallInteger),
    Column("state_abbr", Text),
    Column("state_desc", Text),
    Column("county_name", Text),
    Column("county_fips", Text),
    Column("location_name", Text),
    Column("data_value", Numeric(7, 2)),
    Column("low_confidence_limit", Numeric(7, 2)),
    Column("high_confidence_limit", Numeric(7, 2)),
    Column("total_population", Integer),
    Column("total_pop_18_plus", Integer),
    Column("footnote_symbol", Text),
    Column("footnote", Text),
    Column("geolocation", Text),
    CheckConstraint("geography_level IN ('county', 'place', 'tract', 'zcta')", name="cdc_places_estimate_geography_level_check"),
    ForeignKeyConstraint(
        ["release_year", "geography_level"],
        ["fact.cdc_places_release.release_year", "fact.cdc_places_release.geography_level"],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(
        ["measure_id", "data_value_type_id"],
        ["fact.cdc_places_measure.measure_id", "fact.cdc_places_measure.data_value_type_id"],
    ),
    Index("cdc_places_estimate_loc_idx", "geography_level", "location_id", "release_year"),
    Index("cdc_places_estimate_county_idx", "county_fips", "release_year", postgresql_where=text("county_fips IS NOT NULL")),
    schema="fact",
    comment="CDC PLACES local health outcome estimates across every U.S. county, place, census tract, and ZCTA; location_id holds official FIPS/GEOID/ZCTA codes.",
)

fact_epa_echo_snapshot = Table(
    "epa_echo_snapshot",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), primary_key=True),
    Column("source_url", Text, nullable=False),
    Column("member_name", Text, nullable=False),
    Column("row_count", Integer, nullable=False, server_default=text("0")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    schema="fact",
    comment="One retained download of EPA ECHO echo_exporter.zip.",
)

fact_epa_echo_facility = Table(
    "epa_echo_facility",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_echo_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("source_row_number", Integer, primary_key=True),
    Column("registry_id", Text),
    Column("fac_name", Text),
    Column("fac_street", Text),
    Column("fac_city", Text),
    Column("fac_state", Text),
    Column("fac_zip", Text),
    Column("fac_county", Text),
    Column("fac_fips_code", Text),
    Column("fac_epa_region", Text),
    Column("fac_indian_cntry_flg", Text),
    Column("fac_federal_flg", Text),
    Column("fac_federal_agency", Text),
    Column("fac_lat", Float),
    Column("fac_long", Float),
    Column("fac_derived_stcty_fips", Text),
    Column("fac_derived_zip", Text),
    Column("fac_derived_cd113", Text),
    Column("fac_derived_cb2010", Text),
    Column("fac_derived_huc", Text),
    Column("fac_derived_wbd", Text),
    Column("fac_percent_minority", Float),
    Column("fac_pop_den", Float),
    Column("fac_major_flag", Text),
    Column("fac_active_flag", Text),
    Column("fac_compliance_status", Text),
    Column("fac_snc_flg", Text),
    Column("fac_inspection_count", Integer),
    Column("fac_date_last_inspection", Date),
    Column("fac_informal_count", Integer),
    Column("fac_formal_action_count", Integer),
    Column("fac_penalty_count", Integer),
    Column("fac_total_penalties", Numeric(16, 2)),
    Column("fac_date_last_penalty", Date),
    Column("fac_last_penalty_amt", Numeric(16, 2)),
    Column("fac_qtrs_with_nc", Integer),
    Column("fac_programs_with_snc", Integer),
    Column("air_flag", Text),
    Column("npdes_flag", Text),
    Column("sdwis_flag", Text),
    Column("rcra_flag", Text),
    Column("tri_flag", Text),
    Column("tri_reporter", Text),
    Column("ghg_flag", Text),
    Column("caa_penalties", Numeric(16, 2)),
    Column("cwa_penalties", Numeric(16, 2)),
    Column("rcra_penalties", Numeric(16, 2)),
    Column("fec_number_of_cases", Integer),
    Column("fec_total_penalties", Numeric(16, 2)),
    Column("tri_releases_transfers", Numeric(18, 4)),
    Column("tri_on_site_releases", Numeric(18, 4)),
    Column("tri_off_site_transfers", Numeric(18, 4)),
    Column("ghg_co2_releases", Numeric(18, 4)),
    Column("fac_sic_codes", Text),
    Column("fac_naics_codes", Text),
    Column("dfr_url", Text),
    Column("raw_record", JSONB, nullable=False),
    Index("epa_echo_facility_registry_idx", "registry_id", postgresql_where=text("registry_id IS NOT NULL")),
    Index("epa_echo_facility_state_county_idx", "fac_state", "fac_derived_stcty_fips"),
    Index("epa_echo_facility_cd113_idx", "fac_derived_cd113", postgresql_where=text("fac_derived_cd113 IS NOT NULL")),
    Index("epa_echo_facility_penalties_idx", text("fac_total_penalties DESC"), postgresql_where=text("fac_total_penalties > 0")),
    schema="fact",
    comment="One EPA-regulated facility from ECHO_EXPORTER.csv (~1.5M+ rows), with typed filter/outcome columns and all 133 published columns preserved in raw_record (jsonb).",
)

fact_fbi_crime_agency = Table(
    "fbi_crime_agency",
    SQLModel.metadata,
    Column("ori", Text, primary_key=True),
    Column("state_abbr", Text, nullable=False),
    Column("state_name", Text),
    Column("agency_name", Text),
    Column("agency_type_name", Text),
    Column("counties", Text),
    Column("is_nibrs", Boolean),
    Column("nibrs_start_date", Text),
    Column("latitude", Float),
    Column("longitude", Float),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("raw_record", JSONB, nullable=False),
    Index("fbi_crime_agency_state_idx", "state_abbr"),
    schema="fact",
    comment="U.S. law-enforcement agencies from FBI Crime Data Explorer (agency/byStateAbbr), preserving full source JSON in raw_record.",
)

fact_fbi_crime_series_file = Table(
    "fbi_crime_series_file",
    SQLModel.metadata,
    Column("state_abbr", Text, primary_key=True),
    Column("offense", Text, primary_key=True),
    Column("from_month", Text, nullable=False),
    Column("to_month", Text, nullable=False),
    Column("max_data_date", Text),
    Column("last_refresh_date", Text),
    Column("row_count", Integer, nullable=False, server_default=text("0")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    schema="fact",
    comment="Provenance metadata for each downloaded state x offense summarized crime JSON response.",
)

fact_fbi_crime_monthly = Table(
    "fbi_crime_monthly",
    SQLModel.metadata,
    Column("state_abbr", Text, primary_key=True),
    Column("offense", Text, primary_key=True),
    Column("period_month", Date, primary_key=True),
    Column("offense_rate", Numeric(12, 4)),
    Column("clearance_rate", Numeric(12, 4)),
    Column("offense_count", Integer),
    Column("clearance_count", Integer),
    Column("population", BigInteger),
    Column("participated_population", BigInteger),
    Column("coverage_pct", Numeric(7, 4)),
    ForeignKeyConstraint(
        ["state_abbr", "offense"],
        ["fact.fbi_crime_series_file.state_abbr", "fact.fbi_crime_series_file.offense"],
        ondelete="CASCADE",
    ),
    Index("fbi_crime_monthly_period_idx", "period_month", "offense"),
    schema="fact",
    comment="Monthly state-level crime rates, clearances, counts, population, and reporting coverage from FBI CDE (UCR/NIBRS).",
)

fact_epa_case_snapshot = Table(
    "epa_case_snapshot",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), primary_key=True),
    Column("source_url", Text, nullable=False),
    Column("enforcement_count", Integer, nullable=False, server_default=text("0")),
    Column("facility_count", Integer, nullable=False, server_default=text("0")),
    Column("penalty_count", Integer, nullable=False, server_default=text("0")),
    Column("defendant_count", Integer, nullable=False, server_default=text("0")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    schema="fact",
    comment="One retained download of EPA ECHO case_downloads.zip.",
)

fact_epa_case_enforcement = Table(
    "epa_case_enforcement",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_case_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("activity_id", Text, primary_key=True),
    Column("activity_name", Text),
    Column("state_code", Text),
    Column("region_code", Text),
    Column("fiscal_year", SmallInteger),
    Column("case_number", Text),
    Column("case_name", Text),
    Column("activity_type_code", Text),
    Column("activity_type_desc", Text),
    Column("activity_status_code", Text),
    Column("activity_status_desc", Text),
    Column("activity_status_date", Date),
    Column("lead", Text),
    Column("case_status_date", Date),
    Column("doj_docket_nmbr", Text),
    Column("enf_outcome_code", Text),
    Column("enf_outcome_desc", Text),
    Column("total_penalty_assessed_amt", Numeric(16, 2)),
    Column("total_cost_recovery_amt", Numeric(16, 2)),
    Column("total_comp_action_amt", Numeric(16, 2)),
    Column("hq_division", Text),
    Column("branch", Text),
    Column("voluntary_self_disclosure_flag", Text),
    Column("multimedia_flag", Text),
    Column("enf_summary_text", Text),
    Index("epa_case_enforcement_state_fy_idx", "state_code", "fiscal_year"),
    schema="fact",
    comment="Federal environmental enforcement cases from CASE_ENFORCEMENTS.csv (all 25 published columns typed).",
)

fact_epa_case_facility = Table(
    "epa_case_facility",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_case_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("activity_id", Text, nullable=False),
    Column("case_number", Text),
    Column("registry_id", Text),
    Column("facility_name", Text),
    Column("location_address", Text),
    Column("city", Text),
    Column("state_code", Text),
    Column("zip", Text),
    Column("primary_sic_code", Text),
    Column("primary_naics_code", Text),
    Index("epa_case_facility_registry_idx", "registry_id", postgresql_where=text("registry_id IS NOT NULL")),
    Index("epa_case_facility_activity_idx", "activity_id"),
    schema="fact",
    comment="Facilities linked to EPA enforcement cases; joins to fact.epa_echo_facility on registry_id.",
)

fact_epa_case_penalty = Table(
    "epa_case_penalty",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_case_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("activity_id", Text, nullable=False),
    Column("case_number", Text),
    Column("fed_penalty", Numeric(16, 2)),
    Column("st_lcl_penalty", Numeric(16, 2)),
    Column("total_sep", Numeric(16, 2)),
    Column("compliance_action_cost", Numeric(16, 2)),
    Column("federal_cost_recovery_amt", Numeric(16, 2)),
    Column("state_local_cost_recovery_amt", Numeric(16, 2)),
    Column("penalty_collected_amt", Numeric(16, 2)),
    Index("epa_case_penalty_activity_idx", "activity_id"),
    schema="fact",
    comment="Penalties, SEPs, compliance costs, and cost recoveries per EPA enforcement case.",
)

fact_epa_case_defendant = Table(
    "epa_case_defendant",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_case_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("activity_id", Text, nullable=False),
    Column("case_number", Text),
    Column("defendant_name", Text),
    Column("named_in_complaint_flag", Text),
    Column("named_in_settlement_flag", Text),
    Index("epa_case_defendant_activity_idx", "activity_id"),
    schema="fact",
    comment="Named defendants in EPA enforcement complaints and settlements (never name-matched to core.person).",
)

fact_cdc_mortality_release = Table(
    "cdc_mortality_release",
    SQLModel.metadata,
    Column("dataset_key", Text, primary_key=True),
    Column("socrata_id", Text, nullable=False),
    Column("source_url", Text, nullable=False),
    Column("row_count", Integer, nullable=False, server_default=text("0")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    schema="fact",
    comment="Provenance metadata for CDC NCHS mortality and life-expectancy CSV exports on data.cdc.gov.",
)

fact_cdc_leading_cause_death = Table(
    "cdc_leading_cause_death",
    SQLModel.metadata,
    Column("dataset_key", Text, ForeignKey("fact.cdc_mortality_release.dataset_key", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("year", SmallInteger),
    Column("icd113_cause_name", Text),
    Column("cause_name", Text),
    Column("state_name", Text),
    Column("deaths", Integer),
    Column("age_adjusted_rate", Numeric(10, 2)),
    Index("cdc_leading_cause_state_year_idx", "state_name", "year"),
    schema="fact",
    comment="NCHS Leading Causes of Death by state and year (data.cdc.gov bi63-dtpu).",
)

fact_cdc_weekly_death = Table(
    "cdc_weekly_death",
    SQLModel.metadata,
    Column("dataset_key", Text, ForeignKey("fact.cdc_mortality_release.dataset_key", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("jurisdiction", Text),
    Column("week_ending_date", Date),
    Column("state_abbreviation", Text),
    Column("mmwr_year", SmallInteger),
    Column("mmwr_week", SmallInteger),
    Column("cause_group", Text),
    Column("number_of_deaths", Integer),
    Column("cause_subgroup", Text),
    Column("time_period", Text),
    Column("suppress", Text),
    Column("note", Text),
    Column("average_number_of_deaths", Numeric(12, 2)),
    Column("diff_2015_2019_to_2020", Numeric(12, 2)),
    Column("pct_diff_2015_2019_to_2020", Numeric(10, 2)),
    Column("estimate_type", Text),
    Index("cdc_weekly_death_state_date_idx", "state_abbreviation", "week_ending_date"),
    schema="fact",
    comment="NCHS Weekly Counts of Death by jurisdiction and select causes (data.cdc.gov u6jv-9ijr).",
)

fact_cdc_life_expectancy_tract = Table(
    "cdc_life_expectancy_tract",
    SQLModel.metadata,
    Column("dataset_key", Text, ForeignKey("fact.cdc_mortality_release.dataset_key", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("state_name", Text),
    Column("county_name", Text),
    Column("tract_geoid", Text),
    Column("life_expectancy", Numeric(6, 2)),
    Column("life_expectancy_range", Text),
    Column("standard_error", Numeric(8, 4)),
    Index("cdc_life_expectancy_tract_geoid_idx", "tract_geoid", postgresql_where=text("tract_geoid IS NOT NULL")),
    schema="fact",
    comment="U.S. Life Expectancy at Birth by state and census tract, 2010-2015 (data.cdc.gov 5h56-n989).",
)

fact_epa_sdwa_snapshot = Table(
    "epa_sdwa_snapshot",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), primary_key=True),
    Column("source_url", Text, nullable=False),
    Column("ref_code_count", Integer, nullable=False, server_default=text("0")),
    Column("ref_ansi_count", Integer, nullable=False, server_default=text("0")),
    Column("pws_count", Integer, nullable=False, server_default=text("0")),
    Column("geo_area_count", Integer, nullable=False, server_default=text("0")),
    Column("service_area_count", Integer, nullable=False, server_default=text("0")),
    Column("facility_count", Integer, nullable=False, server_default=text("0")),
    Column("event_count", Integer, nullable=False, server_default=text("0")),
    Column("lcr_sample_count", Integer, nullable=False, server_default=text("0")),
    Column("pn_violation_count", Integer, nullable=False, server_default=text("0")),
    Column("site_visit_count", Integer, nullable=False, server_default=text("0")),
    Column("violation_count", Integer, nullable=False, server_default=text("0")),
    Column("total_row_count", BigInteger, nullable=False, server_default=text("0")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    schema="fact",
    comment="One retained download of EPA SDWA_latest_downloads.zip (all 11 published CSVs).",
)

fact_epa_sdwa_ref_code = Table(
    "epa_sdwa_ref_code",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_sdwa_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("value_type", Text),
    Column("value_code", Text),
    Column("value_description", Text),
    schema="fact",
)

fact_epa_sdwa_ref_ansi = Table(
    "epa_sdwa_ref_ansi",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_sdwa_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("ansi_state_code", Text),
    Column("ansi_entity_code", Text),
    Column("ansi_name", Text),
    Column("state_code", Text),
    schema="fact",
)

fact_epa_sdwa_pws = Table(
    "epa_sdwa_pws",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_sdwa_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("submission_year_quarter", Text),
    Column("pwsid", Text, nullable=False),
    Column("pws_name", Text),
    Column("primacy_agency_code", Text),
    Column("epa_region", Text),
    Column("pws_activity_code", Text),
    Column("pws_deactivation_date", Date),
    Column("pws_type_code", Text),
    Column("dbpr_schedule_cat_code", Text),
    Column("cds_id", Text),
    Column("gw_sw_code", Text),
    Column("lt2_schedule_cat_code", Text),
    Column("owner_type_code", Text),
    Column("population_served_count", BigInteger),
    Column("pop_cat_2_code", Text),
    Column("pop_cat_3_code", Text),
    Column("pop_cat_4_code", Text),
    Column("pop_cat_5_code", Text),
    Column("pop_cat_11_code", Text),
    Column("primacy_type", Text),
    Column("primary_source_code", Text),
    Column("is_grant_eligible_ind", Text),
    Column("is_wholesaler_ind", Text),
    Column("is_school_or_daycare_ind", Text),
    Column("service_connections_count", BigInteger),
    Column("submission_status_code", Text),
    Column("org_name", Text),
    Column("admin_name", Text),
    Column("email_addr", Text),
    Column("phone_number", Text),
    Column("phone_ext_number", Text),
    Column("fax_number", Text),
    Column("alt_phone_number", Text),
    Column("address_line1", Text),
    Column("address_line2", Text),
    Column("city_name", Text),
    Column("zip_code", Text),
    Column("country_code", Text),
    Column("first_reported_date", Date),
    Column("last_reported_date", Date),
    Column("state_code", Text),
    Column("source_water_protection_code", Text),
    Column("source_protection_begin_date", Date),
    Column("outstanding_performer", Text),
    Column("outstanding_perform_begin_date", Date),
    Column("reduced_rtcr_monitoring", Text),
    Column("reduced_monitoring_begin_date", Date),
    Column("reduced_monitoring_end_date", Date),
    Column("seasonal_startup_system", Text),
    Index("epa_sdwa_pws_pwsid_idx", "pwsid"),
    Index("epa_sdwa_pws_state_zip_idx", "state_code", "zip_code"),
    schema="fact",
)

fact_epa_sdwa_geo_area = Table(
    "epa_sdwa_geo_area",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_sdwa_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("submission_year_quarter", Text),
    Column("pwsid", Text, nullable=False),
    Column("geo_id", Text),
    Column("area_type_code", Text),
    Column("tribal_code", Text),
    Column("state_served", Text),
    Column("ansi_entity_code", Text),
    Column("zip_code_served", Text),
    Column("city_served", Text),
    Column("county_served", Text),
    Column("last_reported_date", Date),
    Index("epa_sdwa_geo_area_pwsid_idx", "pwsid"),
    Index("epa_sdwa_geo_area_state_county_idx", "state_served", "county_served"),
    schema="fact",
)

fact_epa_sdwa_service_area = Table(
    "epa_sdwa_service_area",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_sdwa_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("submission_year_quarter", Text),
    Column("pwsid", Text, nullable=False),
    Column("service_area_type_code", Text),
    Column("is_primary_service_area_code", Text),
    Column("first_reported_date", Date),
    Column("last_reported_date", Date),
    Index("epa_sdwa_service_area_pwsid_idx", "pwsid"),
    schema="fact",
)

fact_epa_sdwa_facility = Table(
    "epa_sdwa_facility",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_sdwa_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("submission_year_quarter", Text),
    Column("pwsid", Text, nullable=False),
    Column("facility_id", Text),
    Column("facility_name", Text),
    Column("state_facility_id", Text),
    Column("facility_activity_code", Text),
    Column("facility_deactivation_date", Date),
    Column("facility_type_code", Text),
    Column("submission_status_code", Text),
    Column("is_source_ind", Text),
    Column("water_type_code", Text),
    Column("availability_code", Text),
    Column("seller_treatment_code", Text),
    Column("seller_pwsid", Text),
    Column("seller_pws_name", Text),
    Column("filtration_status_code", Text),
    Column("is_source_treated_ind", Text),
    Column("first_reported_date", Date),
    Column("last_reported_date", Date),
    Index("epa_sdwa_facility_pwsid_idx", "pwsid"),
    schema="fact",
)

fact_epa_sdwa_event = Table(
    "epa_sdwa_event",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_sdwa_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("submission_year_quarter", Text),
    Column("pwsid", Text, nullable=False),
    Column("event_schedule_id", Text),
    Column("event_end_date", Date),
    Column("event_actual_date", Date),
    Column("event_comments_text", Text),
    Column("event_milestone_code", Text),
    Column("event_reason_code", Text),
    Column("first_reported_date", Date),
    Column("last_reported_date", Date),
    Index("epa_sdwa_event_pwsid_idx", "pwsid"),
    schema="fact",
)

fact_epa_sdwa_lcr_sample = Table(
    "epa_sdwa_lcr_sample",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_sdwa_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("submission_year_quarter", Text),
    Column("pwsid", Text, nullable=False),
    Column("sample_id", Text),
    Column("sampling_end_date", Date),
    Column("sampling_start_date", Date),
    Column("reconciliation_id", Text),
    Column("sample_first_reported_date", Date),
    Column("sample_last_reported_date", Date),
    Column("sar_id", Text),
    Column("contaminant_code", Text),
    Column("result_sign_code", Text),
    Column("sample_measure", Numeric(18, 6)),
    Column("unit_of_measure", Text),
    Column("sar_first_reported_date", Date),
    Column("sar_last_reported_date", Date),
    Index("epa_sdwa_lcr_sample_pwsid_idx", "pwsid"),
    Index("epa_sdwa_lcr_sample_contaminant_idx", "contaminant_code"),
    schema="fact",
)

fact_epa_sdwa_pn_violation = Table(
    "epa_sdwa_pn_violation",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_sdwa_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("submission_year_quarter", Text),
    Column("pwsid", Text, nullable=False),
    Column("pn_violation_id", Text),
    Column("related_violation_id", Text),
    Column("compl_per_begin_date", Date),
    Column("compl_per_end_date", Date),
    Column("non_compl_per_begin_date", Date),
    Column("non_compl_per_end_date", Date),
    Column("violation_code", Text),
    Column("contaminant_code", Text),
    Column("first_reported_date", Date),
    Column("last_reported_date", Date),
    Index("epa_sdwa_pn_violation_pwsid_idx", "pwsid"),
    schema="fact",
)

fact_epa_sdwa_site_visit = Table(
    "epa_sdwa_site_visit",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_sdwa_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("submission_year_quarter", Text),
    Column("pwsid", Text, nullable=False),
    Column("visit_id", Text),
    Column("visit_date", Date),
    Column("agency_type_code", Text),
    Column("visit_reason_code", Text),
    Column("management_ops_eval_code", Text),
    Column("source_water_eval_code", Text),
    Column("security_eval_code", Text),
    Column("pumps_eval_code", Text),
    Column("other_eval_code", Text),
    Column("compliance_eval_code", Text),
    Column("data_verification_eval_code", Text),
    Column("treatment_eval_code", Text),
    Column("finished_water_stor_eval_code", Text),
    Column("distribution_eval_code", Text),
    Column("financial_eval_code", Text),
    Column("visit_comments", Text),
    Column("first_reported_date", Date),
    Column("last_reported_date", Date),
    Index("epa_sdwa_site_visit_pwsid_idx", "pwsid"),
    schema="fact",
)

fact_epa_sdwa_violation = Table(
    "epa_sdwa_violation",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_sdwa_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("submission_year_quarter", Text),
    Column("pwsid", Text, nullable=False),
    Column("violation_id", Text),
    Column("facility_id", Text),
    Column("compl_per_begin_date", Date),
    Column("compl_per_end_date", Date),
    Column("non_compl_per_begin_date", Date),
    Column("non_compl_per_end_date", Date),
    Column("pws_deactivation_date", Date),
    Column("violation_code", Text),
    Column("violation_category_code", Text),
    Column("is_health_based_ind", Text),
    Column("contaminant_code", Text),
    Column("viol_measure", Numeric(18, 6)),
    Column("unit_of_measure", Text),
    Column("federal_mcl", Text),
    Column("state_mcl", Text),
    Column("is_major_viol_ind", Text),
    Column("severity_ind_cnt", Integer),
    Column("calculated_rtc_date", Date),
    Column("violation_status", Text),
    Column("public_notification_tier", Text),
    Column("calculated_pub_notif_tier", Text),
    Column("viol_originator_code", Text),
    Column("sample_result_id", Text),
    Column("corrective_action_id", Text),
    Column("rule_code", Text),
    Column("rule_group_code", Text),
    Column("rule_family_code", Text),
    Column("viol_first_reported_date", Date),
    Column("viol_last_reported_date", Date),
    Column("enforcement_id", Text),
    Column("enforcement_date", Date),
    Column("enforcement_action_type_code", Text),
    Column("enf_action_category", Text),
    Column("enf_originator_code", Text),
    Column("enf_first_reported_date", Date),
    Column("enf_last_reported_date", Date),
    Index("epa_sdwa_violation_pwsid_idx", "pwsid"),
    Index("epa_sdwa_violation_contaminant_idx", "contaminant_code"),
    Index("epa_sdwa_violation_health_idx", "is_health_based_ind", postgresql_where=text("is_health_based_ind = 'Y'")),
    schema="fact",
)

fact_epa_tri_snapshot = Table(
    "epa_tri_snapshot",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), primary_key=True),
    Column("reporting_year", SmallInteger, nullable=False),
    Column("epa_version_date", Text),
    Column("source_url", Text, nullable=False),
    Column("file_count", Integer, nullable=False, server_default=text("0")),
    Column("total_row_count", BigInteger, nullable=False, server_default=text("0")),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Index("epa_tri_snapshot_year_idx", "reporting_year"),
    schema="fact",
)

fact_epa_tri_file = Table(
    "epa_tri_file",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_tri_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("file_type", Text, primary_key=True),
    Column("member_name", Text, nullable=False),
    Column("header_count", Integer, nullable=False),
    Column("row_count", BigInteger, nullable=False, server_default=text("0")),
    Column("epa_stamp", Text),
    Column("headers", JSONB, nullable=False),
    Column("notes", Text),
    schema="fact",
)

fact_epa_tri_record = Table(
    "epa_tri_record",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.epa_tri_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("reporting_year", SmallInteger, nullable=False),
    Column("file_type", Text, primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("form_type", Text),
    Column("trifid", Text),
    Column("document_control_number", Text),
    Column("facility_name", Text),
    Column("city", Text),
    Column("county", Text),
    Column("state", Text),
    Column("zip_code", Text),
    Column("latitude", Float(precision=53)),
    Column("longitude", Float(precision=53)),
    Column("primary_naics", Text),
    Column("cas_number", Text),
    Column("tri_chem_id", Text),
    Column("chemical_name", Text),
    Column("parent_company_name", Text),
    Column("payload", JSONB, nullable=False),
    Index("epa_tri_record_year_type_idx", "reporting_year", "file_type"),
    Index("epa_tri_record_trifid_idx", "trifid", postgresql_where=text("trifid IS NOT NULL")),
    Index("epa_tri_record_state_zip_idx", "state", "zip_code", postgresql_where=text("state IS NOT NULL")),
    Index("epa_tri_record_cas_idx", "cas_number", postgresql_where=text("cas_number IS NOT NULL")),
    Index("epa_tri_record_dcn_idx", "document_control_number", postgresql_where=text("document_control_number IS NOT NULL")),
    schema="fact",
)

fact_doj_fara_snapshot = Table(
    "doj_fara_snapshot",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), primary_key=True),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("registrant_count", Integer, nullable=False, server_default=text("0")),
    Column("foreign_principal_count", Integer, nullable=False, server_default=text("0")),
    Column("short_form_count", Integer, nullable=False, server_default=text("0")),
    Column("document_count", Integer, nullable=False, server_default=text("0")),
    Column("total_row_count", BigInteger, nullable=False, server_default=text("0")),
    Column("shifted_row_count", Integer, nullable=False, server_default=text("0")),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    schema="fact",
)

fact_doj_fara_registrant = Table(
    "doj_fara_registrant",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.doj_fara_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("registration_number", Text),
    Column("registration_date", Date),
    Column("termination_date", Date),
    Column("name", Text),
    Column("business_name", Text),
    Column("address_1", Text),
    Column("address_2", Text),
    Column("city", Text),
    Column("state", Text),
    Column("zip", Text),
    Column("raw_record", JSONB),
    Index("doj_fara_registrant_reg_idx", "registration_number"),
    schema="fact",
)

fact_doj_fara_foreign_principal = Table(
    "doj_fara_foreign_principal",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.doj_fara_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("foreign_principal_termination_date", Date),
    Column("foreign_principal", Text),
    Column("foreign_principal_registration_date", Date),
    Column("country_represented", Text),
    Column("registration_number", Text),
    Column("registrant_date", Date),
    Column("registrant_name", Text),
    Column("address_1", Text),
    Column("address_2", Text),
    Column("city", Text),
    Column("state", Text),
    Column("zip", Text),
    Column("raw_record", JSONB),
    Index("doj_fara_fp_reg_idx", "registration_number"),
    Index("doj_fara_fp_country_idx", "country_represented"),
    schema="fact",
)

fact_doj_fara_short_form = Table(
    "doj_fara_short_form",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.doj_fara_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("short_form_termination_date", Date),
    Column("short_form_date", Date),
    Column("short_form_last_name", Text),
    Column("short_form_first_name", Text),
    Column("registration_number", Text),
    Column("registration_date", Date),
    Column("registrant_name", Text),
    Column("address_1", Text),
    Column("address_2", Text),
    Column("city", Text),
    Column("state", Text),
    Column("zip", Text),
    Column("raw_record", JSONB),
    Index("doj_fara_sf_reg_idx", "registration_number"),
    schema="fact",
)

fact_doj_fara_document = Table(
    "doj_fara_document",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), ForeignKey("fact.doj_fara_snapshot.snapshot_id", ondelete="CASCADE"), primary_key=True),
    Column("row_number", Integer, primary_key=True),
    Column("date_stamped", Date),
    Column("registrant_name", Text),
    Column("registration_number", Text),
    Column("document_type", Text),
    Column("short_form_name", Text),
    Column("foreign_principal_name", Text),
    Column("foreign_principal_country", Text),
    Column("url", Text),
    Column("raw_record", JSONB),
    Index("doj_fara_doc_reg_idx", "registration_number"),
    Index("doj_fara_doc_country_idx", "foreign_principal_country"),
    schema="fact",
)

fact_epa_tri_facility_geography = Table(
    "epa_tri_facility_geography",
    SQLModel.metadata,
    Column("trifid", Text, primary_key=True),
    Column("state", Text),
    Column("county", Text),
    Column("zip_code", Text),
    Column("latitude", Float),
    Column("longitude", Float),
    Column("county_geography_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.geography.geography_id")),
    Column("county_geoid", Text),
    Column("county_vintage", Integer),
    Column("state_fips", Text),
    Column("district_geography_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.geography.geography_id")),
    Column("district_geoid", Text),
    Column("district_vintage", Integer),
    Column("match_method", Text, nullable=False),
    Column("linked_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint(
        "match_method IN ('point_in_polygon', 'missing_coords', 'unmatched')",
        name="epa_tri_facility_geography_match_method_check",
    ),
    Index("epa_tri_facility_geo_county_idx", "county_geoid", postgresql_where=text("county_geoid IS NOT NULL")),
    Index("epa_tri_facility_geo_district_idx", "district_geoid", postgresql_where=text("district_geoid IS NOT NULL")),
    Index("epa_tri_facility_geo_state_fips_idx", "state_fips", postgresql_where=text("state_fips IS NOT NULL")),
    schema="fact",
)

fact_zip_geography_anchor = Table(
    "zip_geography_anchor",
    SQLModel.metadata,
    Column("zip5", Text, primary_key=True),
    Column("zcta_geography_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.geography.geography_id")),
    Column("zcta_vintage", Integer),
    Column("county_geography_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.geography.geography_id")),
    Column("county_geoid", Text),
    Column("county_vintage", Integer),
    Column("state_fips", Text),
    Column("district_geography_id", PostgreSQLUUID(as_uuid=True), ForeignKey("core.geography.geography_id")),
    Column("district_geoid", Text),
    Column("district_vintage", Integer),
    Column("match_method", Text, nullable=False),
    Column(
        "note",
        Text,
        nullable=False,
        server_default=text(
            "'Approximate centroid assignment; ZIPs/ZCTAs may span multiple counties or districts.'"
        ),
    ),
    Column("linked_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("zip5 ~ '^[0-9]{5}$'", name="zip_geography_anchor_zip5_check"),
    CheckConstraint(
        "match_method IN ('zcta_centroid_in_polygon', 'unmatched')",
        name="zip_geography_anchor_match_method_check",
    ),
    Index("zip_geography_anchor_county_idx", "county_geoid", postgresql_where=text("county_geoid IS NOT NULL")),
    Index("zip_geography_anchor_district_idx", "district_geoid", postgresql_where=text("district_geoid IS NOT NULL")),
    Index("zip_geography_anchor_state_fips_idx", "state_fips", postgresql_where=text("state_fips IS NOT NULL")),
    schema="fact",
)

fact_cbo_open_data_snapshot = Table(
    "cbo_open_data_snapshot",
    SQLModel.metadata,
    Column("snapshot_id", PostgreSQLUUID(as_uuid=True), primary_key=True),
    Column("source_run_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.run.run_id"), nullable=False),
    Column("catalog_generated_at", Text),
    Column("dataset_count", Integer, nullable=False, server_default=text("0")),
    Column("file_count", Integer, nullable=False, server_default=text("0")),
    Column("series_row_count", BigInteger, nullable=False, server_default=text("0")),
    Column("spending_account_row_count", BigInteger, nullable=False, server_default=text("0")),
    Column("total_row_count", BigInteger, nullable=False, server_default=text("0")),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    schema="fact",
)

fact_cbo_open_data_file = Table(
    "cbo_open_data_file",
    SQLModel.metadata,
    Column("file_id", PostgreSQLUUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column(
        "snapshot_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("fact.cbo_open_data_snapshot.snapshot_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("dataset_identifier", Text, nullable=False),
    Column("publication_id", Text),
    Column("vintage", Text, nullable=False),
    Column("file_type", Text),
    Column("file_name", Text, nullable=False),
    Column("download_url", Text, nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    Column("row_count", Integer, nullable=False, server_default=text("0")),
    Column("loaded_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Index("cbo_open_data_file_snap_ds_idx", "snapshot_id", "dataset_identifier", "vintage"),
    schema="fact",
)

fact_cbo_open_data_observation = Table(
    "cbo_open_data_observation",
    SQLModel.metadata,
    Column(
        "snapshot_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("fact.cbo_open_data_snapshot.snapshot_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "file_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("fact.cbo_open_data_file.file_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("row_number", Integer, primary_key=True),
    Column("dataset_identifier", Text, nullable=False),
    Column("vintage", Text, nullable=False),
    Column("file_type", Text),
    Column("period_text", Text, nullable=False),
    Column("period_year", SmallInteger),
    Column("variable", Text, nullable=False),
    Column("value_num", Float),
    Column("value_text", Text),
    Column("raw_record", JSONB, nullable=False),
    Index("cbo_obs_ds_vintage_year_idx", "dataset_identifier", "vintage", "period_year"),
    Index("cbo_obs_variable_year_idx", "variable", "period_year"),
    schema="fact",
)

fact_cbo_spending_account_projection = Table(
    "cbo_spending_account_projection",
    SQLModel.metadata,
    Column(
        "snapshot_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("fact.cbo_open_data_snapshot.snapshot_id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "file_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("fact.cbo_open_data_file.file_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("row_number", Integer, primary_key=True),
    Column("vintage", Text, nullable=False),
    Column("period_text", Text, nullable=False),
    Column("fiscal_year", SmallInteger),
    Column("tin", Text),
    Column("title", Text),
    Column("disc_or_mand", Text),
    Column("category", Text),
    Column("agency", Text),
    Column("bureau", Text),
    Column("function_code", Text),
    Column("subfunction_code", Text),
    Column("off_budget", Text),
    Column("budget_authority_millions", Float),
    Column("outlays_millions", Float),
    Column("raw_record", JSONB, nullable=False),
    Index("cbo_spend_tin_fy_idx", "tin", "fiscal_year", postgresql_where=text("tin IS NOT NULL")),
    Index("cbo_spend_agency_fy_idx", "agency", "fiscal_year", postgresql_where=text("agency IS NOT NULL")),
    Index("cbo_spend_func_fy_idx", "function_code", "fiscal_year", postgresql_where=text("function_code IS NOT NULL")),
    Index("cbo_spend_vintage_fy_idx", "vintage", "fiscal_year"),
    schema="fact",
)

def federal_award_tables() -> tuple[Table, Table, Table, Table]:
    """Return the federal award fact table, its agency names, its recipients by year and its code names."""
    return fact_federal_award_year, fact_federal_award_agency, fact_federal_award_recipient_year, fact_federal_award_code


def award_district_total_table():
    """Return the award district total fact table."""
    return fact_award_district_total


def acs_table_row_table():
    """Return the packed ACS table-row fact table (ADR-0006)."""
    return fact_acs_table_row


fact_decennial_dhc_value = Table(
    "decennial_dhc_value",
    SQLModel.metadata,
    Column(
        "dhc_value_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("release_year", Integer, nullable=False),
    Column(
        "geography_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.geography.geography_id"),
        nullable=False,
    ),
    Column("table_id", Text, nullable=False),
    Column("variable_id", Text, nullable=False),
    Column("value", BigInteger),
    Column(
        "source_artifact_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.artifact.artifact_id"),
        nullable=False,
    ),
    Column("source_member", Text, nullable=False),
    Column("source_ordinal", BigInteger, nullable=False),
    UniqueConstraint(
        "source_artifact_id", "source_member", "source_ordinal", "variable_id"
    ),
    Index(
        "dhc_value_lookup_idx",
        "release_year",
        "geography_id",
        "table_id",
        "variable_id",
    ),
    schema="fact",
)


def decennial_dhc_value_table():
    """Return the Alembic-adopted decennial DHC value fact table."""
    return fact_decennial_dhc_value


core_instrument = Table(
    "instrument",
    SQLModel.metadata,
    Column(
        "instrument_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("instrument_type", Text, nullable=False),
    Column("name", Text),
    Column("currency", Text),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    schema="core",
    comment="Empty on purpose: no loaded source identifies securities yet. Kept because disclosures may later need an identifier for a security (docs/adr/0002-schema-invariants.md).",
)


core_instrument_symbol = Table(
    "instrument_symbol",
    SQLModel.metadata,
    Column(
        "instrument_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.instrument.instrument_id"),
        nullable=False,
    ),
    Column("symbol", Text, primary_key=True),
    Column("exchange", Text, primary_key=True, server_default=text("''")),
    Column("valid_from", Date, primary_key=True, nullable=False),
    Column("valid_to", Date),
    schema="core",
    comment="Empty on purpose: ticker symbols of core.instrument, which is empty too. Kept because disclosures may later need an identifier for a security (docs/adr/0002-schema-invariants.md).",
)


fact_market_bar = Table(
    "market_bar",
    SQLModel.metadata,
    Column(
        "instrument_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.instrument.instrument_id"),
        primary_key=True,
    ),
    Column("trade_date", Date, primary_key=True),
    Column("interval", Text, primary_key=True, server_default=text("'1d'")),
    Column("open", Numeric),
    Column("high", Numeric),
    Column("low", Numeric),
    Column("close", Numeric),
    Column("adjusted_close", Numeric),
    Column("volume", Numeric),
    Column(
        "source_payload_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("ingest.raw_payload.payload_id"),
        nullable=False,
    ),
    schema="fact",
    comment="Empty on purpose: market prices are not loaded. Kept with core.instrument (docs/adr/0002-schema-invariants.md).",
)


def instrument_table():
    """Return the Alembic-adopted canonical financial-instrument table."""
    return core_instrument


def instrument_symbol_table():
    """Return Alembic-adopted stable instrument symbols."""
    return core_instrument_symbol


def market_bar_table():
    """Return the Alembic-adopted market-bar fact table."""
    return fact_market_bar


core_document_chunk = Table(
    "document_chunk",
    SQLModel.metadata,
    Column(
        "chunk_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column(
        "document_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.document.document_id"),
        nullable=False,
    ),
    Column("ordinal", Integer, nullable=False),
    Column("text", Text, nullable=False),
    Column("token_count", Integer),
    Column("checksum_sha256", Text, nullable=False),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint("ordinal >= 0", name="document_chunk_ordinal_check"),
    UniqueConstraint("document_id", "ordinal"),
    UniqueConstraint("document_id", "checksum_sha256"),
    Index(
        "document_chunk_text_fts_idx",
        text("to_tsvector('english', text)"),
        postgresql_using="gin",
    ),
    schema="core",
)


core_embedding = Table(
    "embedding",
    SQLModel.metadata,
    Column(
        "embedding_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column(
        "chunk_id",
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("core.document_chunk.chunk_id"),
        nullable=False,
    ),
    Column("model", Text, nullable=False),
    Column("dimensions", Integer, nullable=False),
    Column("vector_values", ARRAY(REAL), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    CheckConstraint("dimensions > 0", name="embedding_dimensions_check"),
    CheckConstraint("cardinality(vector_values) = dimensions", name="embedding_check"),
    UniqueConstraint("chunk_id", "model"),
    schema="core",
    comment="Empty on purpose: waits for the search of bill text by meaning (docs/adr/0016-pgvector-hnsw-hybrid-rag.md). Word search uses core.document_chunk.",
)


def document_chunk_table():
    """Return the Alembic-adopted canonical document-chunk table."""
    return core_document_chunk


def embedding_table():
    """Return the Alembic-adopted portable embedding table."""
    return core_embedding


# Written from inventory/corrections by ``research-db apply-corrections`` (ADR 0018).
core_known_error = Table(
    "known_error",
    SQLModel.metadata,
    Column("error_id", Text, primary_key=True),
    Column("dataset_id", Text, nullable=False),
    Column("record", Text, nullable=False),
    Column("published", Text, nullable=False),
    Column("correct", Text, nullable=False),
    Column("evidence", ARRAY(Text), nullable=False),
    Column("note", Text),
    Column("found_on", Date, nullable=False),
    Column("reported", Text),
    schema="core",
    comment="Errors that publishers printed. The rows in other tables stay as published; this says what the better source says (inventory/corrections/known_errors.yaml).",
)

core_person_double = Table(
    "person_double",
    SQLModel.metadata,
    Column("joined_id", Text, primary_key=True),
    Column("kept_id", Text, nullable=False),
    Column("state", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("outside_source", Text),
    Column("source_was", Text),
    Column("reason", Text),
    CheckConstraint("status IN ('confirmed', 'likely', 'review')", name="person_double_status_check"),
    schema="core",
    comment="State politicians for whom OpenStates once had two or more records. Only confirmed ones are joined here; the others may still be two rows in core.person.",
)
