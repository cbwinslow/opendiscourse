# PostgreSQL 17 with PostGIS, pgvector and TimescaleDB: what the restore drill and the compressed-table tests run on.
# The TimescaleDB version must equal the server's, because a dump restores only into the same version.
#   docker build -t opendiscourse/postgres:17-ts2.32.3 -f docker/postgres-timescaledb.Dockerfile docker
FROM postgres:17-bookworm
ARG TIMESCALEDB=2.32.3
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
 && curl -fsSL https://packagecloud.io/timescale/timescaledb/gpgkey | gpg --dearmor -o /usr/share/keyrings/timescaledb.gpg \
 && echo "deb [signed-by=/usr/share/keyrings/timescaledb.gpg] https://packagecloud.io/timescale/timescaledb/debian/ bookworm main" > /etc/apt/sources.list.d/timescaledb.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends postgresql-17-postgis-3 postgresql-17-pgvector \
      "timescaledb-2-postgresql-17=${TIMESCALEDB}~debian12*" "timescaledb-2-loader-postgresql-17=${TIMESCALEDB}~debian12*" \
 && rm -rf /var/lib/apt/lists/*
CMD ["postgres", "-c", "shared_preload_libraries=timescaledb", "-c", "timescaledb.telemetry_level=off"]
