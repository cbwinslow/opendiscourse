"""Find the bills a member sponsored without reading every bill they cosponsored.

A long-serving member has some 30,000 cosponsored bills and 1,100 of their own. The member page asks for the latter, and
``bill_sponsorship_person_idx`` finds both. This index holds only sponsors, with the bill, so the list comes from the index alone.

Revision ID: f4c8b1d6e903
Revises: a7d2e9c4b1f6
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import context, op

revision = "f4c8b1d6e903"
down_revision = "a7d2e9c4b1f6"
branch_labels = None
depends_on = None

INDEX_NAME = "bill_sponsorship_sponsor_idx"
_INVALID = sa.text("SELECT 1 FROM pg_index i WHERE i.indexrelid = to_regclass(:name) AND NOT i.indisvalid")


def upgrade() -> None:
    """Build the index beside running loads, first clearing what an interrupted build left."""
    broken = not context.is_offline_mode() and bool(op.get_bind().execute(_INVALID, {"name": f"core.{INDEX_NAME}"}).scalar())
    with op.get_context().autocommit_block():
        # A concurrent build waits for older transactions without blocking anyone, so a short lock_timeout would only waste it.
        op.execute("SET lock_timeout = '1h'")
        if broken:
            op.drop_index(INDEX_NAME, table_name="bill_sponsorship", schema="core", postgresql_concurrently=True)
        op.create_index(INDEX_NAME, "bill_sponsorship", ["person_id", "bill_id"], schema="core", postgresql_where=sa.text("role = 'sponsor'"),
                        postgresql_concurrently=True, if_not_exists=True)
        op.execute("RESET lock_timeout")


def downgrade() -> None:
    """Drop the index inside the migration transaction, so that a refused downgrade brings it back."""
    op.drop_index(INDEX_NAME, table_name="bill_sponsorship", schema="core", if_exists=True)
