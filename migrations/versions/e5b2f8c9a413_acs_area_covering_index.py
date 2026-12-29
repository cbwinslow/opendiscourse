"""Find the first and last area number of a level without reading a whole release.

``fact.acs_area_numbers()`` asks for min and max of ``area_no`` within one release, level and component. Without
``area_no`` in the index the planner walks the primary key backwards, and the check ``area-tables-add-up`` ran into its
60-second limit.

Revision ID: e5b2f8c9a413
Revises: d4a9e1b7c302
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import context, op

revision = "e5b2f8c9a413"
down_revision = "d4a9e1b7c302"
branch_labels = None
depends_on = None

INDEX_NAME = "acs_area_level_area_no_idx"
_COLUMNS = ["release_year", "window_years", "sumlevel", "component", "area_no"]
_INVALID = sa.text("SELECT 1 FROM pg_index i WHERE i.indexrelid = to_regclass(:name) AND NOT i.indisvalid")


def upgrade() -> None:
    """Build the index beside running loads, first clearing what an interrupted build left."""
    broken = not context.is_offline_mode() and bool(op.get_bind().execute(_INVALID, {"name": f"fact.{INDEX_NAME}"}).scalar())
    with op.get_context().autocommit_block():
        # A concurrent build waits for older transactions without blocking anyone, so a short lock_timeout would only waste it.
        op.execute("SET lock_timeout = '1h'")
        if broken:
            op.drop_index(INDEX_NAME, table_name="acs_area", schema="fact", postgresql_concurrently=True)
        op.create_index(INDEX_NAME, "acs_area", _COLUMNS, schema="fact", postgresql_concurrently=True, if_not_exists=True)
        op.execute("RESET lock_timeout")


def downgrade() -> None:
    """Drop the index inside the migration transaction, so that a refused downgrade brings it back."""
    op.drop_index(INDEX_NAME, table_name="acs_area", schema="fact", if_exists=True)
