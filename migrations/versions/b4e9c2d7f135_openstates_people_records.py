"""Offices, names, pages and contact offices of the people in the OpenStates copy, which no loader stored.

Revision ID: b4e9c2d7f135
Revises: a6d3f8b1c472
"""

from __future__ import annotations

from alembic import op

revision = "b4e9c2d7f135"
down_revision = "a6d3f8b1c472"
branch_labels = None
depends_on = None

TABLES = ("openstates_membership", "openstates_person_name", "openstates_person_link", "openstates_person_source", "openstates_person_office")
STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS core.openstates_membership ( openstates_id TEXT NOT NULL, person_ocd_id TEXT, former_person_ocd_ids TEXT[] DEFAULT '{}' NOT NULL, person_id
    UUID, person_name TEXT, organization_ocd_id TEXT NOT NULL, organization_id UUID, organization_name TEXT, organization_type TEXT,
    jurisdiction_ocd_id TEXT, post_ocd_id TEXT, post_id UUID, post_label TEXT, post_role TEXT, division_ocd_id TEXT, role TEXT, start_date DATE,
    end_date DATE, start_printed TEXT, end_printed TEXT, extras JSONB, publisher_created_at TIMESTAMP WITH TIME ZONE, publisher_updated_at TIMESTAMP
    WITH TIME ZONE, first_month TEXT NOT NULL, last_month TEXT NOT NULL, still_published BOOLEAN NOT NULL, source_artifact_id UUID NOT NULL, PRIMARY
    KEY (openstates_id), FOREIGN KEY(person_id) REFERENCES core.person (person_id), FOREIGN KEY(organization_id) REFERENCES core.organization
    (organization_id), FOREIGN KEY(post_id) REFERENCES core.post (post_id), FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id) )
    """,
    "CREATE INDEX IF NOT EXISTS openstates_membership_ocd_idx ON core.openstates_membership (person_ocd_id)",
    "CREATE INDEX IF NOT EXISTS openstates_membership_organization_idx ON core.openstates_membership (organization_id)",
    "CREATE INDEX IF NOT EXISTS openstates_membership_person_idx ON core.openstates_membership (person_id)",
    "CREATE INDEX IF NOT EXISTS openstates_membership_post_idx ON core.openstates_membership (post_id)",
    """
    CREATE TABLE IF NOT EXISTS core.openstates_person_name ( openstates_id TEXT NOT NULL, person_ocd_id TEXT, former_person_ocd_ids TEXT[] DEFAULT '{}' NOT NULL, person_id
    UUID, name TEXT NOT NULL, note TEXT, start_date DATE, end_date DATE, start_printed TEXT, end_printed TEXT, first_month TEXT NOT NULL, last_month
    TEXT NOT NULL, still_published BOOLEAN NOT NULL, source_artifact_id UUID NOT NULL, PRIMARY KEY (openstates_id), FOREIGN KEY(person_id) REFERENCES
    core.person (person_id), FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id) )
    """,
    "CREATE INDEX IF NOT EXISTS openstates_person_name_ocd_idx ON core.openstates_person_name (person_ocd_id)",
    "CREATE INDEX IF NOT EXISTS openstates_person_name_person_idx ON core.openstates_person_name (person_id)",
    """
    CREATE TABLE IF NOT EXISTS core.openstates_person_link ( openstates_id TEXT NOT NULL, person_ocd_id TEXT, former_person_ocd_ids TEXT[] DEFAULT '{}' NOT NULL, person_id
    UUID, url TEXT NOT NULL, note TEXT, first_month TEXT NOT NULL, last_month TEXT NOT NULL, still_published BOOLEAN NOT NULL, source_artifact_id UUID
    NOT NULL, PRIMARY KEY (openstates_id), FOREIGN KEY(person_id) REFERENCES core.person (person_id), FOREIGN KEY(source_artifact_id) REFERENCES
    ingest.artifact (artifact_id) )
    """,
    "CREATE INDEX IF NOT EXISTS openstates_person_link_ocd_idx ON core.openstates_person_link (person_ocd_id)",
    "CREATE INDEX IF NOT EXISTS openstates_person_link_person_idx ON core.openstates_person_link (person_id)",
    """
    CREATE TABLE IF NOT EXISTS core.openstates_person_source ( openstates_id TEXT NOT NULL, person_ocd_id TEXT, former_person_ocd_ids TEXT[] DEFAULT '{}' NOT NULL, person_id
    UUID, url TEXT NOT NULL, note TEXT, first_month TEXT NOT NULL, last_month TEXT NOT NULL, still_published BOOLEAN NOT NULL, source_artifact_id UUID
    NOT NULL, PRIMARY KEY (openstates_id), FOREIGN KEY(person_id) REFERENCES core.person (person_id), FOREIGN KEY(source_artifact_id) REFERENCES
    ingest.artifact (artifact_id) )
    """,
    "CREATE INDEX IF NOT EXISTS openstates_person_source_ocd_idx ON core.openstates_person_source (person_ocd_id)",
    "CREATE INDEX IF NOT EXISTS openstates_person_source_person_idx ON core.openstates_person_source (person_id)",
    """
    CREATE TABLE IF NOT EXISTS core.openstates_person_office ( openstates_id TEXT NOT NULL, person_ocd_id TEXT, former_person_ocd_ids TEXT[] DEFAULT '{}' NOT NULL, person_id
    UUID, classification TEXT, name TEXT, address TEXT, voice TEXT, fax TEXT, first_month TEXT NOT NULL, last_month TEXT NOT NULL, still_published
    BOOLEAN NOT NULL, source_artifact_id UUID NOT NULL, PRIMARY KEY (openstates_id), FOREIGN KEY(person_id) REFERENCES core.person (person_id),
    FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id) )
    """,
    "CREATE INDEX IF NOT EXISTS openstates_person_office_ocd_idx ON core.openstates_person_office (person_ocd_id)",
    "CREATE INDEX IF NOT EXISTS openstates_person_office_person_idx ON core.openstates_person_office (person_id)",
)


def upgrade() -> None:
    """Create the five tables, empty."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the monthly files stay and can be loaded again."""
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
