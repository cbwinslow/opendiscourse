# ADR 0015: Downloaded files are kept, and may be released after a proven load

Status: accepted 2026-12-25 by the operator. Not built yet; the steps are at the end.
Amends ADR 0007 ("evidence files are never deleted to save space").

## Problem
The project must run on other people's hardware. Today every downloaded file is kept beside the tables made from it. Measured on the operator's server on 2026-12-25:

| What | Size |
|---|---|
| Downloaded files | about 545 GB, of which Census 397 GB |
| Database | 910 GB |
| of which the nightly backup leaves out, because loaders can rebuild it from the files | about 670 GB (619 GB of tables, 53 GB of compressed parts) |

A user with a small disk cannot hold both. But the files are also what a parser fix, a new column and a restored backup are loaded from: several sources were reloaded after reader errors.
A checksum proves what we had. It cannot bring a file back, and publishers replace, withdraw and refuse files (Census refuses the 2006 one-year files).

## Options
| Option | For | Against |
|---|---|---|
| A. Always keep (today) | Every load repeatable offline | Rules out small disks |
| B. Always delete after the load | Least disk | Each parser fix downloads again; a withdrawn file is lost; a restored backup lacks its largest tables |
| **C. Keep by default, release by setting (proposed)** | The safe choice needs no decision; small disks are possible | A second path to build and test |
| D. Keep only in cloud storage | Files survive | Requires an account; not everyone has one |

## Decision
1. **`RAW_FILES=keep` is the default; `RAW_FILES=release` opts in.** Nothing is ever released because a disk fills up. When the size preview does not fit, the message names the setting and says
   what it would save.
2. **The unit is one dataset release** (such as one census year), not one file: `decennial_areas` and `acs_sequences` read all state files together. The peak is therefore the largest release plus its
   tables; the setting lowers what stays afterwards, not that peak.
3. **A source is releasable only if its contract says so, with a reason.** Unmarked means kept.
   - Candidates, each to be confirmed: ACS five-year, survey records, decennial census, closed USAspending years, closed FEC cycles, LODES.
   - Never without an archive copy: API answers, files that change in place, current FEC cycles, OpenStates dumps, superseded versions, files the publisher now refuses, and sources whose text is not
     proved to be fully in the database.
4. **All of these must hold, or the files stay and the reason is recorded.** A refusal does not fail the load.
   - The load finished complete. "Loaded with gaps" is not complete.
   - The loader's own comparison with the files passed, and so did the dataset's checks.
   - Every file has a URL, size and SHA-256, and the bytes on disk still match.
   - Every published field is loaded or left out with a reason in `inventory/fields/`.
   - No other load or later rebuild reads the files.
   - A finished, verified backup already contains the dataset's rows, or the archive holds every file. Without this, a disk failure between the release and the next backup could lose both.
   - The publisher still offers each file at the recorded size, or the archive holds a copy with the same SHA-256.
5. **The backup goes first.** The tables of a dataset chosen for release join the next backup without the user doing anything, and its files go only after that backup is finished and verified: the list of left-out tables is worked out from which datasets are released or waiting for release.
   This needs a map from table to dataset. It makes the backup larger, and that cancels part of the saving; the preview shows both numbers.
6. **The archive is optional and is a folder:** `RAW_ARCHIVE_DIR`, on a second disk, a network share or anything the user mounts or syncs. No cloud provider is named or needed in the code.
7. **The ledger is in PostgreSQL.** `ingest.artifact` keeps its row and gains `released_at` and `archive_path`; its `status` values do not change, because many queries filter on them.
   A new append-only `ingest.artifact_event` (`artifact_id`, `command_id`, `event`, `reason`, `at`) records downloaded, verified, loaded, release intended, released, refused and restored.
   The intent is written before a file is removed and the result after, so an interrupted release is finished or undone on the next run.
8. **A released file reads as "released", never as missing or corrupt.** One function opens a file or explains its absence. A finished load is not repeated and its files are not fetched again.
   `CopyRemovedError` in `ingestion/bulk.py` already does this for removed copies and is generalised.
9. **New commands, not built yet:** `files status`, `files release --dry-run` and `files restore <dataset>`. Restore downloads again and compares SHA-256; different bytes become a new version and are reported.
   A reload that needs released files says what it will download and how large it is.
10. **Dagster and OpenTelemetry stay optional.** Release happens inside the command. Dagster may show the totals.

## What a user gives up
With `release`, rebuilding depends on the publisher still offering the same file, on an archive, or on a backup. The documentation says this beside the setting.

## Rule change
`AGENTS.md`: "Never delete retained evidence to save space" gains one exception, the release described here. Deleting a file to fix an error stays forbidden. AI sessions never switch the setting on.
On the operator's server the setting stays `keep`; releasing anything there needs a separate yes.

## Known work
- `ingest.artifact.status` does not say what is loaded: 621 GB are marked `downloaded`, and no file of the 14 largest datasets there has `loaded_at`, although ACS and survey files feed loaded tables. A complete load
  must be recorded in one place before anything can be released.
- About 50 modules use `local_path`. Known to need the file again or to report it missing: `data_checks`, `column_check`, `coverage`, `tiger_validate`, the OpenStates restore, the explorer's file links, and the
  `discover()` step of `decennial_areas` and `acs_sequences`. The bill backfills are not traced yet.

## Order of work
| Step | What | Done when |
|---|---|---|
| 1 | Ledger table, and one record of "load complete" | Every loaded dataset says so, and it agrees with the tables |
| 2 | One function to open or explain a file | A test removes a file marked released: reruns, checks and refresh stay correct and download nothing |
| 3 | Backup before release | A backup of a database with a released dataset restores with its rows; a release without such a backup is refused |
| 4 | Release and restore, first for one small closed source | Stopping it by force at each step loses nothing; restore returns the same SHA-256 |
| 5 | The large sources, one at a time | Each has its proof and its contract entry |

Steps 1 and 2 are useful even if nothing is ever released.

## To undo
Set `RAW_FILES=keep` and run `files restore <dataset>` for each released dataset. Files that the publisher has changed since cannot be brought back without an archive.
