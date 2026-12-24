#!/usr/bin/env bash
# Prove the backup works: restore it into a throwaway PostGIS container and compare row counts
# with the manifest written by backup_opendiscourse.sh. Nothing touches the real database.
#
#   scripts/ops/restore_drill.sh [path/to/opendiscourse.dump]
#
# The restored database is large (about 200 GB in 2026-12). Docker keeps it on its own disk, often the system
# disk; set DRILL_DIR to a folder on a big disk to put it there instead. It is deleted at the end either way.
#
# The image has PostGIS, pgvector and TimescaleDB and is built from docker/postgres-timescaledb.Dockerfile on first use.
# A dump with compressed tables needs TimescaleDB's own steps around the restore and only one restore worker, because
# parallel workers do not restore its catalog correctly (TimescaleDB manual, "Logical backup"), so it takes longer.
#
# Needs docker. Exit 0 = every count matches; 1 = a mismatch or an unexpected restore error.
# This is also the recipe for restoring on a new machine: create a database, run
# `pg_restore --no-owner --no-acl -d <db> opendiscourse.dump` (with the TimescaleDB steps below if it has any), then rebuild the left-out large
# tables by rerunning their loaders from the raw files (see docs/storage-and-backup-plan.md).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
IMAGE="${DRILL_IMAGE:-opendiscourse/postgres:17-ts2.32.3}"
env_value() { [ -f "$REPO/.env" ] && sed -n "s/^$1=//p" "$REPO/.env" | tail -1 | tr -d "\"'" || true; }

DUMP="${1:-}"
if [ -z "$DUMP" ]; then
  dir="${OPENDISCOURSE_BACKUP_DIR:-$(env_value OPENDISCOURSE_BACKUP_DIR)}"
  [ -n "$dir" ] || { echo "give the dump path, or set OPENDISCOURSE_BACKUP_DIR" >&2; exit 1; }
  DUMP="$dir/opendiscourse.dump"
fi
MANIFEST="${DUMP%.dump}.manifest.json"
[ -f "$DUMP" ] && [ -f "$MANIFEST" ] || { echo "missing $DUMP or $MANIFEST" >&2; exit 1; }
command -v docker >/dev/null || { echo "docker is required for the drill" >&2; exit 1; }

if [ -z "${DRILL_IMAGE:-}" ] && ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "building $IMAGE ..."
  docker build -q -t "$IMAGE" -f "$REPO/docker/postgres-timescaledb.Dockerfile" "$REPO/docker" >/dev/null
fi

NAME="od-restore-drill-$$"
LOG="$(mktemp)"
WORK=""
storage=()
if [ -n "${DRILL_DIR:-}" ]; then
  mkdir -p "$DRILL_DIR"
  WORK="$(mktemp -d "$(cd "$DRILL_DIR" && pwd)/restore-drill.XXXXXX")"
  storage=(-v "$WORK:/var/lib/postgresql/data")
fi
cleanup() {
  rm -f "$LOG"
  docker rm -f -v "$NAME" >/dev/null 2>&1 || true
  if [ -n "$WORK" ]; then  # the files belong to the container's user, so a container empties the folder
    docker run --rm --network none -v "$WORK:/drill" --entrypoint find "$IMAGE" /drill -mindepth 1 -delete >/dev/null 2>&1 || true
    rmdir "$WORK" 2>/dev/null || echo "could not remove $WORK" >&2
  fi
}
trap cleanup EXIT

echo "starting $IMAGE ..."
DUMP="$(cd "$(dirname "$DUMP")" && pwd)/$(basename "$DUMP")"
docker run -d --name "$NAME" --network none ${storage[@]+"${storage[@]}"} -v "$DUMP:/tmp/od.dump:ro" -e POSTGRES_PASSWORD=drill -e POSTGRES_DB=drill --shm-size=2g "$IMAGE" >/dev/null
# The image starts a temporary server for its init scripts, stops it, and starts the real one:
# the message "ready to accept connections" appears twice, and only the second is the real server.
for _ in $(seq 1 120); do
  [ "$(docker logs "$NAME" 2>&1 | grep -c 'ready to accept connections')" -ge 2 ] && break
  sleep 1
