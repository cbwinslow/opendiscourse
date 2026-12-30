#!/usr/bin/env bash
# Idempotently drive one Census bulk plan through its full lifecycle:
#   preview -> approve -> download -> stage -> load -> census-health
# skipping any stage the plan file's `state:` shows as already passed, so
# this is safe to re-run against a plan at any point (interrupted download,
# already-loaded plan, etc.).
#
# Usage:
#   ops/census-bulk-refresh.sh <prefix> <plan-file> [options]
#
#   <prefix>     cbp-bulk | pep-bulk | tiger-bulk (ACS: research-db load-area-tables)
#   <plan-file>  path to a plan YAML under meta/bulk-plans/
#
# Options:
#   --geography TYPES   Comma-separated canonical geography types for the
#                        approval step (default: state,county). Only used
#                        the first time a plan is approved; ignored once a
#                        plan has already passed `approved`.
#
# Examples:
#   ops/census-bulk-refresh.sh cbp-bulk meta/bulk-plans/cbp-cbp2015.yaml

set -euo pipefail

PREFIX="${1:?Usage: $0 <prefix> <plan-file> [--geography TYPES]}"
PLAN="${2:?Usage: $0 <prefix> <plan-file> [--geography TYPES]}"
shift 2

if [[ "$PREFIX" == "acs-bulk" ]]; then
  echo "ACS figures no longer go through a plan: run \`uv run research-db load-area-tables\` instead; it loads every table and area of a release." >&2
  exit 1
fi

GEOGRAPHY="state,county"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --geography) GEOGRAPHY="$2"; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

if [[ ! -f "$PLAN" ]]; then
  echo "Plan file not found: $PLAN" >&2
  exit 1
fi

RUN="uv run research-db ingest"

GEOGRAPHY_FLAGS=()
IFS=',' read -ra GEO_PARTS <<< "$GEOGRAPHY"
for part in "${GEO_PARTS[@]}"; do
  GEOGRAPHY_FLAGS+=(--geography "$part")
done

plan_state() {
  uv run python -c "import yaml,sys; print((yaml.safe_load(open(sys.argv[1])) or {}).get('state','draft'))" "$PLAN"
}

state="$(plan_state)"
echo "[census-bulk-refresh] $PLAN starting at state=$state"

if [[ "$state" == "draft" ]]; then
  $RUN "${PREFIX}-preview" --plan "$PLAN"
  $RUN "${PREFIX}-approve" --plan "$PLAN" "${GEOGRAPHY_FLAGS[@]}"
  state="approved"
fi

if [[ "$state" == "approved" ]]; then
  $RUN "${PREFIX}-download" --plan "$PLAN"
  state="downloaded"
fi

if [[ "$state" == "downloaded" ]]; then
  $RUN "${PREFIX}-stage" --plan "$PLAN"
  state="staged"
fi

if [[ "$state" == "staged" ]]; then
  $RUN "${PREFIX}-load" --plan "$PLAN"
  state="loaded"
fi

echo "[census-bulk-refresh] $PLAN reached state=$state"
uv run research-db census-health
