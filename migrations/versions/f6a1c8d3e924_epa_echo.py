"""EPA ECHO regulated environmental facilities (CAA, CWA, RCRA, SDWA, TRI, GHG).

Revision ID: f6a1c8d3e924
Revises: e5c9a3b7d142
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "f6a1c8d3e924"
down_revision: str | Sequence[str] | None = "e5c9a3b7d142"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create typed tables for EPA ECHO Exporter snapshots and facilities."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.epa_echo_snapshot (
            snapshot_id uuid PRIMARY KEY,
            source_url text NOT NULL,
            member_name text NOT NULL,
            row_count integer NOT NULL DEFAULT 0,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact (artifact_id),
            source_run_id uuid NOT NULL REFERENCES ingest.run (run_id)
        );

        CREATE TABLE IF NOT EXISTS fact.epa_echo_facility (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_echo_snapshot (snapshot_id) ON DELETE CASCADE,
            source_row_number integer NOT NULL,
            registry_id text,
            fac_name text,
            fac_street text,
            fac_city text,
            fac_state text,
            fac_zip text,
            fac_county text,
            fac_fips_code text,
            fac_epa_region text,
            fac_indian_cntry_flg text,
            fac_federal_flg text,
            fac_federal_agency text,
            fac_lat double precision,
            fac_long double precision,
            fac_derived_stcty_fips text,
            fac_derived_zip text,
            fac_derived_cd113 text,
            fac_derived_cb2010 text,
            fac_derived_huc text,
            fac_derived_wbd text,
            fac_percent_minority double precision,
            fac_pop_den double precision,
            fac_major_flag text,
            fac_active_flag text,
            fac_compliance_status text,
            fac_snc_flg text,
            fac_inspection_count integer,
            fac_date_last_inspection date,
            fac_informal_count integer,
            fac_formal_action_count integer,
            fac_penalty_count integer,
            fac_total_penalties numeric(16,2),
            fac_date_last_penalty date,
            fac_last_penalty_amt numeric(16,2),
            fac_qtrs_with_nc integer,
            fac_programs_with_snc integer,
            air_flag text,
            npdes_flag text,
            sdwis_flag text,
            rcra_flag text,
            tri_flag text,
            tri_reporter text,
            ghg_flag text,
            caa_penalties numeric(16,2),
            cwa_penalties numeric(16,2),
            rcra_penalties numeric(16,2),
            fec_number_of_cases integer,
            fec_total_penalties numeric(16,2),
            tri_releases_transfers numeric(18,4),
            tri_on_site_releases numeric(18,4),
            tri_off_site_transfers numeric(18,4),
            ghg_co2_releases numeric(18,4),
            fac_sic_codes text,
            fac_naics_codes text,
            dfr_url text,
            raw_record jsonb NOT NULL,
            PRIMARY KEY (snapshot_id, source_row_number)
        );

        CREATE INDEX IF NOT EXISTS epa_echo_facility_registry_idx
            ON fact.epa_echo_facility (registry_id)
            WHERE registry_id IS NOT NULL;

        CREATE INDEX IF NOT EXISTS epa_echo_facility_state_county_idx
            ON fact.epa_echo_facility (fac_state, fac_derived_stcty_fips);
        CREATE INDEX IF NOT EXISTS epa_echo_facility_cd113_idx
            ON fact.epa_echo_facility (fac_derived_cd113)
            WHERE fac_derived_cd113 IS NOT NULL;
        CREATE INDEX IF NOT EXISTS epa_echo_facility_penalties_idx
            ON fact.epa_echo_facility (fac_total_penalties DESC)
            WHERE fac_total_penalties > 0;

        COMMENT ON TABLE fact.epa_echo_snapshot IS
            'One retained download of EPA ECHO echo_exporter.zip.';
        COMMENT ON TABLE fact.epa_echo_facility IS
            'One EPA-regulated facility from ECHO_EXPORTER.csv (~1.5M+ rows), with typed filter/outcome columns and all 133 published columns preserved in raw_record (jsonb).';
        """
    )


def downgrade() -> None:
    """Drop EPA ECHO tables; retained ZIP evidence stays in DATA_ROOT."""
    op.execute(
        "DROP TABLE IF EXISTS fact.epa_echo_facility; "
        "DROP TABLE IF EXISTS fact.epa_echo_snapshot;"
    )
