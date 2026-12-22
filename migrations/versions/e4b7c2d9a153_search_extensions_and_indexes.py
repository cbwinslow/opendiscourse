"""Enable portable PostgreSQL search extensions and GIN search indexes.

Adds ``pg_trgm``, ``unaccent``, and ``btree_gin`` (all stock PostgreSQL 17
contrib extensions) plus GIN trigram/full-text indexes on ``core.person``,
``core.organization``, ``core.bill``, and ``core.document_chunk`` so the
read-only Investigative Explorer and Warehouse MCP Server can search canonical
entities and bill clauses with low latency.

Revision ID: e4b7c2d9a153
Revises: d3c8b5a1f927
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e4b7c2d9a153"
down_revision: str | Sequence[str] | None = "d3c8b5a1f927"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Enable portable search extensions and create GIN search indexes."""
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent")
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gin")

    op.execute(
        "CREATE INDEX IF NOT EXISTS person_full_name_trgm_idx "
        "ON core.person USING gin (full_name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS organization_name_trgm_idx "
        "ON core.organization USING gin (name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS bill_title_trgm_idx "
        "ON core.bill USING gin (title gin_trgm_ops) WHERE title IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS bill_title_fts_idx "
        "ON core.bill USING gin (to_tsvector('english', coalesce(title, '')))"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS bill_identifier_lookup_idx "
        "ON core.bill (jurisdiction, legislative_session, lower(bill_type), bill_number)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS document_chunk_text_fts_idx "
        "ON core.document_chunk USING gin (to_tsvector('english', text))"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS person_identifier_person_id_idx "
        "ON core.person_identifier (person_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS person_identifier_external_id_idx "
        "ON core.person_identifier (external_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS organization_identifier_org_id_idx "
        "ON core.organization_identifier (organization_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS organization_identifier_external_id_idx "
        "ON core.organization_identifier (external_id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS bill_action_bill_id_idx "
        "ON core.bill_action (bill_id, action_date DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS roll_call_bill_id_idx "
        "ON core.roll_call (bill_id) WHERE bill_id IS NOT NULL"
    )


def downgrade() -> None:
    """Drop the search indexes added by this revision."""
    op.execute("DROP INDEX IF EXISTS core.roll_call_bill_id_idx")
    op.execute("DROP INDEX IF EXISTS core.bill_action_bill_id_idx")
    op.execute("DROP INDEX IF EXISTS core.organization_identifier_external_id_idx")
    op.execute("DROP INDEX IF EXISTS core.organization_identifier_org_id_idx")
    op.execute("DROP INDEX IF EXISTS core.person_identifier_external_id_idx")
    op.execute("DROP INDEX IF EXISTS core.person_identifier_person_id_idx")
    op.execute("DROP INDEX IF EXISTS core.bill_identifier_lookup_idx")
    op.execute("DROP INDEX IF EXISTS core.bill_title_fts_idx")
    op.execute("DROP INDEX IF EXISTS core.bill_title_trgm_idx")
    op.execute("DROP INDEX IF EXISTS core.organization_name_trgm_idx")
    op.execute("DROP INDEX IF EXISTS core.person_full_name_trgm_idx")
