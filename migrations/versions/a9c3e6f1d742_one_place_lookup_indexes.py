"""Find one place's rows, and the bill of one document, without reading a whole table.

``fact.business_pattern`` and the LODES district tables were keyed by year first, so everything held about one
county or district read all of them (20 GB for business patterns). ``core.bill_document`` was keyed by bill first.
Measured on the live warehouse on 2026-12-25: 2 to 3 seconds for a lookup in the smaller three.

Also drops ``core.roll_call_bill_id_idx``: ``core.roll_call_bill_idx`` covers the same column and more rows.

The other foreign keys without an index stay so on purpose: they lead to evidence and run records that are never
deleted or searched from that side, or their tables are small enough to read whole.

Revision ID: a9c3e6f1d742
Revises: b7c4e9d2a618
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "a9c3e6f1d742"
down_revision: str | Sequence[str] | None = "b7c4e9d2a618"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (index, schema, table, column)
_INDEXES = (
    ("bill_document_document_idx", "core", "bill_document", "document_id"),
    ("lodes_district_measure_geography_idx", "fact", "lodes_district_measure", "geography_id"),
    ("lodes_district_flow_home_idx", "fact", "lodes_district_flow", "home_geography_id"),
    ("lodes_district_flow_work_idx", "fact", "lodes_district_flow", "work_geography_id"),
    ("business_pattern_geography_idx", "fact", "business_pattern", "geography_id"),
)
_INVALID = sa.text("SELECT 1 FROM pg_index i WHERE i.indexrelid = to_regclass(:name) AND NOT i.indisvalid")


def upgrade() -> None:
    """Build each index beside running loads, first clearing what an interrupted build left."""
    for name, schema, table, column in _INDEXES:
        broken = not context.is_offline_mode() and bool(op.get_bind().execute(_INVALID, {"name": f"{schema}.{name}"}).scalar())
        with op.get_context().autocommit_block():
            # A concurrent build waits for older transactions without blocking anyone, so a short lock_timeout would only waste it.
            op.execute("SET lock_timeout = '1h'")
            if broken:
                op.drop_index(name, table_name=table, schema=schema, postgresql_concurrently=True)
            op.create_index(name, table, [column], schema=schema, postgresql_concurrently=True, if_not_exists=True)
            op.execute("RESET lock_timeout")
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS core.roll_call_bill_id_idx")


def downgrade() -> None:
    """Restore the older index and drop the new ones inside the migration transaction, so that a refused downgrade undoes both."""
    op.execute("CREATE INDEX IF NOT EXISTS roll_call_bill_id_idx ON core.roll_call (bill_id) WHERE bill_id IS NOT NULL")
    for name, schema, table, _column in _INDEXES:
        op.drop_index(name, table_name=table, schema=schema, if_exists=True)
