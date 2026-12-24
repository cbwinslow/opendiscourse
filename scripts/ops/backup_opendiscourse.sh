#!/usr/bin/env bash
# Back up the OpenDiscourse database: ONE small copy, plus an optional mirror on a second disk.
#
#   scripts/ops/backup_opendiscourse.sh             write the backup (replaces the previous one)
#   scripts/ops/backup_opendiscourse.sh --dry-run   show what would happen; write nothing
#
# What is in it: the whole schema (every table, index and view) plus the rows of everything that is
# hard to rebuild: identities, bills, terms, the artifact registry and run ledger, small fact tables.
# What is left out (rows only; the empty tables stay): the large tables that a loader rebuilds from
# the raw files in DATA_ROOT. See docs/storage-and-backup-plan.md.
#
# One copy only: the new dump is written beside the old one, checked, and only then renamed over it.
# A failed run leaves the previous backup untouched. Raw files are not copied (they are immutable,
# checksummed in ingest.artifact, and re-downloadable); protect DATA_ROOT separately if wanted.
#
# Configuration (environment, or the same names in the repo's .env):
#   OPENDISCOURSE_BACKUP_DSN          default postgresql:///opendiscourse?port=5434
#   OPENDISCOURSE_BACKUP_DIR          default <parent of DATA_ROOT>/backup
#   OPENDISCOURSE_BACKUP_EXCLUDE_DATA space-separated table patterns to leave rows out of
#   ALLOW_ROOT_BACKUP=1               permit a target on the same disk as / (refused by default)
#   OPENDISCOURSE_BACKUP_MIRROR_DIR   second copy of the verified backup, for a different physical disk
#                                     (unset = none). It may be on the root disk because it is refused
#                                     unless 20 GB stays free there afterwards. One copy, replaced only
#                                     after the new one is written and compared.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DRY_RUN=0
[ "${1:-}" = "--dry-run" ] && DRY_RUN=1

env_value() { [ -f "$REPO/.env" ] && sed -n "s/^$1=//p" "$REPO/.env" | tail -1 | tr -d "\"'" || true; }
say() { printf '%s\n' "$*"; }
die() { printf 'backup failed: %s\n' "$*" >&2; exit 1; }

DSN="${OPENDISCOURSE_BACKUP_DSN:-postgresql:///opendiscourse?port=5434}"
DATA_ROOT="${DATA_ROOT:-$(env_value DATA_ROOT)}"
BACKUP_DIR="${OPENDISCOURSE_BACKUP_DIR:-$(env_value OPENDISCOURSE_BACKUP_DIR)}"
if [ -z "$BACKUP_DIR" ]; then
  [ -n "$DATA_ROOT" ] || die "set OPENDISCOURSE_BACKUP_DIR, or DATA_ROOT, in the environment or .env"
  BACKUP_DIR="$(dirname "$DATA_ROOT")/backup"
fi
# Rows we do not dump: rebuildable from raw files by their loaders (sizes measured 2026-09-19).
# A compressed table keeps its rows in hidden tables under _timescaledb_internal, which its own name does not cover.
# Only rebuildable tables are compressed. fact.acs_area*, fact.decennial_* and fact.fec_individual* leave out the list of loaded tables too, so that a restored
# database knows the numbers are missing and the loader fills them in again. fact.jobs_and_wages_year has its files in the list of all
# statistics files, which is kept, so its loader looks at the rows themselves.
EXCLUDE_DATA="${OPENDISCOURSE_BACKUP_EXCLUDE_DATA:-stage.* fact.acs_bulk_estimate fact.business_pattern fact.acs_table_row* fact.acs_area* fact.decennial_area fact.decennial_table fact.decennial_field fact.decennial_value fact.fec_individual* fact.jobs_and_wages_year fact.acs_pums_person* fact.acs_pums_housing* fact.cvap_estimate fact.cbp_district_estimate fact.irs_soi_district_value fact.lodes_district_measure fact.lodes_district_flow fact.award_district_total core.geography_boundary core.division_boundary _timescaledb_internal._hyper_* _timescaledb_internal.compress_hyper_*}"

# pg_dump must be at least as new as the server; the default one on PATH may be older.
MIRROR_DIR="${OPENDISCOURSE_BACKUP_MIRROR_DIR:-$(env_value OPENDISCOURSE_BACKUP_MIRROR_DIR)}"
MIRROR_KEEP_FREE_GB=20

SERVER_NUM="$(psql "$DSN" -X -Atc 'show server_version_num' 2>/dev/null)" || die "cannot connect to $DSN"
MAJOR=$((SERVER_NUM / 10000))
PG_DUMP=""
for candidate in "/usr/lib/postgresql/$MAJOR/bin/pg_dump" "$(command -v pg_dump || true)"; do
  [ -x "$candidate" ] || continue
  have="$("$candidate" --version | sed -E 's/[^0-9]*([0-9]+).*/\1/')"
  if [ "$have" -ge "$MAJOR" ]; then PG_DUMP="$candidate"; break; fi
done
[ -n "$PG_DUMP" ] || die "no pg_dump >= $MAJOR found (install postgresql-client-$MAJOR)"
PG_RESTORE="$(dirname "$PG_DUMP")/pg_restore"

# Never on the root disk: it is small and holds the database's write-ahead log. Judge by the
# nearest directory that exists, so a dry run creates nothing.
probe="$BACKUP_DIR"
while [ ! -d "$probe" ]; do probe="$(dirname "$probe")"; done
root_dev="$(stat -c %d /)"
target_dev="$(stat -c %d "$probe")"
if [ "$root_dev" = "$target_dev" ] && [ "${ALLOW_ROOT_BACKUP:-0}" != "1" ]; then
  die "$BACKUP_DIR is on the root filesystem; choose a directory on the RAID volume (or set ALLOW_ROOT_BACKUP=1)"
