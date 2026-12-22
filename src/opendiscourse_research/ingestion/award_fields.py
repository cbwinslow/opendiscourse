"""Where every column of USAspending's yearly award files goes (``usaspending.awards``).

New columns keep the publisher's own names, so its data dictionary applies. A column is either stored with
the award, stored once per recipient and year, kept as a code label, or skipped for a stated reason.
``classify`` reports any column this list does not know, so a change by the publisher is seen.
"""

from __future__ import annotations

import re

_BOTH = ["modification_number", "total_outlayed_amount_for_overall_award", "disaster_emergency_fund_codes_for_overall_award", "outlayed_amount_from_COVID-19_supplementals_for_overall_award", "obligated_amount_from_COVID-19_supplementals_for_overall_award", "outlayed_amount_from_IIJA_supplemental_for_overall_award", "obligated_amount_from_IIJA_supplemental_for_overall_award", "period_of_performance_start_date", "period_of_performance_current_end_date", "awarding_office_code", "funding_agency_code", "funding_sub_agency_code", "funding_office_code", "treasury_accounts_funding_this_award", "federal_accounts_funding_this_award", "object_classes_funding_this_award", "program_activities_funding_this_award", "recipient_country_code", "recipient_city_name", "prime_award_transaction_recipient_cd_original", "primary_place_of_performance_city_name", "primary_place_of_performance_zip_4", "prime_award_transaction_place_of_performance_cd_original", "action_type_code", "prime_award_base_transaction_description", "initial_report_date", "last_modified_date"]
_CONTRACT_ONLY = ["transaction_number", "parent_award_agency_id", "parent_award_id_piid", "parent_award_modification_number", "total_dollars_obligated", "base_and_exercised_options_value", "current_total_value_of_award", "base_and_all_options_value", "potential_total_value_of_award", "period_of_performance_potential_end_date", "ordering_period_end_date", "solicitation_date", "foreign_funding", "sam_exception", "recipient_zip_4_code", "award_or_idv_flag", "multiple_or_single_award_idv_code", "type_of_idc_code", "type_of_contract_pricing_code", "solicitation_identifier", "number_of_actions", "inherently_governmental_functions", "contract_bundling_code", "dod_claimant_program_code", "recovered_materials_sustainability_code", "domestic_or_foreign_entity_code", "dod_acquisition_program_code", "information_technology_commercial_item_category_code", "epa_designated_product_code", "country_of_product_or_service_origin_code", "place_of_manufacture_code", "subcontracting_plan_code", "solicitation_procedures_code", "type_of_set_aside_code", "evaluated_preference_code", "research_code", "fair_opportunity_limited_sources_code", "other_than_full_and_open_competition_code", "number_of_offers_received", "commercial_item_acquisition_procedures_code", "small_business_competitiveness_demonstration_program", "simplified_procedures_for_certain_commercial_items_code", "a76_fair_act_action_code", "fed_biz_opps_code", "local_area_set_aside_code", "price_evaluation_adjustment_preference_percent_difference", "clinger_cohen_act_planning_code", "materials_supplies_articles_equipment_code", "labor_standards_code", "construction_wage_rate_requirements_code", "interagency_contracting_authority_code", "other_statutory_authority", "program_acronym", "parent_award_type_code", "parent_award_single_or_multiple_code", "major_program", "national_interest_action_code", "cost_or_pricing_data_code", "cost_accounting_standards_clause_code", "government_furnished_property_code", "sea_transportation_code", "undefinitized_action_code", "consolidated_contract_code", "performance_based_service_acquisition_code", "multi_year_contract_code", "contract_financing_code", "purchase_card_as_payment_method_code", "contingency_humanitarian_or_peacekeeping_operation_code", "contracting_officers_determination_of_business_size_code"]
_ASSISTANCE_ONLY = ["award_id_uri", "sai_number", "total_obligated_amount", "indirect_cost_federal_share_amount", "non_federal_funding_amount", "total_non_federal_funding_amount", "original_loan_subsidy_cost", "total_face_value_of_loan", "total_loan_subsidy_cost", "generated_pragmatic_obligations", "recipient_city_code", "recipient_zip_code", "recipient_zip_last_4_code", "recipient_foreign_city_name", "recipient_foreign_province_name", "recipient_foreign_postal_code", "primary_place_of_performance_scope", "primary_place_of_performance_code", "primary_place_of_performance_foreign_location", "funding_opportunity_number", "funding_opportunity_goals_text", "award_amount_basis_code", "award_recipient_basis_code", "business_funds_indicator_code", "business_types_code", "correction_delete_indicator_code", "record_type_code"]
EXTRA: dict[str, list[str]] = {"contracts": _BOTH + _CONTRACT_ONLY, "assistance": _BOTH + _ASSISTANCE_ONLY}
"""Columns stored with the award under the publisher's name, beside those in ``award_archive.COLUMNS``."""

