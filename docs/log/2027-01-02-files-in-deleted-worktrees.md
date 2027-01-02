# Source files that were lost with a deleted work folder are back

2027-01-02. Linear CLO-350; no schema change.

- 84 rows of `ingest.artifact` pointed into work folders, because loads had been run from there instead of the main checkout. 83 (`cbo.open_data`)
  pointed into a folder that had already been deleted, so their files were gone.
- All 83 were downloaded again from CBO's repository, and each matches the checksum recorded when it was first loaded. One House disclosure index
  (`2026FD`, version 2) was copied from its work folder, with the same check.
- `local_path` was corrected for the 84 rows in one transaction, after every file had passed. No row points into a work folder now.
- The `opendiscourse-ship` skill now says to look for such files before a work folder is removed.
- Not done: 74 rows still point to existing files outside `DATA_ROOT` (50 `fec.campaign_finance`, 22 `congress.govinfo_billstatus`,
  2 `congress.legislators`). They stay with CLO-350.