fi
free_gb=$(( $(df --output=avail -B1G "$probe" | tail -1 | tr -d ' ') ))
[ "$free_gb" -ge 10 ] || die "only ${free_gb} GB free for $BACKUP_DIR (need 10)"

FINAL="$BACKUP_DIR/opendiscourse.dump"
MANIFEST="$BACKUP_DIR/opendiscourse.manifest.json"
PARTIAL="$FINAL.partial"

say "database : $DSN (PostgreSQL $MAJOR)"
say "tool     : $PG_DUMP"
say "target   : $FINAL (${free_gb} GB free; one copy, replaced only after a verified new dump)"
say "rows left out (tables kept): $EXCLUDE_DATA"
[ -z "$MIRROR_DIR" ] || say "mirror   : $MIRROR_DIR"
[ "$DRY_RUN" = 1 ] && { say "dry run: nothing written"; exit 0; }

umask 077  # the dump holds the foreign-server definitions for the OpenStates connection
mkdir -p "$BACKUP_DIR"
exec 9>"$BACKUP_DIR/.lock"
flock -n 9 || die "another backup is running"
trap 'rm -f "$PARTIAL" "$MANIFEST.partial"' EXIT
rm -f "$PARTIAL" "$MANIFEST.partial"

excludes=()
for pattern in $EXCLUDE_DATA; do excludes+=(--exclude-table-data="$pattern"); done

started="$(date -u +%FT%TZ)"
# The dump and the counts a restore must reproduce (restore_drill.sh compares them) come from one frozen view of the database. Jobs keep
# adding rows during the hours a dump takes, and counts taken afterwards made a good backup look incomplete (2026-12-24).
coproc FROZEN { psql "$DSN" -X -Atq -v ON_ERROR_STOP=1; }
frozen_pid=$FROZEN_PID
cat >&"${FROZEN[1]}" <<SQL
set idle_in_transaction_session_timeout = 0;
begin isolation level repeatable read;
select pg_export_snapshot();
select json_build_object(
  'started_at', '$started'::text,
  'finished_at', '@FINISHED@',
  'server_version', current_setting('server_version'),
  'alembic_head', (select version_num from alembic_version),
  'rows_left_out', '$EXCLUDE_DATA',
  'counts', json_build_object(
    'core.bill', (select count(*) from core.bill),
    'core.bill_source_record', (select count(*) from core.bill_source_record),
    'core.bill_action', (select count(*) from core.bill_action),
    'core.membership', (select count(*) from core.membership),
    'core.person', (select count(*) from core.person),
    'core.person_identifier', (select count(*) from core.person_identifier),
    'ingest.artifact', (select count(*) from ingest.artifact),
    'ingest.run', (select count(*) from ingest.run)));
SQL
read -r snapshot <&"${FROZEN[0]}" && read -r counts <&"${FROZEN[0]}" || die "could not count the rows"
"$PG_DUMP" "$DSN" --format=custom --no-owner --no-acl --no-tablespaces --snapshot="$snapshot" "${excludes[@]}" --file="$PARTIAL"
exec {FROZEN[1]}>&-  # ends the frozen view
wait "$frozen_pid" || die "the frozen view of the database was lost during the dump"
"$PG_RESTORE" --list "$PARTIAL" >/dev/null || die "the new dump does not read back; the previous backup was kept"
printf '%s\n' "${counts/@FINISHED@/$(date -u +%FT%TZ)}" >"$MANIFEST.partial"

mv -f "$PARTIAL" "$FINAL"
mv -f "$MANIFEST.partial" "$MANIFEST"
trap - EXIT
say "done: $(du -h "$FINAL" | cut -f1) at $FINAL (previous copy replaced; manifest $MANIFEST)"

# The mirror comes last, so a problem with the second disk never costs the backup itself.
[ -n "$MIRROR_DIR" ] || exit 0
mirror_failed() { die "the backup is saved, but the mirror at $MIRROR_DIR was not updated: $*"; }
mkdir -p "$MIRROR_DIR" 2>/dev/null || mirror_failed "cannot create the directory"
# Counted in bytes: df rounds whole gigabytes up, which would eat into the reserve unnoticed.
need=$(( $(stat -c %s "$FINAL") + $(stat -c %s "$MANIFEST") + MIRROR_KEEP_FREE_GB * 1024 * 1024 * 1024 ))
have=$(( $(df --output=avail -B1 "$MIRROR_DIR" | tail -1 | tr -d ' ') ))
[ "$have" -ge "$need" ] || mirror_failed "$have bytes free, need $need"
# A fresh private folder, so a stale file cannot lend the new copy its permissions.
stage="$(mktemp -d "$MIRROR_DIR/.staging.XXXXXX")" || mirror_failed "cannot create a staging folder"
dump_copy="$stage/$(basename "$FINAL")"
manifest_copy="$stage/$(basename "$MANIFEST")"
trap 'rm -f "$dump_copy" "$manifest_copy"; rmdir "$stage" 2>/dev/null || true' EXIT
{ cp "$FINAL" "$dump_copy" && cmp -s "$FINAL" "$dump_copy"; } || mirror_failed "the copy does not match"
{ cp "$MANIFEST" "$manifest_copy" && cmp -s "$MANIFEST" "$manifest_copy"; } || mirror_failed "the copy does not match"
mv -f "$dump_copy" "$MIRROR_DIR/$(basename "$FINAL")"
mv -f "$manifest_copy" "$MIRROR_DIR/$(basename "$MANIFEST")"
rmdir "$stage"
trap - EXIT
say "mirrored : $MIRROR_DIR"
