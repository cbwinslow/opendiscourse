# Organizations and nonprofits

One list of companies, nonprofits, lobbying firms and their clients, so that one organization can be followed through awards, lobbying and tax returns.

- **`core.organization`** has the organization; **`core.organization_identifier`** its official numbers: `ein` (tax), `uei` (federal awards), `senate_lda_registrant`, `senate_lda_client`, `ocd` (state legislatures).
- **`mart.mart_organization_overview`** counts what each has in every source. `mart.mart_organization_evidence` lists the records.
- **`mart.mart_nonprofit_organizations`** is the list from nonprofit tax returns filed electronically (IRS index files, 2017 on): `research-db load-irs-990 --year 2026 --all-rows`.

## Traps
- **The same organization usually appears more than once.** Sources use different numbers and we do not merge by name. A company that lobbies and wins contracts is mostly two rows.
  A row with one kind of number does not prove the organization is absent elsewhere.
- **The nonprofit index has no money in it.** Income, grants and salaries are in the returns, which are not loaded.
- **Returns on paper are not in the index**, and churches and very small groups need not file a full return.
- **Officers and directors are never linked to politicians by name.**

[Field list](../../inventory/fields/irs.form_990_nonprofits.yaml), [charter](../../inventory/charters/irs.form_990_nonprofits.yaml).
