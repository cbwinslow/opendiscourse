"""Say in the database why six tables of ``core`` and ``fact`` hold no rows.

An empty table looks like a failed load. Each of these is empty on purpose, and its comment now says what it waits for.

Revision ID: b6e1d4f7a392
Revises: c3f9a6d1e284
"""

from __future__ import annotations

from alembic import op

revision = "b6e1d4f7a392"
down_revision = "c3f9a6d1e284"
branch_labels = None
depends_on = None

_INSTRUMENT = "Kept because disclosures may later need an identifier for a security (docs/adr/0002-schema-invariants.md)."
_HOUSING = (
    "Filled only by the older archive loader (ingestion/acs_archive.py), which is run by hand. "
    "The Census survey records themselves are in fact.acs_pums_person, fact.acs_pums_housing and fact.ahs_record."
)
REASONS = {
    "core.embedding": "Empty on purpose: waits for the search of bill text by meaning (docs/adr/0016-pgvector-hnsw-hybrid-rag.md). Word search uses core.document_chunk.",
    "core.housing_archive_release": f"Empty on purpose: releases of the housing survey archive. {_HOUSING}",
    "core.housing_microdata_projection": f"Empty on purpose: a short selection of housing survey columns. {_HOUSING}",
    "core.instrument": f"Empty on purpose: no loaded source identifies securities yet. {_INSTRUMENT}",
    "core.instrument_symbol": f"Empty on purpose: ticker symbols of core.instrument, which is empty too. {_INSTRUMENT}",
    "fact.market_bar": "Empty on purpose: market prices are not loaded. Kept with core.instrument (docs/adr/0002-schema-invariants.md).",
}


def upgrade() -> None:
    """Write one comment on each empty table."""
    for table, reason in REASONS.items():
        op.execute(f"COMMENT ON TABLE {table} IS '{reason}'")


def downgrade() -> None:
    """Remove the comments; these tables had none before."""
    for table in REASONS:
        op.execute(f"COMMENT ON TABLE {table} IS NULL")
