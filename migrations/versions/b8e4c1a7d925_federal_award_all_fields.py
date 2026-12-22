"""Keep every field of the federal award files: more award columns, recipients by year, code names.

Revision ID: b8e4c1a7d925
Revises: a6d2f9b4c713
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b8e4c1a7d925"
down_revision: str | Sequence[str] | None = "a6d2f9b4c713"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = (
    ("modification_number", "text"),
    ("total_outlayed_amount_for_overall_award", "numeric(20,2)"),
    ("disaster_emergency_fund_codes_for_overall_award", "text"),
    ("outlayed_amount_from_covid_19_supplementals_for_overall_award", "numeric(20,2)"),
    ("obligated_amount_from_covid_19_supplementals_for_overall_award", "numeric(20,2)"),
    ("outlayed_amount_from_iija_supplemental_for_overall_award", "numeric(20,2)"),
    ("obligated_amount_from_iija_supplemental_for_overall_award", "numeric(20,2)"),
    ("period_of_performance_start_date", "date"),
    ("period_of_performance_current_end_date", "date"),
    ("awarding_office_code", "text"),
    ("funding_agency_code", "text"),
    ("funding_sub_agency_code", "text"),
    ("funding_office_code", "text"),
    ("treasury_accounts_funding_this_award", "text"),
    ("federal_accounts_funding_this_award", "text"),
    ("object_classes_funding_this_award", "text"),
    ("program_activities_funding_this_award", "text"),
    ("recipient_country_code", "text"),
    ("recipient_city_name", "text"),
    ("prime_award_transaction_recipient_cd_original", "text"),
    ("primary_place_of_performance_city_name", "text"),
    ("primary_place_of_performance_zip_4", "text"),
    ("prime_award_transaction_place_of_performance_cd_original", "text"),
    ("action_type_code", "text"),
    ("prime_award_base_transaction_description", "text"),
    ("initial_report_date", "timestamptz"),
    ("last_modified_date", "timestamptz"),
    ("transaction_number", "text"),
    ("parent_award_agency_id", "text"),
    ("parent_award_id_piid", "text"),
    ("parent_award_modification_number", "text"),
    ("total_dollars_obligated", "numeric(20,2)"),
    ("base_and_exercised_options_value", "numeric(20,2)"),
    ("current_total_value_of_award", "numeric(20,2)"),
    ("base_and_all_options_value", "numeric(20,2)"),
    ("potential_total_value_of_award", "numeric(20,2)"),
    ("period_of_performance_potential_end_date", "date"),
    ("ordering_period_end_date", "date"),
    ("solicitation_date", "date"),
    ("foreign_funding", "text"),
    ("sam_exception", "text"),
    ("recipient_zip_4_code", "text"),
    ("award_or_idv_flag", "text"),
    ("multiple_or_single_award_idv_code", "text"),
    ("type_of_idc_code", "text"),
    ("type_of_contract_pricing_code", "text"),
    ("solicitation_identifier", "text"),
    ("number_of_actions", "integer"),
    ("inherently_governmental_functions", "text"),
    ("contract_bundling_code", "text"),
    ("dod_claimant_program_code", "text"),
    ("recovered_materials_sustainability_code", "text"),
    ("domestic_or_foreign_entity_code", "text"),
    ("dod_acquisition_program_code", "text"),
    ("information_technology_commercial_item_category_code", "text"),
    ("epa_designated_product_code", "text"),
    ("country_of_product_or_service_origin_code", "text"),
    ("place_of_manufacture_code", "text"),
    ("subcontracting_plan_code", "text"),
    ("solicitation_procedures_code", "text"),
    ("type_of_set_aside_code", "text"),
    ("evaluated_preference_code", "text"),
    ("research_code", "text"),
    ("fair_opportunity_limited_sources_code", "text"),
    ("other_than_full_and_open_competition_code", "text"),
    ("number_of_offers_received", "integer"),
    ("commercial_item_acquisition_procedures_code", "text"),
    ("small_business_competitiveness_demonstration_program", "text"),
    ("simplified_procedures_for_certain_commercial_items_code", "text"),
    ("a76_fair_act_action_code", "text"),
    ("fed_biz_opps_code", "text"),
    ("local_area_set_aside_code", "text"),
    ("price_evaluation_adjustment_preference_percent_difference", "text"),
    ("clinger_cohen_act_planning_code", "text"),
    ("materials_supplies_articles_equipment_code", "text"),
    ("labor_standards_code", "text"),
    ("construction_wage_rate_requirements_code", "text"),
    ("interagency_contracting_authority_code", "text"),
    ("other_statutory_authority", "text"),
    ("program_acronym", "text"),
    ("parent_award_type_code", "text"),
    ("parent_award_single_or_multiple_code", "text"),
    ("major_program", "text"),
    ("national_interest_action_code", "text"),
    ("cost_or_pricing_data_code", "text"),
    ("cost_accounting_standards_clause_code", "text"),
    ("government_furnished_property_code", "text"),
    ("sea_transportation_code", "text"),
    ("undefinitized_action_code", "text"),
    ("consolidated_contract_code", "text"),
    ("performance_based_service_acquisition_code", "text"),
    ("multi_year_contract_code", "text"),
    ("contract_financing_code", "text"),
    ("purchase_card_as_payment_method_code", "text"),
    ("contingency_humanitarian_or_peacekeeping_operation_code", "text"),
    ("contracting_officers_determination_of_business_size_code", "text"),
    ("award_id_uri", "text"),
    ("sai_number", "text"),
    ("total_obligated_amount", "numeric(20,2)"),
    ("indirect_cost_federal_share_amount", "numeric(20,2)"),
    ("non_federal_funding_amount", "numeric(20,2)"),
    ("total_non_federal_funding_amount", "numeric(20,2)"),
    ("original_loan_subsidy_cost", "numeric(20,2)"),
    ("total_face_value_of_loan", "numeric(20,2)"),
    ("total_loan_subsidy_cost", "numeric(20,2)"),
    ("generated_pragmatic_obligations", "numeric(20,2)"),
    ("recipient_city_code", "text"),
    ("recipient_zip_code", "text"),
    ("recipient_zip_last_4_code", "text"),
    ("recipient_foreign_city_name", "text"),
    ("recipient_foreign_province_name", "text"),
    ("recipient_foreign_postal_code", "text"),
    ("primary_place_of_performance_scope", "text"),
    ("primary_place_of_performance_code", "text"),
    ("primary_place_of_performance_foreign_location", "text"),
    ("funding_opportunity_number", "text"),
    ("funding_opportunity_goals_text", "text"),
    ("award_amount_basis_code", "text"),
    ("award_recipient_basis_code", "text"),
    ("business_funds_indicator_code", "text"),
    ("business_types_code", "text"),
    ("correction_delete_indicator_code", "text"),
    ("record_type_code", "text"),
)


def upgrade() -> None:
    """Add the award columns and create the recipient and code tables."""
    added = ", ".join(f"ADD COLUMN IF NOT EXISTS {name} {kind}" for name, kind in _COLUMNS)
    op.execute(f"ALTER TABLE fact.federal_award_year {added}")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.federal_award_recipient_year (
            fiscal_year smallint NOT NULL,
            family text NOT NULL,
            recipient_uei text NOT NULL,
            recipient_organization_id uuid REFERENCES core.organization(organization_id),
            recipient_name text,
            recipient_name_raw text,
            recipient_doing_business_as_name text,
            cage_code text,
            recipient_parent_uei text,
            recipient_parent_name text,
            recipient_parent_name_raw text,
            recipient_country_code text,
            recipient_address_line_1 text,
            recipient_address_line_2 text,
            recipient_city_name text,
            recipient_state_code text,
            recipient_zip text,
            organizational_type text,
            recipient_county_geoid text,
            business_kinds text[],
            officers jsonb,
            source_artifact_id uuid NOT NULL REFERENCES ingest.artifact(artifact_id),
            CONSTRAINT federal_award_recipient_year_pkey PRIMARY KEY (fiscal_year, family, recipient_uei),
            CONSTRAINT federal_award_recipient_year_family_check CHECK (family IN ('contracts', 'assistance'))
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS federal_award_recipient_year_org_idx ON fact.federal_award_recipient_year (recipient_organization_id)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS fact.federal_award_code (
            family text NOT NULL,
            field text NOT NULL,
            code text NOT NULL,
            label text NOT NULL,
            last_seen_year smallint NOT NULL,
            CONSTRAINT federal_award_code_pkey PRIMARY KEY (family, field, code)
        )
        """
    )


def downgrade() -> None:
    """Drop what was added; the values can be loaded again from the retained files."""
    op.execute("DROP TABLE IF EXISTS fact.federal_award_code")
    op.execute("DROP TABLE IF EXISTS fact.federal_award_recipient_year")
    dropped = ", ".join(f"DROP COLUMN IF EXISTS {name}" for name, _ in _COLUMNS)
    op.execute(f"ALTER TABLE fact.federal_award_year {dropped}")
