# Census completeness: what the publisher lists and what we hold (2026-12-25)

Scope: the American Community Survey (ACS) area tables and survey records, and the 2000, 2010 and 2020 censuses.
Other Census products (SAIPE, SAHIE, building permits, governments, LODES, business patterns, TIGER and others) were **not** compared.

## Result

- Every file we hold at an address in a folder that was read (3,731 files) has the size the publisher lists, within the listing's rounding.
- All 9,202 registered files of the five datasets are on disk at their registered size.
- Whole products were never fetched. The largest: 2000 Summary Files 2, 3 and 4; 2010 Summary File 2 and the American Indian and
  Alaska Native file; every 3-year ACS release; the 2006 1-year areas; the 2025 1-year release; the 2020 redistricting file.
- In the new area tables only the 2022 5-year release is loaded. No census year is loaded there yet.

## Method and limits

- 431 folder pages under five roots were read one at a time, 3 seconds apart: `acs/summary_file/`, `acs/data/pums/`,
  `decennial/2020/data/`, `census_2010/` and `census_2000/datasets/`. Addresses were compared with `ingest.current_artifact`.
- The publisher answered 429 (too many requests) at `acs/summary_file/2025/table-based-SF/documentation/`. Reading stopped there and was not retried.
  Folders below that depth are marked `unverified`.
- Folders that hold one state each were counted, not opened, so sizes below leave them out.
- Sizes are the rounded sizes in the listing. No data file was downloaded.
- The saved listing is `census-listing-2026-12-25.jsonl.gz` in the data folder's `meta/`; it is not in the repository.

