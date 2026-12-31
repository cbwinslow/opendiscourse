# Five more sources are planned: earmarks, the budget since 1962, GAO reports, public schools, school civil rights data

31 December 2026. CLO-300 and CLO-295. No schema change, nothing loaded.

- **Earmarks** (`appropriations.cpf_cds`): both appropriations committees publish them for FY2022 to FY2027. No file carries a
  member ID. House requests can be linked by district and date: one member was found for 369 of 369 people (FY2024) and 389 of
  391 (FY2026), and the printed surname always agreed. Awards and Senate requests print surnames only; that rule is the operator's decision.
- **Budget by account** (`omb.public_budget_database`): three small files. Outlays and receipts add up to Historical Table 1.1 in
  all 64 years and the transition quarter.
- **GAO** (`gao.reports`): GovInfo holds 1989 to 2008. gao.gov asks for seven minutes between requests and refused its earmark
  file (403). Not worked around.
- **Schools** (`nces.ccd`): 40 school years from 1986-87. District finance is the survey we already hold from the Census Bureau.
- **School civil rights data** (`ed.crdc`): blocked. The publisher closes the download folder to programs and excludes AI
  crawlers from the whole site. Four pages were read before its rules were; nothing further was requested. It needs a download by hand.

**EPA toxic releases are 1 year of 39.** EPA lists one national file for each year 1987 to 2025 (39 files, 2.47 GB, all
answering). `fact.epa_tri_record` holds 2025 only (523,578 rows). The check `epa-tri-complete` passes because it looks only at loaded years.

Not done: no source was loaded, the PDF tables were not read, and the older budget editions were not opened.
