"""DOJ Foreign Agents Registration Act (FARA) bulk tables.

Revision ID: f3c8d1e5b726
Revises: e2b7c9d4a615
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "f3c8d1e5b726"
down_revision: str | Sequence[str] | None = "e2b7c9d4a615"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create tables for all 4 DOJ FARA daily bulk CSV files."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.doj_fara_snapshot (
            snapshot_id uuid PRIMARY KEY,
            source_run_id uuid NOT NULL REFERENCES ingest.run (run_id),
            registrant_count integer NOT NULL DEFAULT 0,
            foreign_principal_count integer NOT NULL DEFAULT 0,
            short_form_count integer NOT NULL DEFAULT 0,
            document_count integer NOT NULL DEFAULT 0,
            total_row_count bigint NOT NULL DEFAULT 0,
            shifted_row_count integer NOT NULL DEFAULT 0,
            loaded_at timestamp with time zone NOT NULL DEFAULT now()
        );

        CREATE TABLE IF NOT EXISTS fact.doj_fara_registrant (
            snapshot_id uuid NOT NULL REFERENCES fact.doj_fara_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            registration_number text,
            registration_date date,
            termination_date date,
            name text,
            business_name text,
            address_1 text,
            address_2 text,
            city text,
            state text,
            zip text,
            raw_record jsonb,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS doj_fara_registrant_reg_idx
            ON fact.doj_fara_registrant (registration_number);

        CREATE TABLE IF NOT EXISTS fact.doj_fara_foreign_principal (
            snapshot_id uuid NOT NULL REFERENCES fact.doj_fara_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            foreign_principal_termination_date date,
            foreign_principal text,
            foreign_principal_registration_date date,
            country_represented text,
            registration_number text,
            registrant_date date,
            registrant_name text,
            address_1 text,
            address_2 text,
            city text,
            state text,
            zip text,
            raw_record jsonb,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS doj_fara_fp_reg_idx
            ON fact.doj_fara_foreign_principal (registration_number);
        CREATE INDEX IF NOT EXISTS doj_fara_fp_country_idx
            ON fact.doj_fara_foreign_principal (country_represented);

        CREATE TABLE IF NOT EXISTS fact.doj_fara_short_form (
            snapshot_id uuid NOT NULL REFERENCES fact.doj_fara_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            short_form_termination_date date,
            short_form_date date,
            short_form_last_name text,
            short_form_first_name text,
            registration_number text,
            registration_date date,
            registrant_name text,
            address_1 text,
            address_2 text,
            city text,
            state text,
            zip text,
            raw_record jsonb,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS doj_fara_sf_reg_idx
            ON fact.doj_fara_short_form (registration_number);

        CREATE TABLE IF NOT EXISTS fact.doj_fara_document (
            snapshot_id uuid NOT NULL REFERENCES fact.doj_fara_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            date_stamped date,
            registrant_name text,
            registration_number text,
            document_type text,
            short_form_name text,
            foreign_principal_name text,
            foreign_principal_country text,
            url text,
            raw_record jsonb,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS doj_fara_doc_reg_idx
            ON fact.doj_fara_document (registration_number);
        CREATE INDEX IF NOT EXISTS doj_fara_doc_country_idx
            ON fact.doj_fara_document (foreign_principal_country);
        """
    )


def downgrade() -> None:
    """Drop DOJ FARA tables."""
    op.execute(
        """
        DROP TABLE IF EXISTS fact.doj_fara_document;
        DROP TABLE IF EXISTS fact.doj_fara_short_form;
        DROP TABLE IF EXISTS fact.doj_fara_foreign_principal;
        DROP TABLE IF EXISTS fact.doj_fara_registrant;
        DROP TABLE IF EXISTS fact.doj_fara_snapshot;
        """
    )
