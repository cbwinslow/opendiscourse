"""Itemized individual contributions since 1980: ``fact.fec_individual_item``, its files and blocks, and the view to read.

Revision ID: c6d8f1a3e540
Revises: a4e9c7b2d156
"""

from __future__ import annotations

from alembic import op

revision = "c6d8f1a3e540"
down_revision = "a4e9c7b2d156"
branch_labels = None
depends_on = None

TEXT_COLUMNS = (
    "amndt_ind", "rpt_tp", "transaction_pgi", "image_num", "transaction_tp", "entity_tp", "name", "city", "state", "zip_code",
    "employer", "occupation", "other_id", "tran_id", "file_num", "memo_cd", "memo_text",
)


def upgrade() -> None:
    """Create the three tables, empty and uncompressed, and the view that hides unfinished files."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.fec_individual_file (
            file_no integer PRIMARY KEY,
            cycle smallint NOT NULL,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact (artifact_id),
            row_count integer,
            amount_total numeric(18, 2),
            started_at timestamptz NOT NULL DEFAULT now(),
            completed_at timestamptz,
            CONSTRAINT fec_individual_file_complete_check
                CHECK (completed_at IS NULL OR (row_count IS NOT NULL AND amount_total IS NOT NULL))
        );
        CREATE UNIQUE INDEX IF NOT EXISTS fec_individual_file_cycle_key ON fact.fec_individual_file (cycle) WHERE completed_at IS NOT NULL;
        CREATE TABLE IF NOT EXISTS fact.fec_individual_block (
            load_key integer PRIMARY KEY,
            file_no integer NOT NULL REFERENCES fact.fec_individual_file (file_no) ON DELETE CASCADE,
            row_count integer NOT NULL,
            amount_total numeric(18, 2) NOT NULL
        );
        """
    )
    op.execute(
        "CREATE TABLE IF NOT EXISTS fact.fec_individual_item (load_key integer NOT NULL, sub_id bigint NOT NULL, source_line integer NOT NULL, "
        "cycle smallint NOT NULL, cmte_id text NOT NULL, transaction_date date, transaction_date_text text, transaction_amt numeric(14, 2), "
        + ", ".join(f"{name} text" for name in TEXT_COLUMNS) + ", PRIMARY KEY (load_key, sub_id))"
    )
    op.execute("CREATE INDEX IF NOT EXISTS fec_individual_item_cmte_idx ON fact.fec_individual_item (cmte_id, transaction_date, sub_id)")
    op.execute(
        "CREATE OR REPLACE VIEW fact.fec_individual_contribution AS SELECT i.cycle, i.sub_id, i.cmte_id, i.transaction_date, i.transaction_date_text, "
        "i.transaction_amt, " + ", ".join(f"i.{name}" for name in TEXT_COLUMNS) + ", i.source_line, f.source_artifact_id "
        "FROM fact.fec_individual_item i JOIN fact.fec_individual_file f ON f.file_no = i.load_key / 1000 AND f.completed_at IS NOT NULL"
    )
    op.execute(
        "COMMENT ON VIEW fact.fec_individual_contribution IS 'Itemized contributions by individuals, completely loaded cycles only. "
        "52 U.S.C. 30111(a)(4): names and addresses may not be sold or used to solicit contributions or for commercial purposes. "
        "Contributors have no official identifier: never treat equal names as one person.'"
    )


def downgrade() -> None:
    """Remove the view and the tables; the published files stay."""
    op.execute("DROP VIEW IF EXISTS fact.fec_individual_contribution")
    for table in ("item", "block", "file"):
        op.execute(f"DROP TABLE IF EXISTS fact.fec_individual_{table}")
