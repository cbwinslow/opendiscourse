"""SQLModel mappings for the Alembic-owned ``catalog`` schema."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import Field, SQLModel


def _json_object_column() -> Column[dict[str, Any]]:
    """Return the canonical non-null JSON object column used by catalog rows."""
    return Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb"))


_timestamp = DateTime(timezone=True)

# ``catalog.resource`` preserves a foreign key to immutable ingest evidence.
# ``ingest.artifact`` is adopted by Alembic alongside catalog provenance.
_artifact = Table(
    "artifact",
    SQLModel.metadata,
    Column(
        "artifact_id",
        PostgreSQLUUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    ),
    Column("dataset_id", Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False),
    Column("remote_url", Text, nullable=False),
    Column("local_path", Text, nullable=False),
    Column("artifact_key", Text, nullable=False),
    Column("artifact_version", Integer, nullable=False, server_default=text("1")),
    Column("period_start", Date),
    Column("period_end", Date),
    Column("content_type", Text),
    Column("bytes_downloaded", BigInteger),
    Column("checksum_sha256", Text),
    Column("status", Text, nullable=False),
    Column("discovered_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("downloaded_at", DateTime(timezone=True)),
    Column("loaded_at", DateTime(timezone=True)),
    Column("metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("error_message", Text),
    UniqueConstraint(
        "dataset_id",
        "artifact_key",
        "artifact_version",
        name="artifact_dataset_id_artifact_key_version_key",
    ),
    CheckConstraint(
        "status IN ('planned', 'downloading', 'downloaded', 'loaded', 'failed', 'skipped')",
        name="artifact_status_check",
    ),
    Index("artifact_dataset_status_idx", "dataset_id", "status"),
    schema="ingest",
)


def artifact_table() -> Table:
    """Return the Alembic-adopted immutable artifact evidence table."""
    return _artifact


class Provider(SQLModel, table=True):
    """An upstream organization that publishes one or more datasets."""

    __tablename__ = "provider"
    __table_args__ = {"schema": "catalog"}

    provider_id: str = Field(sa_column=Column(Text, primary_key=True))
    name: str = Field(sa_column=Column(Text, nullable=False))
    base_url: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )


class Dataset(SQLModel, table=True):
    """A registered dataset and its operational metadata."""

    __tablename__ = "dataset"
    __table_args__ = {"schema": "catalog"}

    dataset_id: str = Field(sa_column=Column(Text, primary_key=True))
    provider_id: str = Field(
        sa_column=Column(
            Text, ForeignKey("catalog.provider.provider_id"), nullable=False
        )
    )
    title: str = Field(sa_column=Column(Text, nullable=False))
    access_method: str | None = Field(default=None, sa_column=Column(Text))
    grain_description: str | None = Field(default=None, sa_column=Column(Text))
    refresh_cadence: str | None = Field(default=None, sa_column=Column(Text))
    priority: int | None = Field(default=None, sa_column=Column(SmallInteger))
    active: bool = Field(
        default=True, sa_column=Column(Boolean, nullable=False, server_default=text("true"))
    )
    metadata_: dict[str, Any] = Field(
        default_factory=dict, sa_column=_json_object_column()
    )
    created_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )
    updated_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )


class DatasetField(SQLModel, table=True):
    """A versioned field definition published by a dataset."""

    __tablename__ = "dataset_field"
    __table_args__ = {"schema": "catalog"}

    dataset_id: str = Field(
        sa_column=Column(
            Text, ForeignKey("catalog.dataset.dataset_id"), primary_key=True
        )
    )
    field_id: str = Field(sa_column=Column(Text, primary_key=True))
    valid_from: date = Field(sa_column=Column(Date, primary_key=True, nullable=False))
    label: str | None = Field(default=None, sa_column=Column(Text))
    data_type: str | None = Field(default=None, sa_column=Column(Text))
    description: str | None = Field(default=None, sa_column=Column(Text))
    valid_to: date | None = Field(default=None, sa_column=Column(Date))
    metadata_: dict[str, Any] = Field(
        default_factory=dict, sa_column=_json_object_column()
    )
    source_artifact_id: UUID | None = Field(
        default=None,
        sa_column=Column(
            PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")
        ),
    )
    source_ordinal: int | None = Field(default=None, sa_column=Column(BigInteger))


class Plan(SQLModel, table=True):
    """A reviewed ingestion contract registered from the version-controlled plan inventory."""

    __tablename__ = "plan"
    __table_args__ = {"schema": "catalog"}

    plan_id: str = Field(sa_column=Column(Text, primary_key=True))
    dataset_id: str = Field(
        sa_column=Column(Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False)
    )
    handler: str = Field(sa_column=Column(Text, nullable=False))
    cadence: str = Field(sa_column=Column(Text, nullable=False))
    enabled: bool = Field(
        default=True, sa_column=Column(Boolean, nullable=False, server_default=text("true"))
    )
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column("parameters", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    )
    metadata_: dict[str, Any] = Field(default_factory=dict, sa_column=_json_object_column())
    updated_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )


class Discovery(SQLModel, table=True):
    """Durable resumable state for one provider metadata-discovery workflow."""

    __tablename__ = "discovery"
    __table_args__ = (
        CheckConstraint(
            "state IN ('idle', 'running', 'paused', 'complete', 'failed')",
            name="discovery_state_check",
        ),
        {"schema": "catalog"},
    )

    discovery_id: str = Field(sa_column=Column(Text, primary_key=True))
    dataset_id: str = Field(
        sa_column=Column(Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False)
    )
    state: str = Field(
        default="idle", sa_column=Column(Text, nullable=False, server_default=text("'idle'"))
    )
    cursor: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column("cursor", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    )
    statistics: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column("statistics", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    )
    error_message: str | None = Field(default=None, sa_column=Column(Text))
    started_at: datetime | None = Field(default=None, sa_column=Column(_timestamp))
    finished_at: datetime | None = Field(default=None, sa_column=Column(_timestamp))
    updated_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )
class Resource(SQLModel, table=True):
    """A provider-published resource available for discovery or selection."""

    __tablename__ = "resource"
    __table_args__ = (
        Index("resource_search_idx", "dataset_id", "release_year", "resource_type"),
        Index(
            "resource_title_trgm_idx",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
        Index(
            "resource_fts_idx",
            text(
                "to_tsvector('english', coalesce(resource_key, '') || ' ' || "
                "coalesce(title, '') || ' ' || coalesce(summary, '') || ' ' || "
                "coalesce(universe, '') || ' ' || coalesce(resource_type, '') || ' ' || "
                "coalesce(metadata::text, ''))"
            ),
            postgresql_using="gin",
        ),
        UniqueConstraint("dataset_id", "resource_key"),
        {"schema": "catalog"},
    )

    resource_id: UUID | None = Field(
        default=None,
        sa_column=Column(
            PostgreSQLUUID(as_uuid=True),
            primary_key=True,
            server_default=text("gen_random_uuid()"),
        ),
    )
    dataset_id: str = Field(
        sa_column=Column(
            Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False
        )
    )
    resource_key: str = Field(sa_column=Column(Text, nullable=False))
    resource_type: str = Field(sa_column=Column(Text, nullable=False))
    title: str = Field(sa_column=Column(Text, nullable=False))
    summary: str | None = Field(default=None, sa_column=Column(Text))
    universe: str | None = Field(default=None, sa_column=Column(Text))
    release_year: int | None = Field(default=None, sa_column=Column(Integer))
    metadata_: dict[str, Any] = Field(
        default_factory=dict, sa_column=_json_object_column()
    )
    source_artifact_id: UUID | None = Field(
        default=None,
        sa_column=Column(
            PostgreSQLUUID(as_uuid=True),
            ForeignKey("ingest.artifact.artifact_id"),
            nullable=True,
        ),
    )
    discovered_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )
    updated_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )


class ResourceField(SQLModel, table=True):
    """A field within one provider-published catalog resource."""

    __tablename__ = "resource_field"
    __table_args__ = {"schema": "catalog"}

    resource_id: UUID = Field(
        sa_column=Column(
            PostgreSQLUUID(as_uuid=True),
            ForeignKey("catalog.resource.resource_id", ondelete="CASCADE"),
            primary_key=True,
        )
    )
    field_key: str = Field(sa_column=Column(Text, primary_key=True))
    label: str | None = Field(default=None, sa_column=Column(Text))
    description: str | None = Field(default=None, sa_column=Column(Text))
    data_type: str | None = Field(default=None, sa_column=Column(Text))
    metadata_: dict[str, Any] = Field(
        default_factory=dict, sa_column=_json_object_column()
    )
    discovered_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )


class Basket(SQLModel, table=True):
    """A reviewed set of catalog resources selected for a proposed workflow."""

    __tablename__ = "basket"
    __table_args__ = (
        CheckConstraint(
            "state IN ('draft', 'review', 'approved', 'archived')",
            name="basket_state_check",
        ),
        {"schema": "catalog"},
    )

    basket_id: UUID | None = Field(
        default=None,
        sa_column=Column(
            PostgreSQLUUID(as_uuid=True),
            primary_key=True,
            server_default=text("gen_random_uuid()"),
        ),
    )
    name: str = Field(sa_column=Column(Text, nullable=False, unique=True))
    state: str = Field(
        default="draft", sa_column=Column(Text, nullable=False, server_default=text("'draft'"))
    )
    metadata_: dict[str, Any] = Field(
        default_factory=dict, sa_column=_json_object_column()
    )
    created_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )
    updated_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )


class BasketItem(SQLModel, table=True):
    """One resource selected into a basket with optional field selection."""

    __tablename__ = "basket_item"
    __table_args__ = {"schema": "catalog"}

    basket_id: UUID = Field(
        sa_column=Column(
            PostgreSQLUUID(as_uuid=True),
            ForeignKey("catalog.basket.basket_id", ondelete="CASCADE"),
            primary_key=True,
        )
    )
    resource_id: UUID = Field(
        sa_column=Column(
            PostgreSQLUUID(as_uuid=True),
            ForeignKey("catalog.resource.resource_id", ondelete="RESTRICT"),
            primary_key=True,
        )
    )
    selected_fields: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    )
    metadata_: dict[str, Any] = Field(
        default_factory=dict, sa_column=_json_object_column()
    )
    added_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )


class CatalogSnapshot(SQLModel, table=True):
    """Immutable checksum-addressed evidence for one catalog discovery result."""

    __tablename__ = "snapshot"
    __table_args__ = (
        UniqueConstraint("dataset_id", "checksum_sha256"),
        {"schema": "catalog"},
    )

    snapshot_id: UUID | None = Field(
        default=None,
        sa_column=Column(
            PostgreSQLUUID(as_uuid=True),
            primary_key=True,
            server_default=text("gen_random_uuid()"),
        ),
    )
    dataset_id: str = Field(
        sa_column=Column(Text, ForeignKey("catalog.dataset.dataset_id"), nullable=False)
    )
    source_url: str = Field(sa_column=Column(Text, nullable=False))
    checksum_sha256: str = Field(sa_column=Column(Text, nullable=False))
    artifact_id: UUID | None = Field(
        default=None,
        sa_column=Column(PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id")),
    )
    captured_at: datetime | None = Field(
        default=None, sa_column=Column(_timestamp, nullable=False, server_default=text("now()"))
    )
    metadata_: dict[str, Any] = Field(default_factory=dict, sa_column=_json_object_column())


class SnapshotResource(SQLModel, table=True):
    """The resources represented by one immutable catalog snapshot."""

    __tablename__ = "snapshot_resource"
    __table_args__ = {"schema": "catalog"}

    snapshot_id: UUID = Field(
        sa_column=Column(
            PostgreSQLUUID(as_uuid=True),
            ForeignKey("catalog.snapshot.snapshot_id", ondelete="CASCADE"),
            primary_key=True,
        )
    )
    resource_id: UUID = Field(
        sa_column=Column(
            PostgreSQLUUID(as_uuid=True),
            ForeignKey("catalog.resource.resource_id", ondelete="RESTRICT"),
            primary_key=True,
        )
    )


catalog_attribute_precedence = Table(
    "attribute_precedence",
    SQLModel.metadata,
    Column("entity", Text, primary_key=True),
    Column("name_kind", Text, primary_key=True),
    # '' for person (no types); the geography type otherwise.
    Column("geography_type", Text, primary_key=True, server_default=text("''")),
    Column("rank", SmallInteger, nullable=False),
    Column("dataset_id", Text, ForeignKey("catalog.dataset.dataset_id"), primary_key=True),
    Column("field", Text, nullable=False),
    Column("updated_at", _timestamp, nullable=False, server_default=text("now()")),
    UniqueConstraint(
        "entity", "name_kind", "geography_type", "rank",
        name="attribute_precedence_rank_key", deferrable=True, initially="DEFERRED",
    ),
    CheckConstraint("rank > 0", name="attribute_precedence_rank_check"),
    CheckConstraint(
        "(entity = 'person' AND name_kind IN ('official', 'common', 'roster', 'voteview', "
        "'middle', 'suffix', 'nickname', 'former') "
        "AND geography_type = '') "
        "OR (entity = 'geography' AND name_kind IN ('short', 'full') AND geography_type <> '')",
        name="attribute_precedence_scope_check",
    ),
    schema="catalog",
)

catalog_name_display = Table(
    "name_display",
    SQLModel.metadata,
    Column("entity", Text, primary_key=True),
    Column("name_kind", Text, primary_key=True),
    Column("position", SmallInteger, nullable=False),
    Column("updated_at", _timestamp, nullable=False, server_default=text("now()")),
    UniqueConstraint("entity", "position", name="name_display_position_key", deferrable=True, initially="DEFERRED"),
    CheckConstraint("position > 0", name="name_display_position_check"),
    CheckConstraint(
        "(entity = 'person' AND name_kind IN ('official', 'common')) "
        "OR (entity = 'geography' AND name_kind IN ('short', 'full'))",
        name="name_display_kind_check",
    ),
    schema="catalog",
)


def attribute_precedence_table() -> Table:
    """Return the file-synced ranking of sources per name kind (and geography type)."""
    return catalog_attribute_precedence


def name_display_table() -> Table:
    """Return the file-synced order of name kinds that feed each resolved column."""
    return catalog_name_display
