#!/usr/bin/env bash
# Thin wrapper kept for old habits; the logic is portable Python (works on Windows too).
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run research-db bootstrap-upstream
