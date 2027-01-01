"""Bills of the OpenStates copy as published, with every field, step, sponsor and paper, and the link from each published bill to ours.

Revision ID: f4a8c2d6b735
Revises: a7e3c5d9b148
"""

from __future__ import annotations

from alembic import op

revision = "f4a8c2d6b735"
down_revision = "a7e3c5d9b148"
branch_labels = None
depends_on = None

TABLES = ("openstates_session", "openstates_bill", "openstates_bill_action", "openstates_bill_sponsorship", "openstates_bill_document")
STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS core.openstates_session (session_number UUID PRIMARY KEY, jurisdiction_ocd_id TEXT NOT NULL, identifier TEXT NOT NULL, name TEXT NOT NULL, classification TEXT, start_printed TEXT, end_printed TEXT, active BOOLEAN NOT NULL, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_session_jurisdiction_idx ON core.openstates_session (jurisdiction_ocd_id)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill (bill_number UUID PRIMARY KEY, session_number UUID NOT NULL, identifier TEXT NOT NULL, title TEXT NOT NULL, classification TEXT[], subjects TEXT[], from_organization_ocd_id TEXT, first_action_printed TEXT, latest_action_printed TEXT, latest_action_description TEXT, latest_passage_printed TEXT, citations JSONB, extras JSONB, publisher_created_at TIMESTAMPTZ, publisher_updated_at TIMESTAMPTZ, bill_id UUID REFERENCES core.bill(bill_id) ON DELETE SET NULL, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_session_idx ON core.openstates_bill (session_number)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_bill_idx ON core.openstates_bill (bill_id)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_action (openstates_id UUID PRIMARY KEY, bill_number UUID NOT NULL, position INTEGER NOT NULL, date_printed TEXT, description TEXT NOT NULL, classification TEXT[], organization_ocd_id TEXT NOT NULL, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_action_parent_idx ON core.openstates_bill_action (bill_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_sponsorship (openstates_id UUID PRIMARY KEY, bill_number UUID NOT NULL, name TEXT NOT NULL, entity_type TEXT, is_primary BOOLEAN NOT NULL, classification TEXT, organization_ocd_id TEXT, person_number UUID, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_sponsorship_parent_idx ON core.openstates_bill_sponsorship (bill_number)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_sponsorship_person_idx ON core.openstates_bill_sponsorship (person_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_bill_document (openstates_id UUID PRIMARY KEY, bill_number UUID NOT NULL, note TEXT, date_printed TEXT, classification TEXT, extras JSONB, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_bill_document_parent_idx ON core.openstates_bill_document (bill_number)",
)
# Both views found our bill by the publisher's number alone, which federal bills and the second number of a bill listed twice do not have in core.bill.
VIEWS = (
    """
    CREATE OR REPLACE VIEW core.openstates_bill_version_detail AS
    SELECT b.bill_id, b.jurisdiction, b.legislative_session, b.bill_type, b.bill_number, v.openstates_id AS version_number, v.note, v.date_printed, v.classification,
      l.url, l.media_type, v.first_month, coalesce(v.gone_month, l.gone_month) AS gone_month
    FROM core.openstates_bill_version v LEFT JOIN core.openstates_bill o ON o.bill_number = v.bill_number
    LEFT JOIN core.bill b ON b.bill_id = o.bill_id
    LEFT JOIN core.openstates_bill_version_link l ON l.version_number = v.openstates_id
    """,
    """
    CREATE OR REPLACE VIEW core.openstates_event_bill AS
    SELECT e.event_number, e.jurisdiction_ocd_id, e.name AS event_name, e.classification, e.status, e.deleted, e.start_printed,
      CASE WHEN length(e.start_printed) > 10 THEN e.start_printed::timestamptz END AS starts_at, l.name AS location,
      i.position, i.description AS agenda_item, r.name AS bill_printed, r.note, r.bill_number, b.bill_id, r.first_month,
      LEAST(r.gone_month, i.gone_month, e.gone_month) AS gone_month
    FROM core.openstates_event_agenda_entity r JOIN core.openstates_event_agenda_item i ON i.openstates_id = r.agenda_item_number
    JOIN core.openstates_event e USING (event_number) LEFT JOIN core.openstates_event_location l ON l.openstates_id = e.location_number
    LEFT JOIN core.openstates_bill b ON b.bill_number = r.bill_number
    WHERE r.entity_type = 'bill'
    """,
)
FORMER_VIEWS = (
    """
    CREATE OR REPLACE VIEW core.openstates_bill_version_detail AS
    SELECT b.bill_id, b.jurisdiction, b.legislative_session, b.bill_type, b.bill_number, v.openstates_id AS version_number, v.note, v.date_printed, v.classification,
      l.url, l.media_type, v.first_month, coalesce(v.gone_month, l.gone_month) AS gone_month
    FROM core.openstates_bill_version v LEFT JOIN core.bill b ON b.ocd_id = 'ocd-bill/' || v.bill_number
    LEFT JOIN core.openstates_bill_version_link l ON l.version_number = v.openstates_id
    """,
    """
    CREATE OR REPLACE VIEW core.openstates_event_bill AS
    SELECT e.event_number, e.jurisdiction_ocd_id, e.name AS event_name, e.classification, e.status, e.deleted, e.start_printed,
      CASE WHEN length(e.start_printed) > 10 THEN e.start_printed::timestamptz END AS starts_at, l.name AS location,
      i.position, i.description AS agenda_item, r.name AS bill_printed, r.note, r.bill_number, b.bill_id, r.first_month,
      LEAST(r.gone_month, i.gone_month, e.gone_month) AS gone_month
    FROM core.openstates_event_agenda_entity r JOIN core.openstates_event_agenda_item i ON i.openstates_id = r.agenda_item_number
    JOIN core.openstates_event e USING (event_number) LEFT JOIN core.openstates_event_location l ON l.openstates_id = e.location_number
    LEFT JOIN core.bill b ON b.ocd_id = 'ocd-bill/' || r.bill_number
    WHERE r.entity_type = 'bill'
    """,
)


def upgrade() -> None:
    """Create the five tables, empty, and join the views of versions and agendas through them."""
    for statement in (*STATEMENTS, *VIEWS):
        op.execute(statement)


def downgrade() -> None:
    """Put the views back and remove the tables; the monthly files stay and can be loaded again."""
    for statement in FORMER_VIEWS:
        op.execute(statement)
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
