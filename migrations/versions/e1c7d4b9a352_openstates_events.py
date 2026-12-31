"""Hearings and other events of the OpenStates copy that no loader stored: agendas with their bills, witnesses, papers, recordings and places.

Revision ID: e1c7d4b9a352
Revises: d8b3f6a1e524
"""

from __future__ import annotations

from alembic import op

revision = "e1c7d4b9a352"
down_revision = "d8b3f6a1e524"
branch_labels = None
depends_on = None

TABLES = ("openstates_event", "openstates_event_location", "openstates_event_agenda_item", "openstates_event_agenda_media", "openstates_event_document", "openstates_event_media", "openstates_event_participant", "openstates_event_agenda_entity")
STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS core.openstates_event (event_number UUID PRIMARY KEY, jurisdiction_ocd_id TEXT NOT NULL, name TEXT NOT NULL, description TEXT, classification TEXT, start_printed TEXT NOT NULL, end_printed TEXT, all_day BOOLEAN NOT NULL, status TEXT, deleted BOOLEAN NOT NULL, location_number UUID, dedupe_key TEXT, upstream_id TEXT, links JSONB, sources JSONB, extras JSONB, publisher_created_at TIMESTAMPTZ, publisher_updated_at TIMESTAMPTZ, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_event_parent_idx ON core.openstates_event (jurisdiction_ocd_id)",
    "CREATE TABLE IF NOT EXISTS core.openstates_event_location (openstates_id UUID PRIMARY KEY, jurisdiction_ocd_id TEXT NOT NULL, name TEXT, url TEXT, coordinates_printed TEXT, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_event_location_parent_idx ON core.openstates_event_location (jurisdiction_ocd_id)",
    "CREATE TABLE IF NOT EXISTS core.openstates_event_agenda_item (openstates_id UUID PRIMARY KEY, event_number UUID NOT NULL, position INTEGER NOT NULL, description TEXT, classification TEXT[], subjects TEXT[], notes TEXT[], extras JSONB, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_event_agenda_item_parent_idx ON core.openstates_event_agenda_item (event_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_event_agenda_media (openstates_id UUID PRIMARY KEY, agenda_item_number UUID NOT NULL, offset_seconds INTEGER, note TEXT, date_printed TEXT, classification TEXT, links JSONB, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_event_agenda_media_parent_idx ON core.openstates_event_agenda_media (agenda_item_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_event_document (openstates_id UUID PRIMARY KEY, event_number UUID NOT NULL, note TEXT, date_printed TEXT, classification TEXT, links JSONB, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_event_document_parent_idx ON core.openstates_event_document (event_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_event_media (openstates_id UUID PRIMARY KEY, event_number UUID NOT NULL, offset_seconds INTEGER, note TEXT, date_printed TEXT, classification TEXT, links JSONB, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_event_media_parent_idx ON core.openstates_event_media (event_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_event_participant (openstates_id UUID PRIMARY KEY, event_number UUID NOT NULL, name TEXT NOT NULL, entity_type TEXT, note TEXT, organization_ocd_id TEXT, person_number UUID, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_event_participant_parent_idx ON core.openstates_event_participant (event_number)",
    "CREATE TABLE IF NOT EXISTS core.openstates_event_agenda_entity (openstates_id UUID PRIMARY KEY, agenda_item_number UUID NOT NULL, name TEXT NOT NULL, entity_type TEXT, note TEXT, bill_number UUID, organization_ocd_id TEXT, person_number UUID, vote_event_number UUID, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_event_agenda_entity_parent_idx ON core.openstates_event_agenda_entity (agenda_item_number)",
    "CREATE INDEX IF NOT EXISTS openstates_event_agenda_entity_bill_idx ON core.openstates_event_agenda_entity (bill_number)",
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
    """Create the eight tables, empty, and the view of bills on an agenda."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the monthly files stay and can be loaded again."""
    op.execute("DROP VIEW IF EXISTS core.openstates_event_bill")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
