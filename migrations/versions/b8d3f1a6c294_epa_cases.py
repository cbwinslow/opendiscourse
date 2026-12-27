"""EPA federal environmental enforcement cases, defendants, facilities, and penalties.

Revision ID: b8d3f1a6c294
Revises: a7c2e9f4b183
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "b8d3f1a6c294"
down_revision: str | Sequence[str] | None = "a7c2e9f4b183"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create typed relational tables for EPA ECHO enforcement case downloads."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.epa_case_snapshot (
            snapshot_id uuid PRIMARY KEY,
            source_url text NOT NULL,
            enforcement_count integer NOT NULL DEFAULT 0,
            facility_count integer NOT NULL DEFAULT 0,
            penalty_count integer NOT NULL DEFAULT 0,
            defendant_count integer NOT NULL DEFAULT 0,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact (artifact_id),
            source_run_id uuid NOT NULL REFERENCES ingest.run (run_id)
        );

        CREATE TABLE IF NOT EXISTS fact.epa_case_enforcement (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_case_snapshot (snapshot_id) ON DELETE CASCADE,
            activity_id text NOT NULL,
            activity_name text,
            state_code text,
            region_code text,
            fiscal_year smallint,
            case_number text,
            case_name text,
            activity_type_code text,
            activity_type_desc text,
            activity_status_code text,
            activity_status_desc text,
            activity_status_date date,
            lead text,
            case_status_date date,
            doj_docket_nmbr text,
            enf_outcome_code text,
            enf_outcome_desc text,
            total_penalty_assessed_amt numeric(16,2),
            total_cost_recovery_amt numeric(16,2),
            total_comp_action_amt numeric(16,2),
            hq_division text,
            branch text,
            voluntary_self_disclosure_flag text,
            multimedia_flag text,
            enf_summary_text text,
            PRIMARY KEY (snapshot_id, activity_id)
        );
        CREATE INDEX IF NOT EXISTS epa_case_enforcement_state_fy_idx
            ON fact.epa_case_enforcement (state_code, fiscal_year);

        CREATE TABLE IF NOT EXISTS fact.epa_case_facility (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_case_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            activity_id text NOT NULL,
            case_number text,
            registry_id text,
            facility_name text,
            location_address text,
            city text,
            state_code text,
            zip text,
            primary_sic_code text,
            primary_naics_code text,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_case_facility_registry_idx
            ON fact.epa_case_facility (registry_id)
            WHERE registry_id IS NOT NULL;
        CREATE INDEX IF NOT EXISTS epa_case_facility_activity_idx
            ON fact.epa_case_facility (activity_id);

        CREATE TABLE IF NOT EXISTS fact.epa_case_penalty (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_case_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            activity_id text NOT NULL,
            case_number text,
            fed_penalty numeric(16,2),
            st_lcl_penalty numeric(16,2),
            total_sep numeric(16,2),
            compliance_action_cost numeric(16,2),
            federal_cost_recovery_amt numeric(16,2),
            state_local_cost_recovery_amt numeric(16,2),
            penalty_collected_amt numeric(16,2),
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_case_penalty_activity_idx
            ON fact.epa_case_penalty (activity_id);

        CREATE TABLE IF NOT EXISTS fact.epa_case_defendant (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_case_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            activity_id text NOT NULL,
            case_number text,
            defendant_name text,
            named_in_complaint_flag text,
            named_in_settlement_flag text,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_case_defendant_activity_idx
            ON fact.epa_case_defendant (activity_id);

        COMMENT ON TABLE fact.epa_case_snapshot IS
            'One retained download of EPA ECHO case_downloads.zip.';
        COMMENT ON TABLE fact.epa_case_enforcement IS
            'Federal environmental enforcement cases from CASE_ENFORCEMENTS.csv (all 25 published columns typed).';
        COMMENT ON TABLE fact.epa_case_facility IS
            'Facilities linked to EPA enforcement cases; joins to fact.epa_echo_facility on registry_id.';
        COMMENT ON TABLE fact.epa_case_penalty IS
            'Penalties, SEPs, compliance costs, and cost recoveries per EPA enforcement case.';
        COMMENT ON TABLE fact.epa_case_defendant IS
            'Named defendants in EPA enforcement complaints and settlements (never name-matched to core.person).';
        """
    )


def downgrade() -> None:
    """Drop EPA enforcement case tables; retained ZIP evidence stays in DATA_ROOT."""
    op.execute(
        "DROP TABLE IF EXISTS fact.epa_case_defendant; "
        "DROP TABLE IF EXISTS fact.epa_case_penalty; "
        "DROP TABLE IF EXISTS fact.epa_case_facility; "
        "DROP TABLE IF EXISTS fact.epa_case_enforcement; "
        "DROP TABLE IF EXISTS fact.epa_case_snapshot;"
    )
