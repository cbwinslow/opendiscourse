"""House stock trade reports and the trades in them, with a reviewed member link.

Revision ID: c4f7a2e9b816
Revises: b8e4c1a7d925
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c4f7a2e9b816"
down_revision: str | Sequence[str] | None = "b8e4c1a7d925"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.house_trade_report (
            document_id uuid PRIMARY KEY REFERENCES core.document (document_id) ON DELETE CASCADE,
            doc_id text NOT NULL UNIQUE,
            filing_year smallint NOT NULL,
            filed_on date,
            source_artifact_id uuid REFERENCES ingest.artifact (artifact_id),
            read_status text NOT NULL CHECK (read_status IN ('read', 'count_mismatch', 'no_trades', 'scanned', 'not_published')),
            filer_status text,
            seat text,
            signed_on date,
            trades_expected smallint NOT NULL DEFAULT 0,
            report_text text,
            person_id uuid REFERENCES core.person (person_id),
            link_status text NOT NULL DEFAULT 'not_checked' CHECK (link_status IN
                ('linked', 'not_checked', 'not_a_member_filing', 'seat_differs', 'no_sitting_member', 'several_members', 'name_conflict')),
            CHECK ((person_id IS NOT NULL) = (link_status = 'linked'))
        );
        CREATE INDEX IF NOT EXISTS house_trade_report_person_idx ON fact.house_trade_report (person_id, filed_on) WHERE person_id IS NOT NULL;

        CREATE TABLE IF NOT EXISTS fact.house_trade (
            document_id uuid NOT NULL REFERENCES fact.house_trade_report (document_id) ON DELETE CASCADE,
            line_number smallint NOT NULL,
            transaction_id text,
            owner_code text CHECK (owner_code IN ('SP', 'DC', 'JT')),
            asset text NOT NULL,
            ticker text,
            asset_type_code text,
            transaction_type text NOT NULL CHECK (transaction_type IN ('purchase', 'sale', 'exchange')),
            is_partial_sale boolean NOT NULL,
            traded_on date,
            notified_on date,
            amount_text text NOT NULL,
            amount_low numeric(14,2),
            amount_high numeric(14,2),
            gain_over_200 boolean,
            filing_status text,
            held_in text,
            description text,
            location text,
            comments text,
            PRIMARY KEY (document_id, line_number)
        );
        CREATE INDEX IF NOT EXISTS house_trade_ticker_idx ON fact.house_trade (ticker, traded_on) WHERE ticker IS NOT NULL;

        COMMENT ON TABLE fact.house_trade_report IS
            'One House periodic transaction report. person_id is set only where the reviewed seat rule finds exactly one member; see link_status.';
        COMMENT ON TABLE fact.house_trade IS 'One trade as printed. The House publishes amount ranges, never exact amounts.';
        COMMENT ON COLUMN fact.house_trade.amount_high IS 'Null when the form gives no upper limit (Over $50,000,000).';
        COMMENT ON COLUMN fact.house_trade.gain_over_200 IS 'Null where the check box cannot be read from the file.';
        COMMENT ON COLUMN fact.house_trade.traded_on IS 'Null when the filer typed an impossible date; report_text keeps what was printed.';
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS fact.house_trade; DROP TABLE IF EXISTS fact.house_trade_report;")
