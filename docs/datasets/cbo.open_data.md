# CBO Open Data (`cbo.open_data`)

- **Origin:** Official Congressional Budget Office GitHub repository [`US-CBO/cbo-data`](https://github.com/US-CBO/cbo-data) (`catalog.json`, DCAT format, public domain, zero auth).
- **Coverage:** All **13 datasets** (**83 CSV distributions** across published vintages):
  - **Budget accounts (`fact.cbo_spending_account_projection`):** `spending_detail` (~2,000 named federal budget accounts per fiscal year) keyed by **`tin` (Treasury Identification Number)**, `agency`, `bureau`, `function_code`, `subfunction_code`, `disc_or_mand`, `category`, `off_budget`, `budget_authority_millions`, and `outlays_millions`.
  - **Long-format macro/budget/tax datasets (`fact.cbo_open_data_observation`):** `historical_economic`, `economic_projections`, `long_term_economic`, `potential_gdp`, `demographic`, `historical_budget`, `ten_year_budget`, `long_term_budget`, `trust_fund`, `revenue_detail`, `automatic_stabilizers`, `tax_parameters`.
- **Whole-record preservation:** Every row retains its exact original CSV dictionary in `raw_record` (JSONB).
- **Command:** `uv run research-db load-cbo-open-data` (pass `--no-download` to reload retained files from `DATA_ROOT/cbo/open_data`).
- **Check:** `cbo-open-data-complete` in `inventory/checks.yaml`.
