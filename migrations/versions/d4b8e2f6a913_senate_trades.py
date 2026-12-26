"""Senate periodic transaction reports (STOCK Act trades) from efdsearch.senate.gov.

Revision ID: d4b8e2f6a913
Revises: a3d8e5b2c917
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "d4b8e2f6a913"
down_revision: str | Sequence[str] | None = "a3d8e5b2c917"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create typed tables for Senate PTR filings and trades without name-matching people."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.senate_trade_report (
            report_id text PRIMARY KEY,
            report_kind text NOT NULL CHECK (report_kind IN ('electronic', 'paper')),
            filing_year smallint NOT NULL,
            filed_on date,
            filed_on_text text,
            report_title text,
            report_url text NOT NULL,
            is_amendment boolean NOT NULL DEFAULT false,
            first_name text,
            last_name text,
            office text,
            heading_name text,
            read_status text NOT NULL CHECK (read_status IN ('read', 'empty', 'paper', 'no_table', 'not_published')),
            trades_expected smallint NOT NULL DEFAULT 0,
            source_artifact_id uuid REFERENCES ingest.artifact (artifact_id),
            source_run_id uuid REFERENCES ingest.run (run_id),
            person_id uuid REFERENCES core.person (person_id),
            link_status text NOT NULL DEFAULT 'no_official_id' CHECK (link_status IN ('no_official_id', 'linked')),
            raw_record jsonb NOT NULL,
            CHECK ((person_id IS NOT NULL) = (link_status = 'linked'))
        );

        CREATE INDEX IF NOT EXISTS senate_trade_report_year_idx
            ON fact.senate_trade_report (filing_year, filed_on);
        CREATE INDEX IF NOT EXISTS senate_trade_report_person_idx
            ON fact.senate_trade_report (person_id, filed_on)
            WHERE person_id IS NOT NULL;

        CREATE TABLE IF NOT EXISTS fact.senate_trade (
            report_id text NOT NULL REFERENCES fact.senate_trade_report (report_id) ON DELETE CASCADE,
            line_number smallint NOT NULL,
            published_row_number text,
            traded_on date,
            traded_on_text text,
            owner text,
            ticker text,
            ticker_text text,
            asset_name text,
            asset_type text,
            transaction_type text NOT NULL CHECK (transaction_type IN ('purchase', 'sale', 'exchange', 'other')),
            transaction_type_text text,
            is_partial_sale boolean NOT NULL DEFAULT false,
            amount_text text,
            amount_low numeric(14,2),
            amount_high numeric(14,2),
            comment text,
            raw_record jsonb NOT NULL,
            PRIMARY KEY (report_id, line_number)
        );

        CREATE INDEX IF NOT EXISTS senate_trade_ticker_idx
            ON fact.senate_trade (ticker, traded_on)
            WHERE ticker IS NOT NULL;

        COMMENT ON TABLE fact.senate_trade_report IS
            'One Senate periodic transaction report from efdsearch.senate.gov (2012-present). eFD publishes no BioGuide/LIS ID, so person_id stays NULL until a reviewed linking rule is approved.';
        COMMENT ON TABLE fact.senate_trade IS
            'One trade row from a Senate electronic PTR HTML table, preserving every published column including comment and raw_record. Amounts are published ranges, never exact figures.';
        COMMENT ON COLUMN fact.senate_trade.amount_high IS
            'Null when the report gives no upper limit (e.g. Over $50,000,000 or $50,000,001 -).';
        """
    )


def downgrade() -> None:
    """Drop Senate trade tables; retained HTML evidence stays in DATA_ROOT."""
    op.execute(
        "DROP TABLE IF EXISTS fact.senate_trade; "
        "DROP TABLE IF EXISTS fact.senate_trade_report;"
    )
