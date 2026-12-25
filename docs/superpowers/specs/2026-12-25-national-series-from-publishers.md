# National series from the agencies that publish them

Date: 2026-12-25. Status: plan; the operator approved the direction (question 2, option b, in `docs/NIGHT-WORK.md`). Step 1, the national accounts, is built (`load-statistics national_accounts`, charter `inventory/charters/bea.national.yaml`).

## Why

FRED's terms do not allow its content in another database without written permission. Most of our 121 FRED series are copies of official
files. Taking them at the source also gives every series of a release instead of a chosen few.

## Where each subject comes from

Addresses were asked for their headers on 2026-12-25; no file was opened yet.

| Publisher | File | Answer | Replaces |
|---|---|---|---|
| Bureau of Economic Analysis | `https://apps.bea.gov/national/Release/TXT/NipaData{A,Q,M}.txt` and `SeriesRegister.txt` | 200; 12, 36, 37 and 1 MB | GDP and its parts, prices (PCE), profits, federal and state budgets in the national accounts, saving, income |
| Federal Reserve Board | `https://www.federalreserve.gov/datadownload/Output.aspx?rel=RELEASE&filetype=zip`; 18 releases are listed, six were asked | 200; size not stated | Interest rates and yields (H15), money (H6), reserves and assets (H41), bank loans (H8), consumer credit (G19), exchange rates (H10), industry (G17), financial accounts (Z1) |
| Treasury Fiscal Data | `https://api.fiscaldata.treasury.gov/services/api/fiscal_service/` | 200, no key | Monthly receipts, outlays and deficit; debt |
| Bureau of Labor Statistics | API; the website refuses programs | needs the operator's free key for the full list | Prices, jobs, wages, productivity |
| Census Bureau, economic indicators | `https://www.census.gov/econ_datasets/` | Built 2026-12-25 (`load-statistics economic_indicators`): 21 archives of one layout, no key | Housing starts, retail sales, trade, durable goods |
| Energy Information Administration, Department of Labor | bulk files | 403 to our request | Oil, gas and fuel prices; weekly jobless claims. Look for an official interface; do not work around the refusal |

**The Federal Reserve's packages are being retired** (read 2026-12-25 in the header of `H15_data.xml`): the preformatted packages end on 2027-03-31 and the Data Download Program on 2027-07-01. The notice points to
the "data release pages" for complete releases. Those files exist: read
2026-12-25, 14 of the 18 releases have a complete package at `https://www.federalreserve.gov/releases/RELEASE/data/FRB_CODE_xml.zip` (80 MB together; upper and lower case matter, `FRB_g17_xml.zip`). Use these.

| Release | Series entries | Values | Years |
|---|---|---|---|
| Z1 financial accounts | 41,667 | 7,794,858 | 1945-2026 |
| H41 Federal Reserve balance sheet | 1,332 | 1,668,996 | 2002-2026 |
| CP commercial paper | 202 | 1,454,538 | 1954-2026 |
| G17 industrial production | 2,681 (2,516 different) | 1,079,796 | 1919-2026 |
| H8 bank assets and liabilities | 1,411 | 985,279 | 1947-2026 |
| H15 interest rates | 263 | 926,576 | 1919-2026 |
| H10 exchange rates | 87 | 349,042 | 1971-2026 |
| H6 money stock | 169 (137 different) | 217,487 | 1959-2026 |
| SCOOS dealer financing survey | 2,796 | 140,162 | 2010-2026 |
| G19 consumer credit | 118 | 78,329 | 1943-2026 |
| G20 finance companies | 156 | 65,849 | 1943-2026 |
| SLOOS bank lending survey | 638 | 62,978 | 1966-2026 |
| CHGDEL charge-offs and delinquencies | 264 | 41,976 | 1985-2026 |
| PRATES policy rates | 3 | 11,331 | 2008-2026 |
| Only in the Data Download Program: E2, H3, FOR, DSR | 2,425; 89; 4; 3 | 147,607; 85,226; 706; 261 | E2 to 2017, H3 to 2020, FOR to 2024, DSR to 2026 |

54,308 entries and 15.1 million values in all. What the design must hold:
- **DSR (household debt service) still gets new figures but has no new package:** load it from the program now and look for its new address before 2027-03-31. E2, H3 and FOR have ended, so one load is enough.
- **A series printed in two groups of a release has the same values and descriptions in both** (all 32 repeats of H6 and all 165 of G17): store the values once and list the groups.
- Every value has a status (`A` normal, `ND` no data, `NA` not available, `NC` not calculable). A value that is not `A` prints a filler number (-9999, in H41 -999999) and must become empty, not zero.
- The attributes that classify a series differ for each release (maturity, holder, sector, and so on): one row each, with the meaning of the code from `*_struct.xml`. A column for each would mean dozens that
  are mostly empty, and JSON would hide the words from a plain search.

*Built 2026-12-25* as four tables of the Board's own (`fact.federal_reserve_*`) and one view. The shared pair of tables planned under Design is dropped: each publisher describes its series differently.
Reuse: https://www.federalreserve.gov/disclaimer.htm says information on the Board's site is in the public domain unless otherwise indicated, and asks to be cited. H15 holds 263 series; its files are SDMX XML with a status for each value.

No official source, so not replaced: S&P 500, Dow Jones, NASDAQ, VIX, ICE bond spread, Michigan sentiment, Freddie Mac mortgage rate.

## Design

- *Changed while building step 1:* BEA has tables of its own (`fact.national_account_*`), because its table lines, parent series and kinds of measure exist for no other publisher. The next publisher gets
  the shared pair below, and one view then offers every publisher's series in the same columns.
- Two typed tables for the other publishers: a list of series (publisher, release, code, title, unit, multiplier, frequency, adjustment) and a table of
  values (series, period start, value, the publisher's status mark). One table for each publisher would repeat the same columns; one table per
  release would mean dozens.
- Whole releases, every series and period, never a chosen list.
- Each release is replaced as a whole when its file changes; the older file is kept as evidence, so a past vintage can be loaded again.
- BEA prints one series in several tables: values are stored once per series code, and the places it is printed in a small third table.
- Checks: series and values equal the file; every series in the register has values; GDP equals the sum of its printed parts within rounding.

## Order

1. BEA national accounts. 2. Federal Reserve Board. 3. Treasury. 4. Census indicators. 5. BLS once a key exists.

Before code: read each publisher's reuse terms, read the format documents, write a charter for each, and count series against the 121 of
`inventory/core_fred_series.yaml` to state exactly which are replaced. FRED rows already stored stay until the operator decides.