Classes: **missing** (published, never fetched), **refused** (the publisher's server declined), **publisher limit** (not published),
**repeat** (another packaging of a release we hold; judged by name and layout, not compared by content), **unverified** (folder not read).

## ACS area tables

| Release | Held | Gap | Class |
|---|---|---|---|
| 1-year 2005 | 19 files | About 142 national files (0.23 GB) and most state files | refused, as known; `dcgeo.2005-1yr` is the recorded failure |
| 1-year 2006 | none | 149 national files (0.25 GB) and 52 state folders | refused, as known |
| 1-year 2007, 2008 | 106 each | None known; the state folders were not opened | unverified |
| 1-year 2009-2019 | whole-release ZIP each year | None | |
| 1-year 2020 | none | No standard release; only 25 quality-measure files are listed | publisher limit; the 25 files are missing |
| 1-year 2021-2024 | whole-release ZIP each year | None known; the data folders were not read | unverified |
| 1-year 2025 | none | `2025/table-based-SF/data/1YRData/` is listed | **missing**, contents unverified |
| 3-year 2007, 2008 | none | One folder per state | **missing**, size unverified |
| 3-year 2009-2013 | none | 0.71, 0.90, 0.91, 0.94 and 0.89 GB (4.35 GB) | **missing** |
| 3-year from 2014 | none | No folder is listed | publisher limit |
| 5-year 2009-2020 | whole-release ZIPs each year | None; not loaded in the new tables | |
| 5-year 2021-2024 | whole-release ZIP each year | None known; the data folders were not read | unverified |
| 5-year 2025 | none | No folder is listed | publisher limit on this date |
| 2010 American Indian and Alaska Native tables | none | 54 folders | **missing**, size unverified |
| 2010 Selected Population Tables | none | 54 folders | **missing**, size unverified |
| 2017 computer and internet tables | none | 1,144 files, 0.38 GB | **missing** |
| 2017 5-year tract tables | none | 6 files, 0.46 GB | **missing** |
| 2018, 2019 comparison, ranking and profile tables | none | 2018: 0.58 GB in the folders read; 2019: 0.04 GB; profiles unread | **missing**; derived from the detailed tables |
| By-state and by-sequence folders, 2009-2021 | none | For example 2019 by state: 10.9 GB | repeat |
| 2018-2020 `prototype/` | none | 57.4, 58.4 and 58.8 GB | repeat, in the newer table layout |

The 2025 1-year release is new. `inventory/census_files.yaml` should be checked for its last year.

## ACS survey records (PUMS)

| Release | Held | Gap | Class |
|---|---|---|---|
| 1996-1998 test counties | all data files | One note (PDF) | |
| 1999 | none | Only a note is listed | publisher limit |
| 1-year 2000-2019, 2021-2024 | national or state CSV files | None. For 2000-2004, 2007 and 2008 the state files are not held, the national ones are | repeat |
| 2020 | experimental 1-year and 5-year | Only a note is listed under 1-year | |
| 3-year 2007-2013 | none | 71.0 GB for all formats together; CSV alone is less | **missing** |
| 5-year 2009-2024 | all CSV files but one | `2013/5-Year/csv_pdc.zip` (DC people, 5 MB) | **missing**, no records lost |
| 5-year 2022 | as above | `PUMA_Update_File/` | unverified |
| SAS and Unix copies | none | One copy per CSV file | repeat |

- The national 2009-2013 file `csv_pus.zip` holds 30,559 DC people, so the absent state file loses nothing.
- Loaded: every 1-year file 2000-2024 except 2020, which has the experimental file. Of the 5-year files only 2 (34,870 records, listed under 2020) are loaded.

## 2000 census (`census_2000/datasets/`)

Held: Summary File 1 only (2,121 files). Everything else is **missing**:

| Product | Listed size | Notes |
|---|---|---|
| Summary File 2 | 4.48 GB national | 52 state folders not opened |
| Summary File 3 (long-form sample: income, education, housing) | 5.98 GB national | 52 state folders not opened |
| Summary File 4 | 42.0 GB national, 12,519 files | state folders not opened |
| American Indian and Alaska Native file | 0.25 GB, 41,234 files | |
| Equal employment tables | 5.11 GB | the same files are listed twice, as `EEO_2000/` and `eeo2000/` |
| 1% and 5% survey records | not known | 52 state folders each |
| 108th-110th Congress and state legislative district files | not known | one folder per state |
| Redistricting file (P.L. 94-171) | 0.01 GB national | state folders not opened |
| Island areas | 0.09 GB | American Samoa, Guam, Northern Marianas, Virgin Islands |
| Profiles, CQS, Hispanic totals, `determination/` | about 1.9 GB | |

`Summary_File_1/Advance_National/` (0.62 GB) and `all_0Final_National.zip` are repeats of the final files, by name.

## 2010 census (`census_2010/`)

Held: Summary File 1 (105 files). Everything else is **missing**:

| Product | Listed size | Notes |
|---|---|---|
| Summary File 2 | 3.33 GB national | 52 state folders not opened |
| American Indian and Alaska Native file | 0.92 GB national | |
| Summary File 1 urban and rural update | not known | 53 folders; adds the final urban areas |
| 113th, 115th and 116th Congress files | not known | 52 state folders each |
| Redistricting file, group quarters, demographic profiles | not known | the redistricting folder is listed twice |
| Island areas: profile, summary file, cross tables, survey records | about 0.13 GB | |
| Survey records (`12-Stateside_PUMS/`) | not known | 52 state folders |

## 2020 census (`programs-surveys/decennial/2020/data/`)

Held: Demographic and Housing Characteristics (54 files). Missing:

| Product | Listed size | Notes |
|---|---|---|
| Redistricting file (P.L. 94-171) | not known | 52 state folders and a national file |
| Detailed DHC-A and DHC-B | 0.04 and 0.06 GB | known gap, confirmed |
| 118th and 119th Congress files | about 2.5 GB each, 5 GB loaded | reader written 2026-12-25 (`load-decennial --congress`); trial of the 118th passed; live load queued |
| Island areas | not known | known gap, confirmed; 12 folders unverified |
| Apportionment, response rates, supplementary tables, quality measures | under 0.1 GB in the folders read | |
| Noisy measurement and privacy-protected microdata files | not known | research files about the privacy method |

## Two refusal pages registered as data

`acs5-2022-b06008` and `acs5-2024-b18121` (dataset `census.acs_5_bulk`) are 247-byte "Request Rejected" pages with status `downloaded`.

- The real 2022 table B06008 (65.8 MB) is in the held `5YRData.zip`.
- B18121 is not in the 2024 `5YRData.zip` or in the publisher's 2024 5-year table list, so nothing is missing.
- Both registry rows should stop counting as usable. A later attempt is recorded as `failed`, so `ingest.current_artifact` still returns the refusal page.
- All other registered files of 225-275 bytes outside Congress.gov bills (35) and a random 1,500 of the 99,345 bill files were read: no more refusal pages.

## Not confirmed here

The known SAIPE gaps (1997, 2006, 2008) lie outside the folders that were read.

## Suggested order

1. 2020 redistricting file, 118th and 119th Congress files, DHC-A and DHC-B: small, and tied to current districts.
2. 2025 1-year ACS.
3. 2000 Summary File 3: the only source here for income, education and housing detail in 2000.
4. 2006 1-year and all 3-year ACS area tables.
5. 2010 and 2000 Summary File 2, the American Indian and Alaska Native files, and the island areas.
6. 2000 Summary File 4 and the 3-year survey records, the two largest.
