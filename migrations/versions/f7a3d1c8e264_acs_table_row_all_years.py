"""Year partitions of ``fact.acs_table_row`` for every ACS 5-year release.

The table was created with a 2024 partition only. The first 5-year release is 2009; partitions
through 2030 are empty until those releases are loaded.

Revision ID: f7a3d1c8e264
Revises: e4b7c2d9a153
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f7a3d1c8e264"
down_revision: str | Sequence[str] | None = "e4b7c2d9a153"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

YEARS = [year for year in range(2009, 2031) if year != 2024]


def upgrade() -> None:
    """Add the missing year partitions; indexes and constraints come from the parent."""
    for year in YEARS:
        op.execute(
            f"CREATE TABLE IF NOT EXISTS fact.acs_table_row_{year} "
            f"PARTITION OF fact.acs_table_row FOR VALUES IN ({year})"
        )


def downgrade() -> None:
    """Drop the added partitions; their rows can be loaded again from the retained files."""
    for year in YEARS:
        op.execute(f"DROP TABLE IF EXISTS fact.acs_table_row_{year}")
