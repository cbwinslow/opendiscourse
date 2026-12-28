"""CBO Open Data repository (US-CBO/cbo-data) tables.

Revision ID: b5d0f3a2c948
Revises: a4c9e2f1b837
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "b5d0f3a2c948"
down_revision: str | Sequence[str] | None = "a4c9e2f1b837"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create tables for all 13 US-CBO/cbo-data CSV datasets across vintages."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.cbo_open_data_snapshot (
            snapshot_id uuid PRIMARY KEY,
            source_run_id uuid NOT NULL REFERENCES ingest.run (run_id),
            catalog_generated_at text,
            dataset_count integer NOT NULL DEFAULT 0,
            file_count integer NOT NULL DEFAULT 0,
            series_row_count bigint NOT NULL DEFAULT 0,
            spending_account_row_count bigint NOT NULL DEFAULT 0,
            total_row_count bigint NOT NULL DEFAULT 0,
            loaded_at timestamp with time zone NOT NULL DEFAULT now()
        );

        CREATE TABLE IF NOT EXISTS fact.cbo_open_data_file (
            file_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            snapshot_id uuid NOT NULL REFERENCES fact.cbo_open_data_snapshot (snapshot_id) ON DELETE CASCADE,
            dataset_identifier text NOT NULL,
            publication_id text,
            vintage text NOT NULL,
            file_type text,
            file_name text NOT NULL,
            download_url text NOT NULL,
            source_artifact_id uuid REFERENCES ingest.artifact (artifact_id),
            row_count integer NOT NULL DEFAULT 0,
            loaded_at timestamp with time zone NOT NULL DEFAULT now()
        );

        CREATE INDEX IF NOT EXISTS cbo_open_data_file_snap_ds_idx
            ON fact.cbo_open_data_file (snapshot_id, dataset_identifier, vintage);

        CREATE TABLE IF NOT EXISTS fact.cbo_open_data_observation (
            snapshot_id uuid NOT NULL REFERENCES fact.cbo_open_data_snapshot (snapshot_id) ON DELETE CASCADE,
            file_id uuid NOT NULL REFERENCES fact.cbo_open_data_file (file_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            dataset_identifier text NOT NULL,
            vintage text NOT NULL,
            file_type text,
            period_text text NOT NULL,
            period_year smallint,
            variable text NOT NULL,
            value_num double precision,
            value_text text,
            raw_record jsonb NOT NULL,
            PRIMARY KEY (file_id, row_number)
        );

        CREATE INDEX IF NOT EXISTS cbo_obs_ds_vintage_year_idx
            ON fact.cbo_open_data_observation (dataset_identifier, vintage, period_year);
        CREATE INDEX IF NOT EXISTS cbo_obs_variable_year_idx
            ON fact.cbo_open_data_observation (variable, period_year);

        CREATE TABLE IF NOT EXISTS fact.cbo_spending_account_projection (
            snapshot_id uuid NOT NULL REFERENCES fact.cbo_open_data_snapshot (snapshot_id) ON DELETE CASCADE,
            file_id uuid NOT NULL REFERENCES fact.cbo_open_data_file (file_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            vintage text NOT NULL,
            period_text text NOT NULL,
            fiscal_year smallint,
            tin text,
            title text,
            disc_or_mand text,
            category text,
            agency text,
            bureau text,
            function_code text,
            subfunction_code text,
            off_budget text,
            budget_authority_millions double precision,
            outlays_millions double precision,
            raw_record jsonb NOT NULL,
            PRIMARY KEY (file_id, row_number)
        );

        CREATE INDEX IF NOT EXISTS cbo_spend_tin_fy_idx
            ON fact.cbo_spending_account_projection (tin, fiscal_year)
            WHERE tin IS NOT NULL;
        CREATE INDEX IF NOT EXISTS cbo_spend_agency_fy_idx
            ON fact.cbo_spending_account_projection (agency, fiscal_year)
            WHERE agency IS NOT NULL;
        CREATE INDEX IF NOT EXISTS cbo_spend_func_fy_idx
            ON fact.cbo_spending_account_projection (function_code, fiscal_year)
            WHERE function_code IS NOT NULL;
        CREATE INDEX IF NOT EXISTS cbo_spend_vintage_fy_idx
            ON fact.cbo_spending_account_projection (vintage, fiscal_year);
        """
    )


def downgrade() -> None:
    """Drop CBO Open Data tables."""
    op.execute(
        """
        DROP TABLE IF EXISTS fact.cbo_spending_account_projection;
        DROP TABLE IF EXISTS fact.cbo_open_data_observation;
        DROP TABLE IF EXISTS fact.cbo_open_data_file;
        DROP TABLE IF EXISTS fact.cbo_open_data_snapshot;
        """
    )
