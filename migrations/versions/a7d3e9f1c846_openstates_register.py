"""Legislatures, districts, organizations, seats and people of the OpenStates copy as published, with the fields that no table held.

Revision ID: a7d3e9f1c846
Revises: f4a8c2d6b735
"""

from __future__ import annotations

from alembic import op

revision = "a7d3e9f1c846"
down_revision = "f4a8c2d6b735"
branch_labels = None
depends_on = None

TABLES = ("openstates_jurisdiction", "openstates_division", "openstates_organization", "openstates_post", "openstates_person", "openstates_person_identifier")
STATEMENTS = (
    "CREATE TABLE IF NOT EXISTS core.openstates_jurisdiction (jurisdiction_ocd_id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT, classification TEXT, division_ocd_id TEXT, latest_bill_update TIMESTAMPTZ, latest_people_update TIMESTAMPTZ, extras JSONB, publisher_created_at TIMESTAMPTZ, publisher_updated_at TIMESTAMPTZ, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE TABLE IF NOT EXISTS core.openstates_division (division_ocd_id TEXT PRIMARY KEY, name TEXT NOT NULL, country TEXT, subtype1 TEXT, subid1 TEXT, subtype2 TEXT, subid2 TEXT, subtype3 TEXT, subid3 TEXT, subtype4 TEXT, subid4 TEXT, subtype5 TEXT, subid5 TEXT, subtype6 TEXT, subid6 TEXT, subtype7 TEXT, subid7 TEXT, redirect_ocd_id TEXT, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE TABLE IF NOT EXISTS core.openstates_organization (organization_ocd_id TEXT PRIMARY KEY, name TEXT NOT NULL, classification TEXT, jurisdiction_ocd_id TEXT, parent_ocd_id TEXT, links JSONB, sources JSONB, other_names JSONB, extras JSONB, publisher_created_at TIMESTAMPTZ, publisher_updated_at TIMESTAMPTZ, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_organization_jurisdiction_idx ON core.openstates_organization (jurisdiction_ocd_id)",
    "CREATE INDEX IF NOT EXISTS openstates_organization_parent_idx ON core.openstates_organization (parent_ocd_id)",
    "CREATE TABLE IF NOT EXISTS core.openstates_post (post_ocd_id TEXT PRIMARY KEY, label TEXT, role TEXT, division_ocd_id TEXT, organization_ocd_id TEXT NOT NULL, maximum_memberships INTEGER, extras JSONB, publisher_created_at TIMESTAMPTZ, publisher_updated_at TIMESTAMPTZ, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_post_organization_idx ON core.openstates_post (organization_ocd_id)",
    "CREATE INDEX IF NOT EXISTS openstates_post_division_idx ON core.openstates_post (division_ocd_id)",
    "CREATE TABLE IF NOT EXISTS core.openstates_person (person_number UUID PRIMARY KEY, name TEXT NOT NULL, family_name TEXT, given_name TEXT, image TEXT, gender TEXT, biography TEXT, birth_printed TEXT, death_printed TEXT, primary_party TEXT, current_jurisdiction_ocd_id TEXT, role_now JSONB, email TEXT, extras JSONB, publisher_created_at TIMESTAMPTZ, publisher_updated_at TIMESTAMPTZ, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_person_jurisdiction_idx ON core.openstates_person (current_jurisdiction_ocd_id)",
    "CREATE TABLE IF NOT EXISTS core.openstates_person_identifier (openstates_id UUID PRIMARY KEY, person_number UUID NOT NULL, identifier TEXT NOT NULL, scheme TEXT NOT NULL, first_month TEXT NOT NULL, gone_month TEXT)",
    "CREATE INDEX IF NOT EXISTS openstates_person_identifier_person_idx ON core.openstates_person_identifier (person_number)",
    "CREATE INDEX IF NOT EXISTS openstates_person_identifier_scheme_idx ON core.openstates_person_identifier (scheme, identifier)",
)


def upgrade() -> None:
    """Create the six tables, empty."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the monthly files stay and can be loaded again."""
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
