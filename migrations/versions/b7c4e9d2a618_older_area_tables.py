"""Room for the Census area tables before 2021: how those releases number and spell a place, and a table's subject.

Their table list gives neither indentation nor a number type, so both may be empty.

Revision ID: b7c4e9d2a618
Revises: d2f6b8c1e945
"""

from __future__ import annotations

from alembic import op

revision = "b7c4e9d2a618"
down_revision = "d2f6b8c1e945"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add the columns and allow a description without indentation or type."""
    op.execute("ALTER TABLE fact.acs_area ADD COLUMN IF NOT EXISTS logrecno text, ADD COLUMN IF NOT EXISTS published_geo_id text")
    op.execute("ALTER TABLE fact.acs_area_table ADD COLUMN IF NOT EXISTS subject text")
    op.execute("ALTER TABLE fact.acs_area_field ALTER COLUMN indent DROP NOT NULL, ALTER COLUMN value_type DROP NOT NULL")
    op.execute("COMMENT ON COLUMN fact.acs_area.published_geo_id IS 'The code as releases before 2021 print it (05000US51059); geo_id holds the later spelling (0500000US51059) for every year'")
    op.execute("COMMENT ON COLUMN fact.acs_area.logrecno IS 'Record number within the state file, only in releases before 2021'")


def downgrade() -> None:
    """Drop the columns after removing the releases that need them; they load again from the kept files."""
    op.execute("DELETE FROM fact.acs_area_value v USING fact.acs_area_table t WHERE t.table_key = v.table_key AND t.release_year < 2021")
    op.execute("DELETE FROM fact.acs_area_table WHERE release_year < 2021")
    op.execute("DELETE FROM fact.acs_area WHERE release_year < 2021")
    op.execute("ALTER TABLE fact.acs_area_field ALTER COLUMN indent SET NOT NULL, ALTER COLUMN value_type SET NOT NULL")
    op.execute("ALTER TABLE fact.acs_area_table DROP COLUMN IF EXISTS subject")
    op.execute("ALTER TABLE fact.acs_area DROP COLUMN IF EXISTS logrecno, DROP COLUMN IF EXISTS published_geo_id")
