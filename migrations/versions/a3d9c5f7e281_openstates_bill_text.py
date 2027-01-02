"""The wording of state bills, as the publisher of the OpenStates copy read it from one version of each bill.

Revision ID: a3d9c5f7e281
Revises: b6e1d4f7a392
"""

from __future__ import annotations

from alembic import op

revision = "a3d9c5f7e281"
down_revision = "b6e1d4f7a392"
branch_labels = None
depends_on = None

STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_text (text_number INTEGER PRIMARY KEY, bill_number UUID, version_link_number UUID, titles TEXT, body TEXT, "
    "is_error BOOLEAN NOT NULL, publisher_created_at TIMESTAMPTZ, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_text_parent_idx ON core.openstates_bill_text (bill_number)",
    """
    CREATE OR REPLACE VIEW core.openstates_bill_text_detail AS
    SELECT t.text_number, t.bill_number, o.bill_id, s.jurisdiction_ocd_id, s.identifier AS session, o.identifier, o.title,
      v.note AS version, v.date_printed AS version_date_printed, l.media_type, l.url, t.body, t.is_error, t.publisher_created_at, t.first_month, t.gone_month
    FROM core.openstates_bill_text t LEFT JOIN core.openstates_bill o USING (bill_number) LEFT JOIN core.openstates_session s USING (session_number)
    LEFT JOIN core.openstates_bill_version_link l ON l.openstates_id = t.version_link_number
    LEFT JOIN core.openstates_bill_version v ON v.openstates_id = l.version_number
    """,
)


def upgrade() -> None:
    """Create the table, empty, and the view that names the bill and version of each text."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove both; the monthly files stay and can be loaded again."""
    op.execute("DROP VIEW IF EXISTS core.openstates_bill_text_detail")
    op.execute("DROP TABLE IF EXISTS core.openstates_bill_text")
