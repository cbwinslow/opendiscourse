# Six empty tables now say why they are empty

CLO-311. Six tables in `core` and `fact` hold no rows on the live database (counted 2027-01-02) and no view reads them. None is removed; each has a comment that says what it waits for.

- `core.embedding`: search of bill text by meaning, ADR 0016.
- `core.instrument`, `core.instrument_symbol`, `fact.market_bar`: ADR 0002 decided to keep them, because disclosures may need an identifier for a security.
- `core.housing_archive_release`, `core.housing_microdata_projection`: only the older loader `ingestion/acs_archive.py`, run by hand, fills them. The survey records are in `fact.acs_pums_*` and `fact.ahs_record`. Removing them means removing that loader too, which was not done here.
