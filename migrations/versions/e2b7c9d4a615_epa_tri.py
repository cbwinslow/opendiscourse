"""EPA Toxics Release Inventory (TRI) Basic Plus tables.

Revision ID: e2b7c9d4a615
Revises: d1a5e8c3f204
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "e2b7c9d4a615"
down_revision: str | Sequence[str] | None = "d1a5e8c3f204"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create tables for all 10 EPA TRI Basic Plus file types (1987-present)."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.epa_tri_snapshot (
            snapshot_id uuid PRIMARY KEY,
            reporting_year smallint NOT NULL,
            epa_version_date text,
            source_url text NOT NULL,
            file_count integer NOT NULL DEFAULT 0,
            total_row_count bigint NOT NULL DEFAULT 0,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact (artifact_id),
            source_run_id uuid NOT NULL REFERENCES ingest.run (run_id),
            loaded_at timestamp with time zone NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS epa_tri_snapshot_year_idx
            ON fact.epa_tri_snapshot (reporting_year);

        CREATE TABLE IF NOT EXISTS fact.epa_tri_file (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_tri_snapshot (snapshot_id) ON DELETE CASCADE,
            file_type text NOT NULL,
            member_name text NOT NULL,
            header_count integer NOT NULL,
            row_count bigint NOT NULL DEFAULT 0,
            epa_stamp text,
            headers jsonb NOT NULL,
            notes text,
            PRIMARY KEY (snapshot_id, file_type)
        );

        CREATE TABLE IF NOT EXISTS fact.epa_tri_record (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_tri_snapshot (snapshot_id) ON DELETE CASCADE,
            reporting_year smallint NOT NULL,
            file_type text NOT NULL,
            row_number integer NOT NULL,
            form_type text,
            trifid text,
            document_control_number text,
            facility_name text,
            city text,
            county text,
            state text,
            zip_code text,
            latitude double precision,
            longitude double precision,
            primary_naics text,
            cas_number text,
            tri_chem_id text,
            chemical_name text,
            parent_company_name text,
            payload jsonb NOT NULL,
            PRIMARY KEY (snapshot_id, file_type, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_tri_record_year_type_idx
            ON fact.epa_tri_record (reporting_year, file_type);
        CREATE INDEX IF NOT EXISTS epa_tri_record_trifid_idx
            ON fact.epa_tri_record (trifid)
            WHERE trifid IS NOT NULL;
        CREATE INDEX IF NOT EXISTS epa_tri_record_state_zip_idx
            ON fact.epa_tri_record (state, zip_code)
            WHERE state IS NOT NULL;
        CREATE INDEX IF NOT EXISTS epa_tri_record_cas_idx
            ON fact.epa_tri_record (cas_number)
            WHERE cas_number IS NOT NULL;
        CREATE INDEX IF NOT EXISTS epa_tri_record_dcn_idx
            ON fact.epa_tri_record (document_control_number)
            WHERE document_control_number IS NOT NULL;
        """
    )


def downgrade() -> None:
    """Drop EPA TRI Basic Plus tables."""
    op.execute(
        """
        DROP TABLE IF EXISTS fact.epa_tri_record;
        DROP TABLE IF EXISTS fact.epa_tri_file;
        DROP TABLE IF EXISTS fact.epa_tri_snapshot;
        """
    )
