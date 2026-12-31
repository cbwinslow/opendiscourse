"""Details of bills in the OpenStates copy that no loader stored: abstracts, other titles and numbers, sources, versions, web copies, related bills.

Revision ID: d8b3f6a1e524
Revises: c7a2e5f9d413
"""

from __future__ import annotations

from alembic import op

revision = "d8b3f6a1e524"
down_revision = "c7a2e5f9d413"
branch_labels = None
depends_on = None

TABLES = ("openstates_bill_abstract", "openstates_bill_identifier", "openstates_bill_source", "openstates_bill_title", "openstates_bill_version", "openstates_bill_version_link", "openstates_bill_document_link", "openstates_bill_relation", "openstates_bill_action_entity")
STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_abstract (openstates_id UUID PRIMARY KEY, bill_number UUID NOT NULL, abstract TEXT NOT NULL, note TEXT, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_abstract_parent_idx ON core.openstates_bill_abstract (bill_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_identifier (openstates_id UUID PRIMARY KEY, bill_number UUID NOT NULL, identifier TEXT NOT NULL, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_identifier_parent_idx ON core.openstates_bill_identifier (bill_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_source (openstates_id UUID PRIMARY KEY, bill_number UUID NOT NULL, url TEXT NOT NULL, note TEXT, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_source_parent_idx ON core.openstates_bill_source (bill_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_title (openstates_id UUID PRIMARY KEY, bill_number UUID NOT NULL, title TEXT NOT NULL, note TEXT, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_title_parent_idx ON core.openstates_bill_title (bill_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_version (openstates_id UUID PRIMARY KEY, bill_number UUID NOT NULL, note TEXT, date_printed TEXT, classification TEXT, extras JSONB, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_version_parent_idx ON core.openstates_bill_version (bill_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_version_link (openstates_id UUID PRIMARY KEY, version_number UUID NOT NULL, media_type TEXT, url TEXT NOT NULL, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_version_link_parent_idx ON core.openstates_bill_version_link (version_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_document_link (openstates_id UUID PRIMARY KEY, document_number UUID NOT NULL, media_type TEXT, url TEXT NOT NULL, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_document_link_parent_idx ON core.openstates_bill_document_link (document_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_relation (openstates_id UUID PRIMARY KEY, bill_number UUID NOT NULL, identifier TEXT NOT NULL, legislative_session TEXT NOT NULL, relation_type TEXT NOT NULL, related_bill_number UUID, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_relation_parent_idx ON core.openstates_bill_relation (bill_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_action_entity (openstates_id UUID PRIMARY KEY, action_number UUID NOT NULL, name TEXT NOT NULL, entity_type TEXT, organization_ocd_id TEXT, person_number UUID, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_action_entity_parent_idx ON core.openstates_bill_action_entity (action_number)",
    """
    CREATE OR REPLACE VIEW core.openstates_bill_version_detail AS
    SELECT b.bill_id, b.jurisdiction, b.legislative_session, b.bill_type, b.bill_number, v.openstates_id AS version_number, v.note, v.date_printed, v.classification,
      l.url, l.media_type, v.first_month, coalesce(v.gone_month, l.gone_month) AS gone_month
    FROM core.openstates_bill_version v LEFT JOIN core.bill b ON b.ocd_id = 'ocd-bill/' || v.bill_number
    LEFT JOIN core.openstates_bill_version_link l ON l.version_number = v.openstates_id
    """,
)


def upgrade() -> None:
    """Create the nine tables, empty, and the view of versions with their web copies."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the monthly files stay and can be loaded again."""
    op.execute("DROP VIEW IF EXISTS core.openstates_bill_version_detail")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
