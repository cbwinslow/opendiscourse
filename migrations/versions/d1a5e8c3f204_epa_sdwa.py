"""EPA Safe Drinking Water Act (SDWA) bulk tables.

Revision ID: d1a5e8c3f204
Revises: c9e4a2b7d153
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "d1a5e8c3f204"
down_revision: str | Sequence[str] | None = "c9e4a2b7d153"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create typed tables for all 11 CSV files in EPA SDWA_latest_downloads.zip."""
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_snapshot (
            snapshot_id uuid PRIMARY KEY,
            source_url text NOT NULL,
            ref_code_count integer NOT NULL DEFAULT 0,
            ref_ansi_count integer NOT NULL DEFAULT 0,
            pws_count integer NOT NULL DEFAULT 0,
            geo_area_count integer NOT NULL DEFAULT 0,
            service_area_count integer NOT NULL DEFAULT 0,
            facility_count integer NOT NULL DEFAULT 0,
            event_count integer NOT NULL DEFAULT 0,
            lcr_sample_count integer NOT NULL DEFAULT 0,
            pn_violation_count integer NOT NULL DEFAULT 0,
            site_visit_count integer NOT NULL DEFAULT 0,
            violation_count integer NOT NULL DEFAULT 0,
            total_row_count bigint NOT NULL DEFAULT 0,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact (artifact_id),
            source_run_id uuid NOT NULL REFERENCES ingest.run (run_id)
        );

        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_ref_code (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_sdwa_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            value_type text,
            value_code text,
            value_description text,
            PRIMARY KEY (snapshot_id, row_number)
        );

        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_ref_ansi (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_sdwa_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            ansi_state_code text,
            ansi_entity_code text,
            ansi_name text,
            state_code text,
            PRIMARY KEY (snapshot_id, row_number)
        );

        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_pws (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_sdwa_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            submission_year_quarter text,
            pwsid text NOT NULL,
            pws_name text,
            primacy_agency_code text,
            epa_region text,
            pws_activity_code text,
            pws_deactivation_date date,
            pws_type_code text,
            dbpr_schedule_cat_code text,
            cds_id text,
            gw_sw_code text,
            lt2_schedule_cat_code text,
            owner_type_code text,
            population_served_count bigint,
            pop_cat_2_code text,
            pop_cat_3_code text,
            pop_cat_4_code text,
            pop_cat_5_code text,
            pop_cat_11_code text,
            primacy_type text,
            primary_source_code text,
            is_grant_eligible_ind text,
            is_wholesaler_ind text,
            is_school_or_daycare_ind text,
            service_connections_count bigint,
            submission_status_code text,
            org_name text,
            admin_name text,
            email_addr text,
            phone_number text,
            phone_ext_number text,
            fax_number text,
            alt_phone_number text,
            address_line1 text,
            address_line2 text,
            city_name text,
            zip_code text,
            country_code text,
            first_reported_date date,
            last_reported_date date,
            state_code text,
            source_water_protection_code text,
            source_protection_begin_date date,
            outstanding_performer text,
            outstanding_perform_begin_date date,
            reduced_rtcr_monitoring text,
            reduced_monitoring_begin_date date,
            reduced_monitoring_end_date date,
            seasonal_startup_system text,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_sdwa_pws_pwsid_idx ON fact.epa_sdwa_pws (pwsid);
        CREATE INDEX IF NOT EXISTS epa_sdwa_pws_state_zip_idx ON fact.epa_sdwa_pws (state_code, zip_code);

        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_geo_area (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_sdwa_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            submission_year_quarter text,
            pwsid text NOT NULL,
            geo_id text,
            area_type_code text,
            tribal_code text,
            state_served text,
            ansi_entity_code text,
            zip_code_served text,
            city_served text,
            county_served text,
            last_reported_date date,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_sdwa_geo_area_pwsid_idx ON fact.epa_sdwa_geo_area (pwsid);
        CREATE INDEX IF NOT EXISTS epa_sdwa_geo_area_state_county_idx ON fact.epa_sdwa_geo_area (state_served, county_served);

        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_service_area (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_sdwa_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            submission_year_quarter text,
            pwsid text NOT NULL,
            service_area_type_code text,
            is_primary_service_area_code text,
            first_reported_date date,
            last_reported_date date,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_sdwa_service_area_pwsid_idx ON fact.epa_sdwa_service_area (pwsid);

        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_facility (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_sdwa_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            submission_year_quarter text,
            pwsid text NOT NULL,
            facility_id text,
            facility_name text,
            state_facility_id text,
            facility_activity_code text,
            facility_deactivation_date date,
            facility_type_code text,
            submission_status_code text,
            is_source_ind text,
            water_type_code text,
            availability_code text,
            seller_treatment_code text,
            seller_pwsid text,
            seller_pws_name text,
            filtration_status_code text,
            is_source_treated_ind text,
            first_reported_date date,
            last_reported_date date,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_sdwa_facility_pwsid_idx ON fact.epa_sdwa_facility (pwsid);

        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_event (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_sdwa_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            submission_year_quarter text,
            pwsid text NOT NULL,
            event_schedule_id text,
            event_end_date date,
            event_actual_date date,
            event_comments_text text,
            event_milestone_code text,
            event_reason_code text,
            first_reported_date date,
            last_reported_date date,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_sdwa_event_pwsid_idx ON fact.epa_sdwa_event (pwsid);

        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_lcr_sample (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_sdwa_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            submission_year_quarter text,
            pwsid text NOT NULL,
            sample_id text,
            sampling_end_date date,
            sampling_start_date date,
            reconciliation_id text,
            sample_first_reported_date date,
            sample_last_reported_date date,
            sar_id text,
            contaminant_code text,
            result_sign_code text,
            sample_measure numeric(18,6),
            unit_of_measure text,
            sar_first_reported_date date,
            sar_last_reported_date date,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_sdwa_lcr_sample_pwsid_idx ON fact.epa_sdwa_lcr_sample (pwsid);
        CREATE INDEX IF NOT EXISTS epa_sdwa_lcr_sample_contaminant_idx ON fact.epa_sdwa_lcr_sample (contaminant_code);

        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_pn_violation (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_sdwa_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            submission_year_quarter text,
            pwsid text NOT NULL,
            pn_violation_id text,
            related_violation_id text,
            compl_per_begin_date date,
            compl_per_end_date date,
            non_compl_per_begin_date date,
            non_compl_per_end_date date,
            violation_code text,
            contaminant_code text,
            first_reported_date date,
            last_reported_date date,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_sdwa_pn_violation_pwsid_idx ON fact.epa_sdwa_pn_violation (pwsid);

        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_site_visit (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_sdwa_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            submission_year_quarter text,
            pwsid text NOT NULL,
            visit_id text,
            visit_date date,
            agency_type_code text,
            visit_reason_code text,
            management_ops_eval_code text,
            source_water_eval_code text,
            security_eval_code text,
            pumps_eval_code text,
            other_eval_code text,
            compliance_eval_code text,
            data_verification_eval_code text,
            treatment_eval_code text,
            finished_water_stor_eval_code text,
            distribution_eval_code text,
            financial_eval_code text,
            visit_comments text,
            first_reported_date date,
            last_reported_date date,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_sdwa_site_visit_pwsid_idx ON fact.epa_sdwa_site_visit (pwsid);

        CREATE TABLE IF NOT EXISTS fact.epa_sdwa_violation (
            snapshot_id uuid NOT NULL REFERENCES fact.epa_sdwa_snapshot (snapshot_id) ON DELETE CASCADE,
            row_number integer NOT NULL,
            submission_year_quarter text,
            pwsid text NOT NULL,
            violation_id text,
            facility_id text,
            compl_per_begin_date date,
            compl_per_end_date date,
            non_compl_per_begin_date date,
            non_compl_per_end_date date,
            pws_deactivation_date date,
            violation_code text,
            violation_category_code text,
            is_health_based_ind text,
            contaminant_code text,
            viol_measure numeric(18,6),
            unit_of_measure text,
            federal_mcl text,
            state_mcl text,
            is_major_viol_ind text,
            severity_ind_cnt integer,
            calculated_rtc_date date,
            violation_status text,
            public_notification_tier text,
            calculated_pub_notif_tier text,
            viol_originator_code text,
            sample_result_id text,
            corrective_action_id text,
            rule_code text,
            rule_group_code text,
            rule_family_code text,
            viol_first_reported_date date,
            viol_last_reported_date date,
            enforcement_id text,
            enforcement_date date,
            enforcement_action_type_code text,
            enf_action_category text,
            enf_originator_code text,
            enf_first_reported_date date,
            enf_last_reported_date date,
            PRIMARY KEY (snapshot_id, row_number)
        );
        CREATE INDEX IF NOT EXISTS epa_sdwa_violation_pwsid_idx ON fact.epa_sdwa_violation (pwsid);
        CREATE INDEX IF NOT EXISTS epa_sdwa_violation_contaminant_idx ON fact.epa_sdwa_violation (contaminant_code);
        CREATE INDEX IF NOT EXISTS epa_sdwa_violation_health_idx
            ON fact.epa_sdwa_violation (is_health_based_ind)
            WHERE is_health_based_ind = 'Y';

        COMMENT ON TABLE fact.epa_sdwa_snapshot IS
            'One retained download of EPA SDWA_latest_downloads.zip (all 11 published CSVs).';
        """
    )


def downgrade() -> None:
    """Drop EPA SDWA tables in reverse dependency order."""
    op.execute(
        """
        DROP TABLE IF EXISTS fact.epa_sdwa_violation;
        DROP TABLE IF EXISTS fact.epa_sdwa_site_visit;
        DROP TABLE IF EXISTS fact.epa_sdwa_pn_violation;
        DROP TABLE IF EXISTS fact.epa_sdwa_lcr_sample;
        DROP TABLE IF EXISTS fact.epa_sdwa_event;
        DROP TABLE IF EXISTS fact.epa_sdwa_facility;
        DROP TABLE IF EXISTS fact.epa_sdwa_service_area;
        DROP TABLE IF EXISTS fact.epa_sdwa_geo_area;
        DROP TABLE IF EXISTS fact.epa_sdwa_pws;
        DROP TABLE IF EXISTS fact.epa_sdwa_ref_ansi;
        DROP TABLE IF EXISTS fact.epa_sdwa_ref_code;
        DROP TABLE IF EXISTS fact.epa_sdwa_snapshot;
        """
    )