SUMMED = {"indirect_cost_federal_share_amount", "non_federal_funding_amount", "original_loan_subsidy_cost", "generated_pragmatic_obligations"}
"""Amounts that belong to one transaction, so a year adds them up; every other value is the latest one."""

RECIPIENT = [
    "recipient_name", "recipient_name_raw", "recipient_doing_business_as_name", "cage_code", "recipient_parent_uei", "recipient_parent_name",
    "recipient_parent_name_raw", "recipient_country_code", "recipient_address_line_1", "recipient_address_line_2", "recipient_city_name",
    "recipient_state_code", "recipient_zip", "organizational_type",
]
"""Columns of ``fact.federal_award_recipient_year``; its true/false columns and officers are packed separately."""

LABELS: dict[str, dict[str, str]] = {
    "contracts": {
        "award_type_code": "award_type", "idv_type_code": "idv_type", "naics_code": "naics_description", "extent_competed_code": "extent_competed",
        "product_or_service_code": "product_or_service_code_description", "action_type_code": "action_type",
        "foreign_funding": "foreign_funding_description", "sam_exception": "sam_exception_description",
        "inherently_governmental_functions": "inherently_governmental_functions_description",
        "dod_claimant_program_code": "dod_claimant_program_description", "dod_acquisition_program_code": "dod_acquisition_program_description",
        "parent_award_agency_id": "parent_award_agency_name",
    },
    "assistance": {
        "cfda_number": "cfda_title", "assistance_type_code": "assistance_type_description", "action_type_code": "action_type_description",
        "award_amount_basis_code": "award_amount_basis_name", "award_recipient_basis_code": "award_recipient_basis_name",
        "business_funds_indicator_code": "business_funds_indicator_description", "business_types_code": "business_types_description",
        "correction_delete_indicator_code": "correction_delete_indicator_description", "record_type_code": "record_type_description",
    },
}
for _family, _names in EXTRA.items():
    LABELS[_family]["primary_place_of_performance_country_code"] = "primary_place_of_performance_country_name"
    for _name in _names:
        if _name.endswith("_code") and _name not in LABELS[_family] and "zip" not in _name and "postal" not in _name and _name not in (
            "primary_place_of_performance_code", "recipient_city_code",
        ):
            LABELS[_family][_name] = _name.removesuffix("_code") + ("_name" if re.search(r"(_office|_agency|_country)_code$", _name) else "")

