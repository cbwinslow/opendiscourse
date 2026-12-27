"""SQL and COPY helpers for EPA Safe Drinking Water Act bulk data (``epa.sdwa``)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import psycopg

REF_CODE_COLS = ("snapshot_id", "row_number", "value_type", "value_code", "value_description")

REF_ANSI_COLS = ("snapshot_id", "row_number", "ansi_state_code", "ansi_entity_code", "ansi_name", "state_code")

PWS_COLS = (
    "snapshot_id", "row_number", "submission_year_quarter", "pwsid", "pws_name",
    "primacy_agency_code", "epa_region", "pws_activity_code", "pws_deactivation_date",
    "pws_type_code", "dbpr_schedule_cat_code", "cds_id", "gw_sw_code",
    "lt2_schedule_cat_code", "owner_type_code", "population_served_count",
    "pop_cat_2_code", "pop_cat_3_code", "pop_cat_4_code", "pop_cat_5_code",
    "pop_cat_11_code", "primacy_type", "primary_source_code", "is_grant_eligible_ind",
    "is_wholesaler_ind", "is_school_or_daycare_ind", "service_connections_count",
    "submission_status_code", "org_name", "admin_name", "email_addr", "phone_number",
    "phone_ext_number", "fax_number", "alt_phone_number", "address_line1",
    "address_line2", "city_name", "zip_code", "country_code", "first_reported_date",
    "last_reported_date", "state_code", "source_water_protection_code",
    "source_protection_begin_date", "outstanding_performer",
    "outstanding_perform_begin_date", "reduced_rtcr_monitoring",
    "reduced_monitoring_begin_date", "reduced_monitoring_end_date",
    "seasonal_startup_system",
)

GEO_COLS = (
    "snapshot_id", "row_number", "submission_year_quarter", "pwsid", "geo_id",
    "area_type_code", "tribal_code", "state_served", "ansi_entity_code",
    "zip_code_served", "city_served", "county_served", "last_reported_date",
)

SERVICE_AREA_COLS = (
    "snapshot_id", "row_number", "submission_year_quarter", "pwsid",
    "service_area_type_code", "is_primary_service_area_code",
    "first_reported_date", "last_reported_date",
)

FACILITY_COLS = (
    "snapshot_id", "row_number", "submission_year_quarter", "pwsid", "facility_id",
    "facility_name", "state_facility_id", "facility_activity_code",
    "facility_deactivation_date", "facility_type_code", "submission_status_code",
    "is_source_ind", "water_type_code", "availability_code",
    "seller_treatment_code", "seller_pwsid", "seller_pws_name",
    "filtration_status_code", "is_source_treated_ind",
    "first_reported_date", "last_reported_date",
)

EVENT_COLS = (
    "snapshot_id", "row_number", "submission_year_quarter", "pwsid",
    "event_schedule_id", "event_end_date", "event_actual_date",
    "event_comments_text", "event_milestone_code", "event_reason_code",
    "first_reported_date", "last_reported_date",
)

LCR_SAMPLE_COLS = (
    "snapshot_id", "row_number", "submission_year_quarter", "pwsid", "sample_id",
    "sampling_end_date", "sampling_start_date", "reconciliation_id",
    "sample_first_reported_date", "sample_last_reported_date", "sar_id",
    "contaminant_code", "result_sign_code", "sample_measure", "unit_of_measure",
    "sar_first_reported_date", "sar_last_reported_date",
)

PN_VIOLATION_COLS = (
    "snapshot_id", "row_number", "submission_year_quarter", "pwsid",
    "pn_violation_id", "related_violation_id", "compl_per_begin_date",
    "compl_per_end_date", "non_compl_per_begin_date", "non_compl_per_end_date",
    "violation_code", "contaminant_code", "first_reported_date", "last_reported_date",
)

SITE_VISIT_COLS = (
    "snapshot_id", "row_number", "submission_year_quarter", "pwsid", "visit_id",
    "visit_date", "agency_type_code", "visit_reason_code", "management_ops_eval_code",
    "source_water_eval_code", "security_eval_code", "pumps_eval_code",
    "other_eval_code", "compliance_eval_code", "data_verification_eval_code",
    "treatment_eval_code", "finished_water_stor_eval_code",
    "distribution_eval_code", "financial_eval_code", "visit_comments",
    "first_reported_date", "last_reported_date",
)

VIOLATION_COLS = (
    "snapshot_id", "row_number", "submission_year_quarter", "pwsid", "violation_id",
    "facility_id", "compl_per_begin_date", "compl_per_end_date",
    "non_compl_per_begin_date", "non_compl_per_end_date", "pws_deactivation_date",
    "violation_code", "violation_category_code", "is_health_based_ind",
    "contaminant_code", "viol_measure", "unit_of_measure", "federal_mcl",
    "state_mcl", "is_major_viol_ind", "severity_ind_cnt", "calculated_rtc_date",
    "violation_status", "public_notification_tier", "calculated_pub_notif_tier",
    "viol_originator_code", "sample_result_id", "corrective_action_id",
    "rule_code", "rule_group_code", "rule_family_code", "viol_first_reported_date",
    "viol_last_reported_date", "enforcement_id", "enforcement_date",
    "enforcement_action_type_code", "enf_action_category", "enf_originator_code",
    "enf_first_reported_date", "enf_last_reported_date",
)

TABLE_SPECS: list[tuple[str, str, tuple[str, ...]]] = [
    ("ref_codes", "fact.epa_sdwa_ref_code", REF_CODE_COLS),
    ("ref_ansi", "fact.epa_sdwa_ref_ansi", REF_ANSI_COLS),
    ("water_systems", "fact.epa_sdwa_pws", PWS_COLS),
    ("geographic_areas", "fact.epa_sdwa_geo_area", GEO_COLS),
    ("service_areas", "fact.epa_sdwa_service_area", SERVICE_AREA_COLS),
    ("facilities", "fact.epa_sdwa_facility", FACILITY_COLS),
    ("events", "fact.epa_sdwa_event", EVENT_COLS),
    ("lcr_samples", "fact.epa_sdwa_lcr_sample", LCR_SAMPLE_COLS),
    ("pn_violations", "fact.epa_sdwa_pn_violation", PN_VIOLATION_COLS),
    ("site_visits", "fact.epa_sdwa_site_visit", SITE_VISIT_COLS),
    ("violations", "fact.epa_sdwa_violation", VIOLATION_COLS),
]


def _copy_rows(cur: psycopg.Cursor, table: str, cols: tuple[str, ...], rows: Iterable[tuple[Any, ...]]) -> int:
    count = 0
    with cur.copy(f"COPY {table} ({', '.join(cols)}) FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)
            count += 1
    return count


def replace_snapshot(
    conn: psycopg.Connection,
    *,
    snapshot_id: Any,
    source_url: str,
    artifact_id: Any,
    run_id: Any,
    streams: dict[str, Iterable[tuple[Any, ...]]],
) -> dict[str, int]:
    """Atomically replace the current EPA SDWA snapshot across all 11 tables via ``COPY``."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM fact.epa_sdwa_snapshot")
        cur.execute(
            "INSERT INTO fact.epa_sdwa_snapshot (snapshot_id, source_url, source_artifact_id, source_run_id) "
            "VALUES (%s, %s, %s, %s)",
            (snapshot_id, source_url, artifact_id, run_id),
        )
        counts: dict[str, int] = {}
        for key, table, cols in TABLE_SPECS:
            counts[key] = _copy_rows(cur, table, cols, streams[key])
        total = sum(counts.values())
        cur.execute(
            """
            UPDATE fact.epa_sdwa_snapshot SET
                ref_code_count = %s,
                ref_ansi_count = %s,
                pws_count = %s,
                geo_area_count = %s,
                service_area_count = %s,
                facility_count = %s,
                event_count = %s,
                lcr_sample_count = %s,
                pn_violation_count = %s,
                site_visit_count = %s,
                violation_count = %s,
                total_row_count = %s
            WHERE snapshot_id = %s
            """,
            (
                counts["ref_codes"],
                counts["ref_ansi"],
                counts["water_systems"],
                counts["geographic_areas"],
                counts["service_areas"],
                counts["facilities"],
                counts["events"],
                counts["lcr_samples"],
                counts["pn_violations"],
                counts["site_visits"],
                counts["violations"],
                total,
                snapshot_id,
            ),
        )
    return counts
