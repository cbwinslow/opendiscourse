# Canonical developer/agent commands. GitHub Actions must call these same recipes.

set dotenv-load := false

default:
    @just --list

# Fast PR loop: lint src + deterministic non-DB tests (parallel).
check-fast:
    uv run ruff check src
    uv run pytest -m "not db and not slow and not live and not e2e" -n auto --dist worksteal

# Static analysis that is installed but not yet a merge gate (tree is not clean).
check-lint:
    uv run ruff check src tests
    uv run ruff format --check src tests
    uv run ty check src tests

# A throwaway PostgreSQL with TimescaleDB for tests, on port 55440. It skips the writes that protect data in a crash, so never keep anything in it.
# FOLDER must be an absolute path on a large disk; without one Docker keeps the data on its own disk, usually the system drive.
test-db folder="od-test-db":
    docker build -q -t opendiscourse/postgres:17-ts2.32.3 -f docker/postgres-timescaledb.Dockerfile docker
    docker run -d --name od-test-db --label od=tests --shm-size 512m -p 127.0.0.1:55440:5432 -e POSTGRES_PASSWORD=postgres -v "{{folder}}:/var/lib/postgresql/data" opendiscourse/postgres:17-ts2.32.3 postgres -c shared_preload_libraries=timescaledb -c timescaledb.telemetry_level=off -c max_locks_per_transaction=256 -c fsync=off -c synchronous_commit=off -c full_page_writes=off
    @echo "export OPENDISCOURSE_TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:55440/postgres OPENDISCOURSE_TEST_CONTAINER=od-test-db OPENDISCOURSE_REQUIRE_TIMESCALEDB=1"

# PostgreSQL/PostGIS tests. Requires OPENDISCOURSE_TEST_DATABASE_URL or testcontainers.
check-db:
    uv run --extra ingest --extra spatial pytest -m "db or integration"

# Full suite, matching the existing CI integration job.
check-full:
    uv run --extra ingest --extra spatial pytest

# Live provider smokes. Never run in ordinary CI.
check-live:
    uv run pytest -m live

# SQL lint (advisory; existing sql/ is not yet clean).
check-sql:
    uv run sqlfluff lint sql

# Schema-only dump of the live warehouse for review (not a migration path).
export-schema:
    uv run python scripts/export_schema_snapshot.py
