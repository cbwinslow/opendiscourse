# Storage and backup

What is backed up, where the copies are, and how to get the data back. Sizes measured 2026-12-25. The reasons of the first plan are in
[the archived version](archive/storage-and-backup-plan-2026-09-19.md).

## The three layers

| Layer | What it holds | If it is lost |
|---|---|---|
| Kept files, `DATA_ROOT` | every file as its publisher sent it, with a checksum in `ingest.artifact` | download again; publishers do revise and remove files, so a copy elsewhere is worth having |
| The nightly dump | the whole schema, and the rows that are hard to rebuild: people, bills, votes, documents, the file register, the run ledger | restore the newest copy |
| Rows left out of the dump | large tables a loader rebuilds from the kept files | restore the dump, then `research-db build` |

`EXCLUDE_DATA` in [`backup_opendiscourse.sh`](../scripts/ops/backup_opendiscourse.sh) is the only list of the rows left out. For the tables of the Census area releases, the censuses and the donations it leaves
out the list of loaded parts as well, so that a restored database knows they are missing. **A table may join that list only when its loader notices missing rows after a restore.**

## Backup

```bash
bash scripts/ops/backup_opendiscourse.sh --dry-run
```

- `OPENDISCOURSE_BACKUP_DIR` names the folder. Without it the dump goes to a `backup` folder beside `DATA_ROOT`. The system disk is refused, because it often holds the database's own log.
- One copy is kept. The new dump is written beside the old one, checked, and only then takes its place, so a failed run costs nothing.
- `OPENDISCOURSE_BACKUP_MIRROR_DIR` adds a second copy on another disk. It needs the size of the dump plus 20 GB free there while the old copy still exists. Leave it empty if you keep a copy elsewhere.
- Heavy loads wait while a backup runs: see [the runbook](runbook.md).

## Restore, and proof that it works

```bash
DRILL_DIR=/large/disk/folder bash scripts/ops/restore_drill.sh /path/to/opendiscourse.dump
```

It restores the dump into a throwaway container, compares the row counts with the manifest written beside the dump, and fails on any unexpected error. The restored database needs about 235 GB for a while.
The same steps restore a new machine. A dump with compressed tables needs TimescaleDB, which the image of the script has.

## This server

- **Every night from 00:00 UTC** one job of the operator's `infra` repository backs up all databases one after another. OpenDiscourse's dump of 25 December was finished at 03:46 UTC and is 43 GB (33 GB on the 23rd: the
  statistics loaded since then are in it).
- **Copies:** `/mnt/storage/data-lake/backups/opendiscourse/`, and an encrypted one on Google Drive. The operator ended the copy on the system disk on 2026-12-25; it is removed once the Drive copy has been
  read back and equals the dump.
- **The dump and the live database share one RAID array.** The Drive copy is what survives the loss of the array or the machine. The kept files are being copied to Drive too.
- The live database keeps its log and control files on the system disk and its tables on the RAID (`odspace`). A full system disk stops the database.
- Docker keeps volumes on the system disk. Give test databases a folder elsewhere: `just test-db FOLDER`.
- `data_checksums` is off, so silent damage on disk would go unnoticed; turning it on needs the server stopped. Whether a UPS is present is not verified.

## Making it smaller

| Step | Gives back | Waits for |
|---|---|---|
| Drop `stage.acs_pums_record` | 286 GB in the database | the restore test, the checksums of the original files, and their copy on Drive |
| Drop `fact.acs_bulk_estimate` | 105 GB in the database | the area releases of 2021, 2023 and 2024, then proof of every value |
| Leave the federal award tables and the housing survey out of the dump | most of its growth; 120 GB in the database | equal checksums on Drive and a restore test that reloads one year of each ([conditions](north-star.md)) |

Kept files are evidence and are not deleted to save space. A second copy of the same bytes may go after a byte-for-byte proof and the operator's yes.
