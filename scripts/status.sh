#!/usr/bin/env bash
# Compact read-only status snapshot for OpenDiscourse.
# Usage: bash scripts/status.sh
set -euo pipefail

DSN="${OPENDISCOURSE_DATABASE_URL:-postgresql:///opendiscourse?port=5434}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
QUEUE_DIR="${OPENDISCOURSE_DATA_ROOT:-/home/cbwinslow/workspace/data-lake/opendiscourse}/meta/queue"

echo "=== OpenDiscourse Status ($(date -u +%Y-%m-%dT%H:%M:%SZ)) ==="

echo
echo "--- Disk ---"
df -h "$REPO_ROOT" /mnt/storage 2>/dev/null | awk 'NR==1 || !seen[$6]++ {printf "  %-32s %6s used / %6s avail (%s)\n", $6, $3, $4, $5}'

echo
echo "--- Services (od-*) ---"
systemctl --user list-units 'od-*' --no-pager --plain --no-legend 2>/dev/null | awk '{printf "  %-32s %s (%s)\n", $1, $3, $4}' || echo "  (systemctl unavailable)"

echo
echo "--- Queue markers ---"
if [[ -d "$QUEUE_DIR" ]]; then
  failed=$(find "$QUEUE_DIR" -maxdepth 1 -name '*.failed' -printf '%f ' | sed 's/\.failed//g')
  echo "  Failed: ${failed:-none}"
  pending=""
  for tf in "$QUEUE_DIR"/*.tries; do
    [[ -e "$tf" ]] || continue
    base="$(basename "$tf" .tries)"
    if [[ ! -e "$QUEUE_DIR/$base.done" && ! -e "$QUEUE_DIR/$base.failed" ]]; then
      pending+="$base "
    fi
  done
  echo "  Active/in-progress: ${pending:-none}"
else
  echo "  (queue dir not found: $QUEUE_DIR)"
fi

echo
echo "--- PostgreSQL ---"
if command -v psql >/dev/null 2>&1; then
  psql "$DSN" -AtF $'\t' -c "
    SELECT 'DB ' || datname || ': ' || pg_size_pretty(pg_database_size(datname))
    FROM pg_database
    WHERE datname LIKE 'opendiscourse%' OR datname LIKE 'openstates%'
    ORDER BY pg_database_size(datname) DESC;
  " 2>/dev/null | sed 's/^/  /' || echo "  (psql connection failed)"

  echo
  echo "--- Data checks (latest per check) ---"
  psql "$DSN" -AtF $'\t' -c "
    WITH latest AS (
      SELECT DISTINCT ON (check_id) check_id, status
      FROM ingest.data_check
      ORDER BY check_id, checked_at DESC
    )
    SELECT status || ': ' || count(*) FROM latest GROUP BY status ORDER BY status;
  " 2>/dev/null | sed 's/^/  /'
  echo "  Not passing:"
  psql "$DSN" -AtF $'\t' -c "
    WITH latest AS (
      SELECT DISTINCT ON (check_id) check_id, status
      FROM ingest.data_check
      ORDER BY check_id, checked_at DESC
    )
    SELECT '    [' || status || '] ' || check_id FROM latest WHERE status IN ('fail', 'could_not_run') ORDER BY status, check_id;
  " 2>/dev/null

  echo
  echo "--- Latest ingest.run ---"
  psql "$DSN" -AtF ' | ' -c "
    SELECT dataset_id, status, to_char(started_at AT TIME ZONE 'UTC', 'MM-DD HH24:MI'), record_count
    FROM ingest.run
    ORDER BY started_at DESC
    LIMIT 6;
  " 2>/dev/null | sed 's/^/  /'
else
  echo "  (psql not installed)"
fi

echo
echo "--- Git & PRs ---"
echo "  HEAD: $(git -C "$REPO_ROOT" log -1 --oneline)"
if command -v gh >/dev/null 2>&1; then
  prs=$(gh pr list --repo cbwinslow/opendiscourse --limit 5 --json number,title --template '{{range .}}  #{{.number}} {{.title}}{{"\n"}}{{end}}' 2>/dev/null || true)
  echo "${prs:-  (no open PRs)}"
fi