done
docker exec "$NAME" pg_isready -U postgres -d drill >/dev/null || { echo "container did not become ready" >&2; exit 1; }

echo "restoring $(du -h "$DUMP" | cut -f1) ..."
# Two kinds of error are expected from a throwaway server: the extension its image does not ship
# (pgvector), and a user mapping for a role that only the real server has. Anything else fails.
sql() { docker exec "$NAME" psql -X -q -v ON_ERROR_STOP=1 -U postgres -d drill -Atc "$1"; }
# This server is thrown away, so it need not survive a power cut: with the usual settings 31 GB took almost six hours (2026-12-24).
for setting in fsync=off synchronous_commit=off full_page_writes=off autovacuum=off max_wal_size=16GB maintenance_work_mem=1GB; do
  sql "ALTER SYSTEM SET ${setting%%=*} = '${setting#*=}'"
done
sql "SELECT pg_reload_conf()" >/dev/null
# Read the whole list first: grep -q would stop early and pipefail would report the cut-off listing as a failure.
listing="$(docker exec "$NAME" pg_restore --list /tmp/od.dump)" || { echo "the dump does not read" >&2; exit 1; }
workers=4
if grep -q ' EXTENSION - timescaledb ' <<<"$listing"; then
  workers=1
  sql "CREATE EXTENSION timescaledb"
  sql "SELECT timescaledb_pre_restore()" >/dev/null
fi
docker exec "$NAME" pg_restore --no-owner --no-acl -j "$workers" -U postgres -d drill /tmp/od.dump 2>"$LOG" && restored=0 || restored=$?
[ "$workers" = 4 ] || sql "SELECT timescaledb_post_restore()" >/dev/null

status=0
python3 - "$LOG" "$restored" <<'PY' || status=1
import re, sys
text, code = open(sys.argv[1], errors="replace").read(), int(sys.argv[2])
blocks = re.split(r"(?m)^(?=pg_restore: error:)", text)
errors = [block for block in blocks if block.startswith("pg_restore: error:")]

def expected(block):
    message = block.splitlines()[0]
    if re.search(r'extension "vector"|vector\.control|type "vector"', message, re.IGNORECASE):
        return True
    return bool(re.search(r'role ".*" does not exist', message)) and "Command was: CREATE USER MAPPING" in block

unexpected = [block.splitlines()[0] for block in errors if not expected(block)]
print(f"restore messages: {len(errors)} error line(s), {len(unexpected)} unexpected")
for message in unexpected[:20]:
    print(f"  FAIL {message}")
# A restore that reached the end despite errors says how many it ignored. Any other exit code but 0 means it stopped early or was killed.
stopped = code != 0 and "errors ignored on restore" not in text
if stopped:
    print(f"  FAIL pg_restore stopped before the end (exit code {code}): {text.strip()[-300:]}")
sys.exit(1 if unexpected or stopped else 0)
PY

echo "comparing with the manifest ($MANIFEST):"
python3 - "$MANIFEST" "$NAME" <<'PY' || status=1
import json, subprocess, sys
manifest, container = json.load(open(sys.argv[1])), sys.argv[2]
ok = True
for table, expected in manifest["counts"].items():
    out = subprocess.run(
        ["docker", "exec", container, "psql", "-U", "postgres", "-d", "drill", "-Atc", f"select count(*) from {table}"],
        capture_output=True, text=True,
    )
    got = int(out.stdout.strip()) if out.returncode == 0 and out.stdout.strip() else None
    flag = "ok  " if got == expected else "FAIL"
    ok &= got == expected
    print(f"  {flag} {table}: backup {expected:,}  restored {got if got is None else format(got, ',')}")
head = subprocess.run(
    ["docker", "exec", container, "psql", "-U", "postgres", "-d", "drill", "-Atc", "select version_num from alembic_version"],
    capture_output=True, text=True,
).stdout.strip()
print(f"  {'ok  ' if head == manifest['alembic_head'] else 'FAIL'} alembic head: backup {manifest['alembic_head']}  restored {head}")
ok &= head == manifest["alembic_head"]
sys.exit(0 if ok else 1)
PY
[ "$status" = 0 ] && echo "DRILL PASSED: the backup restores and matches." || { echo "DRILL FAILED" >&2; exit 1; }
