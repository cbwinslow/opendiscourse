"""The datasets that federal agencies list as published, whether we hold them or not."""

from __future__ import annotations

from sqlalchemy import (
    Column,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Table,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

COMMENT = (
    "One row per dataset in a federal agency's own list (data.json), held by us or not. record is the agency's newest entry in full; "
    "other_records are different entries under the same identifier. removed_at is set when a complete later list no longer names it."
)
SEARCH = (
    "setweight(to_tsvector('english'::regconfig, title), 'A') || setweight(to_tsvector('english'::regconfig, coalesce(keywords, '')), 'B') || "
    "setweight(to_tsvector('english'::regconfig, coalesce(description, '')), 'C')"
)

published_dataset = Table(
    "published_dataset",
    SQLModel.metadata,
    Column("catalog", Text, primary_key=True),
    Column("record_key", Text, primary_key=True),
    Column("title", Text, nullable=False),
    Column("publisher", Text),
    Column("description", Text),
    Column("keywords", Text),
    Column("modified", Text),
    Column("years", Text),
    Column("licence", Text),
    Column("access", Text),
    Column("page_url", Text),
    Column("file_urls", ARRAY(Text), nullable=False),
    Column("formats", ARRAY(Text), nullable=False),
    Column("join_keys", ARRAY(Text), nullable=False),
    Column("record", JSONB, nullable=False),
    Column("other_records", JSONB),
    Column("listed", Integer, nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("first_seen_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("changed_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("removed_at", DateTime(timezone=True)),
    Column("search", TSVECTOR, Computed(SEARCH, persisted=True)),
    Index("published_dataset_search_idx", "search", postgresql_using="gin"),
    Index("published_dataset_join_keys_idx", "join_keys", postgresql_using="gin"),
    schema="catalog",
    comment=COMMENT,
)
