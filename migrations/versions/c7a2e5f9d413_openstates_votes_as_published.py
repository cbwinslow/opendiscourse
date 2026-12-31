"""Votes of the OpenStates copy as published: also those that name the voter only in print, their notes, totals and sources.

Revision ID: c7a2e5f9d413
Revises: b4e9c2d7f135
"""

from __future__ import annotations

from alembic import op

revision = "c7a2e5f9d413"
down_revision = "b4e9c2d7f135"
branch_labels = None
depends_on = None

TABLES = ("openstates_vote_event", "openstates_vote", "openstates_vote_count", "openstates_vote_source")
STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS core.openstates_vote_event (vote_event_id UUID PRIMARY KEY, identifier TEXT, motion_text TEXT, motion_classification TEXT[], start_printed TEXT,
      result TEXT, bill_number UUID, bill_action_number UUID, session_number UUID, organization_ocd_id TEXT NOT NULL, position INTEGER, dedupe_key TEXT, extras JSONB,
      publisher_created_at TIMESTAMPTZ, publisher_updated_at TIMESTAMPTZ, roll_call_id UUID REFERENCES core.roll_call (roll_call_id) ON DELETE SET NULL,
      first_month TEXT NOT NULL, gone_month TEXT)
    """,
    "CREATE INDEX IF NOT EXISTS openstates_vote_event_roll_call_idx ON core.openstates_vote_event (roll_call_id)",
    "CREATE INDEX IF NOT EXISTS openstates_vote_event_bill_idx ON core.openstates_vote_event (bill_number)",
    """
    CREATE TABLE IF NOT EXISTS core.openstates_vote (openstates_id UUID PRIMARY KEY, vote_event_id UUID NOT NULL, voter_number UUID, former_voter_number UUID, former_month TEXT, voter_name TEXT NOT NULL,
      option TEXT NOT NULL, note TEXT, first_month TEXT NOT NULL, gone_month TEXT)
    """,
    "CREATE INDEX IF NOT EXISTS openstates_vote_event_idx ON core.openstates_vote (vote_event_id)",
    "CREATE INDEX IF NOT EXISTS openstates_vote_voter_idx ON core.openstates_vote (voter_number)",
    """
    CREATE TABLE IF NOT EXISTS core.openstates_vote_count (openstates_id UUID PRIMARY KEY, vote_event_id UUID NOT NULL, option TEXT NOT NULL, value INTEGER NOT NULL,
      first_month TEXT NOT NULL, gone_month TEXT)
    """,
    "CREATE INDEX IF NOT EXISTS openstates_vote_count_event_idx ON core.openstates_vote_count (vote_event_id)",
    """
    CREATE TABLE IF NOT EXISTS core.openstates_vote_source (openstates_id UUID PRIMARY KEY, vote_event_id UUID NOT NULL, url TEXT NOT NULL, note TEXT,
      first_month TEXT NOT NULL, gone_month TEXT)
    """,
    "CREATE INDEX IF NOT EXISTS openstates_vote_source_event_idx ON core.openstates_vote_source (vote_event_id)",
    # The person is looked up, not stored: a merge of two people then rewrites no votes. A number of an undecided pair names nobody.
    """
    CREATE OR REPLACE VIEW core.openstates_vote_detail AS
    SELECT v.openstates_id, v.vote_event_id, e.roll_call_id, p.person_id, v.voter_name, v.option, v.note, v.voter_number, v.former_voter_number,
      e.organization_ocd_id, e.start_printed, e.motion_text, e.result, v.first_month, v.gone_month
    FROM core.openstates_vote v JOIN core.openstates_vote_event e USING (vote_event_id)
    LEFT JOIN LATERAL (
      SELECT i.person_id FROM unnest(ARRAY[v.voter_number, v.former_voter_number]) WITH ORDINALITY n (number, place)
      JOIN core.person_identifier i ON i.external_id = 'ocd-person/' || n.number AND i.namespace IN ('openstates', 'ocd')
      WHERE NOT EXISTS (SELECT 1 FROM ingest.identity_conflict c WHERE c.dataset_id = 'openstates.dump' AND c.kind = 'multiple_owners' AND c.resolved_at IS NULL
        AND c.subject = 'ocd-person/' || n.number)
      ORDER BY n.place, i.namespace LIMIT 1) p ON true
    """,
)


def upgrade() -> None:
    """Create the four tables, empty, and the view that adds our roll call and person."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the monthly files stay and can be loaded again."""
    op.execute("DROP VIEW IF EXISTS core.openstates_vote_detail")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
