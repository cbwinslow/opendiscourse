# 2027-01-02 — Phase 2 Catalog Adapters (CLO-374)

- Added `src/opendiscourse_research/web/catalog_adapters.py` (`ProviderCatalogAdapter`, `kind="provider_catalog"`), covering the active federal providers absent from `scripts/search_catalogs.py`'s 28 DCAT-US `data.json` lists:
  - **FRED** (`inventory/core_fred_series.yaml`)
  - **BLS** (`inventory/bls_surveys.yaml` — all 66 surveys)
  - **Treasury Fiscal Data** (`inventory/treasury_tables.json` — all 186 tables, including column field inventories)
  - **Congress.gov**, **GovInfo**, **CBO**, **FBI Crime Data Explorer (CDE)**, and **BEA** API collections
- Registered `ProviderCatalogAdapter` in `DEFAULT_ADAPTERS` inside `web/datasets.py`, so both `/datasets` and the MCP server (`browse_datasets`, `get_dataset_detail`) get all entries offline with zero network calls.
- Updated `web/src/components/DatasetBrowser.tsx` kind filter dropdown, rebuilt static assets, and updated `web/mcp_server.py` schema enum.
- Added unit tests in `tests/test_web_catalog_adapters.py` and updated `tests/test_web_datasets.py`.
