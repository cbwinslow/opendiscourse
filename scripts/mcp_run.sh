#!/usr/bin/env bash
# Thin wrapper kept for old habits; .mcp.json calls `research-db mcp-run` directly.
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run research-db mcp-run "$@"