SKIPPED = {
    "recipient_duns": "retired identifier, always empty", "recipient_parent_duns": "retired identifier, always empty",
    "usaspending_permalink": "built from the award key", "action_date_fiscal_year": "same as fiscal_year",
    "recipient_phone_number": "contact detail with no research use", "recipient_fax_number": "contact detail with no research use",
    "recipient_state_name": "name of a stored code", "recipient_county_name": "name of a stored code",
    "primary_place_of_performance_state_code": "same as the stored state FIPS code",
    "primary_place_of_performance_state_name": "name of a stored code", "primary_place_of_performance_county_name": "name of a stored code",
}
_OFFICER = re.compile(r"highly_compensated_officer_[1-5]_(name|amount)")
_FLAGS = ["alaskan_native_corporation_owned_firm", "american_indian_owned_business", "indian_tribe_federally_recognized", "native_hawaiian_organization_owned_firm", "tribally_owned_firm", "veteran_owned_business", "service_disabled_veteran_owned_business", "woman_owned_business", "women_owned_small_business", "economically_disadvantaged_women_owned_small_business", "joint_venture_women_owned_small_business", "joint_venture_economic_disadvantaged_women_owned_small_bus", "minority_owned_business", "subcontinent_asian_asian_indian_american_owned_business", "asian_pacific_american_owned_business", "black_american_owned_business", "hispanic_american_owned_business", "native_american_owned_business", "other_minority_owned_business", "emerging_small_business", "community_developed_corporation_owned_firm", "labor_surplus_area_firm", "us_federal_government", "federally_funded_research_and_development_corp", "federal_agency", "us_state_government", "us_local_government", "city_local_government", "county_local_government", "inter_municipal_local_government", "local_government_owned", "municipality_local_government", "school_district_local_government", "township_local_government", "us_tribal_government", "foreign_government", "corporate_entity_not_tax_exempt", "corporate_entity_tax_exempt", "partnership_or_limited_liability_partnership", "sole_proprietorship", "small_agricultural_cooperative", "international_organization", "us_government_entity", "community_development_corporation", "domestic_shelter", "educational_institution", "foundation", "hospital_flag", "manufacturer_of_goods", "veterinary_hospital", "hispanic_servicing_institution", "receives_contracts", "receives_financial_assistance", "receives_contracts_and_financial_assistance", "airport_authority", "council_of_governments", "housing_authorities_public_tribal", "interstate_entity", "planning_commission", "port_authority", "transit_authority", "subchapter_scorporation", "limited_liability_corporation", "foreign_owned", "for_profit_organization", "nonprofit_organization", "other_not_for_profit_organization", "the_ability_one_program", "private_university_or_college", "state_controlled_institution_of_higher_learning", "1862_land_grant_college", "1890_land_grant_college", "1994_land_grant_college", "minority_institution", "historically_black_college", "tribal_college", "alaskan_native_servicing_institution", "native_hawaiian_servicing_institution", "school_of_forestry", "veterinary_college", "dot_certified_disadvantage", "self_certified_small_disadvantaged_business", "small_disadvantaged_business", "c8a_program_participant", "historically_underutilized_business_zone_hubzone_firm", "sba_certified_8a_joint_venture"]
FLAGS = frozenset(_FLAGS)


def column_name(source: str) -> str:
    """Database name of a stored column: the publisher's name in lower case, with ``COVID-19`` as ``covid_19``."""
    return source.lower().replace("-", "_")


def column_type(source: str) -> str:
    """PostgreSQL type of a stored column."""
    if source in ("initial_report_date", "last_modified_date"):
        return "timestamptz"
    if source.endswith("_date"):
        return "date"
    if source in ("number_of_offers_received", "number_of_actions"):
        return "integer"
    if source.startswith("indirect_cost") or re.search(r"amount(_|$)|_value|obligated$|obligations$|subsidy_cost$", source) and not source.endswith("_code"):
        return "numeric(20,2)"
    return "text"


def stored_columns() -> dict[str, str]:
    """Database column to type for every added award column, both families, in a fixed order."""
    names = dict.fromkeys(_BOTH + _CONTRACT_ONLY + _ASSISTANCE_ONLY)
    return {column_name(name): column_type(name) for name in names}


def classify(header: list[str], family: str, base: set[str]) -> dict[str, list[str]]:
    """Compare a file's header with this list: ``new`` columns nobody has decided about, and ``gone`` ones we expect."""
    recipient = {n for n in RECIPIENT if n != "recipient_zip"}
    known = base | set(EXTRA[family]) | set(LABELS[family].values()) | set(SKIPPED) | recipient | FLAGS
    if family == "assistance":
        known -= FLAGS
    expected = base | set(EXTRA[family]) | set(LABELS[family].values())
    return {
        "new": [c for c in header if c not in known and not _OFFICER.fullmatch(c)],
        "gone": sorted(expected - set(header)),
    }
