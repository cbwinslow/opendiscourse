"""The datasets that federal agencies list as published, for a search that also finds what we do not hold.

Revision ID: e5c9a1b7d248
Revises: f2c9a7e4b618
"""

from __future__ import annotations

from alembic import op

revision = "e5c9a1b7d248"
down_revision = "f2c9a7e4b618"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS catalog.published_dataset (
      catalog TEXT NOT NULL, record_key TEXT NOT NULL, title TEXT NOT NULL, publisher TEXT, description TEXT, keywords TEXT, modified TEXT, years TEXT,
      licence TEXT, access TEXT, page_url TEXT, file_urls TEXT[] NOT NULL, formats TEXT[] NOT NULL, join_keys TEXT[] NOT NULL, record JSONB NOT NULL,
      other_records JSONB, listed INTEGER NOT NULL, source_artifact_id UUID NOT NULL REFERENCES ingest.artifact (artifact_id),
      first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(), changed_at TIMESTAMPTZ NOT NULL DEFAULT now(), removed_at TIMESTAMPTZ,
      search TSVECTOR GENERATED ALWAYS AS (setweight(to_tsvector('english'::regconfig, title), 'A') || setweight(to_tsvector('english'::regconfig, coalesce(keywords, '')), 'B') ||
        setweight(to_tsvector('english'::regconfig, coalesce(description, '')), 'C')) STORED,
      PRIMARY KEY (catalog, record_key))
    """,
    "CREATE INDEX IF NOT EXISTS published_dataset_search_idx ON catalog.published_dataset USING gin (search)",
    "CREATE INDEX IF NOT EXISTS published_dataset_join_keys_idx ON catalog.published_dataset USING gin (join_keys)",
    "COMMENT ON TABLE catalog.published_dataset IS 'One row per dataset in a federal agency''s own list (data.json), held by us or not. record is the agency''s newest entry in full; "
    "other_records are different entries under the same identifier. removed_at is set when a complete later list no longer names it.'",
)


def upgrade() -> None:
    """Create the table, empty."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove it; the saved lists stay and can be loaded again."""
    op.execute("DROP TABLE IF EXISTS catalog.published_dataset")
