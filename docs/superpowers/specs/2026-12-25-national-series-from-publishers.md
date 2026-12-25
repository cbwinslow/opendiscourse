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
| Census Bureau, economic indicators | `https://www.census.gov/econ/currentdata/datasets/` | 400: the file names tried are wrong; find the right ones | Housing starts, retail sales, trade, durable goods |
| Energy Information Administration, Department of Labor | bulk files | 403 to our request | Oil, gas and fuel prices; weekly jobless claims. Look for an official interface; do not work around the refusal |

**The Federal Reserve's packages are being retired** (read 2026-12-25 in the header of `H15_data.xml`): the preformatted packages end on 2027-03-31 and the Data Download Program on 2027-07-01. The notice points to
the "data release pages" for complete releases. Before building step 2, find those files and check that they hold the same series and history; load the packages now only as a one-time full history if they do not.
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
